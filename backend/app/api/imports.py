"""CSV import endpoints: template, preview (no writes), commit (atomic).

The CSV file is uploaded as the RAW request body (Content-Type: text/csv) —
see ADR 0010 for the reasoning. The preview token returned by /preview is an
HMAC signature over the file's SHA-256; commit re-receives the file, verifies
the token, re-validates everything against the CURRENT database, and then
inserts in one all-or-nothing transaction guarded by an Idempotency-Key.
"""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import get_actor_label, get_db, get_request_id
from app.errors import BusinessError
from app.services import idempotency_service, import_service

router = APIRouter(prefix="/api/imports", tags=["imports"])

TEMPLATE_TEXT = ",".join(import_service.TEMPLATE_COLUMNS) + "\n"


def _secret(request: Request) -> str:
    # Per-process random secret (see create_app); a restart invalidates
    # outstanding preview tokens, which simply means: run the preview again.
    return request.app.state.preview_secret


async def _read_limited(request: Request, max_bytes: int) -> bytes:
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > max_bytes:
        raise BusinessError(
            "file_too_large",
            f"The uploaded file is larger than the {max_bytes} byte limit.",
            413,
        )
    body = await request.body()
    if len(body) > max_bytes:
        raise BusinessError(
            "file_too_large",
            f"The uploaded file is larger than the {max_bytes} byte limit.",
            413,
        )
    return body


@router.get("/assets/template")
def download_template() -> Response:
    """The import template: header row only. A sample file with example rows
    lives in sample-data/assets-sample.csv in the repository."""
    return Response(
        content=TEMPLATE_TEXT,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="asset-import-template.csv"'},
    )


@router.post("/assets/preview")
async def preview_import(
    request: Request,
    session: Session = Depends(get_db),
) -> dict:
    """Parse and validate the file. NEVER writes to the database."""
    settings = request.app.state.settings
    content = await _read_limited(request, settings.max_import_bytes)
    plan = import_service.build_import_plan(session, content, max_rows=settings.max_import_rows)
    payload = import_service.preview_payload(plan)
    payload["preview_token"] = import_service.sign_preview_token(plan.file_sha256, _secret(request))
    return payload


@router.post("/assets/commit")
async def commit_import(
    request: Request,
    session: Session = Depends(get_db),
) -> JSONResponse:
    """All-or-nothing commit of a previously previewed file.

    - requires the X-Preview-Token header from the preview call;
    - re-parses and re-validates the file against the CURRENT database
      (first execution only — a replay returns the stored result verbatim);
    - requires an Idempotency-Key (retry-safe, see ADR 0008).
    """
    settings = request.app.state.settings
    key = idempotency_service.extract_idempotency_key(request)
    content = await _read_limited(request, settings.max_import_bytes)
    file_sha256 = hashlib.sha256(content).hexdigest()
    endpoint = "POST /api/imports/assets/commit"

    def produce(s: Session) -> tuple[int, dict]:
        # Everything that can reject the operation runs INSIDE produce, so a
        # failed attempt stores no idempotency key and a replay never
        # re-executes validation against changed data.
        plan = import_service.build_import_plan(s, content, max_rows=settings.max_import_rows)
        invalid = [row for row in plan.rows if not row.valid]
        if invalid:
            first_errors = [
                {"row_number": row.row_number, "errors": row.errors} for row in invalid[:10]
            ]
            raise BusinessError(
                "csv_rows_invalid",
                "The file contains invalid rows; nothing was imported "
                "(all-or-nothing). Fix the rows and run a new preview.",
                422,
                {"invalid_count": len(invalid), "first_errors": first_errors},
            )
        import_service.verify_preview_token(
            request.headers.get("X-Preview-Token"), plan.file_sha256, _secret(request)
        )
        body = import_service.execute_import(
            s,
            plan,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status_code, replayed = idempotency_service.execute_idempotent(
        session,
        key=key,
        endpoint=endpoint,
        payload={"file_sha256": file_sha256},
        produce=produce,
    )
    headers = {"Idempotency-Replayed": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)


@router.post("/assets/updates/preview")
async def preview_update_import(
    request: Request,
    session: Session = Depends(get_db),
) -> dict:
    """Parse and validate an UPDATE file (existing tags). NEVER writes.

    Same template as the create import; empty cells mean "leave unchanged".
    The preview token is scoped to the update mode (ADR 0013): a token from
    the create preview cannot authorize this commit.
    """
    settings = request.app.state.settings
    content = await _read_limited(request, settings.max_import_bytes)
    plan = import_service.build_update_plan(session, content, max_rows=settings.max_import_rows)
    payload = import_service.preview_update_payload(plan)
    payload["preview_token"] = import_service.sign_preview_token(
        plan.file_sha256, _secret(request), scope="update"
    )
    return payload


@router.post("/assets/updates/commit")
async def commit_update_import(
    request: Request,
    session: Session = Depends(get_db),
) -> JSONResponse:
    """All-or-nothing commit of a previously previewed UPDATE file.

    Same contract as the create commit: X-Preview-Token (update-scoped) +
    Idempotency-Key, full re-parse/re-validation inside produce, one
    transaction, replay-safe. Rows whose values already match the asset are
    skipped (no version bump, no audit row).
    """
    settings = request.app.state.settings
    key = idempotency_service.extract_idempotency_key(request)
    content = await _read_limited(request, settings.max_import_bytes)
    file_sha256 = hashlib.sha256(content).hexdigest()
    endpoint = "POST /api/imports/assets/updates/commit"

    def produce(s: Session) -> tuple[int, dict]:
        plan = import_service.build_update_plan(s, content, max_rows=settings.max_import_rows)
        invalid = [row for row in plan.rows if not row.valid]
        if invalid:
            first_errors = [
                {"row_number": row.row_number, "errors": row.errors} for row in invalid[:10]
            ]
            raise BusinessError(
                "csv_rows_invalid",
                "The file contains invalid rows; nothing was updated "
                "(all-or-nothing). Fix the rows and run a new preview.",
                422,
                {"invalid_count": len(invalid), "first_errors": first_errors},
            )
        import_service.verify_preview_token(
            request.headers.get("X-Preview-Token"),
            plan.file_sha256,
            _secret(request),
            scope="update",
        )
        body = import_service.execute_update_import(
            s,
            plan,
            request_id=get_request_id(request),
            actor_label=get_actor_label(request),
        )
        return 200, body

    body, status_code, replayed = idempotency_service.execute_idempotent(
        session,
        key=key,
        endpoint=endpoint,
        payload={"file_sha256": file_sha256},
        produce=produce,
    )
    headers = {"Idempotency-Replayed": "true"} if replayed else None
    return JSONResponse(status_code=status_code, content=body, headers=headers)

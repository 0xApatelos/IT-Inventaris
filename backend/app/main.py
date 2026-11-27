"""Application factory.

Security posture (ADR 0014): a local single-operator application. Operator
accounts are provisioned through the CLI; once one exists, WRITE endpoints
require a signed session cookie (reads stay open, and the loopback bind
remains the primary boundary). It is NOT hardened for public or LAN exposure.
"""

from __future__ import annotations

import logging
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import (
    assets_router,
    audit_router,
    auth_router,
    custodians_router,
    exports_router,
    imports_router,
    locations_router,
    maintenance_router,
    overview_router,
)
from app.config import Settings, load_settings
from app.database import make_engine, make_session_factory
from app.errors import BusinessError
from app.services import auth_service

logger = logging.getLogger("it_asset_tracker")


def _ensure_schema(engine) -> None:  # noqa: ANN001
    """Fail fast with an actionable message when migrations were not run."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM alembic_version"))
    except Exception as exc:
        raise RuntimeError(
            "Database schema is not initialized. "
            "Run 'alembic upgrade head' from the backend directory first "
            "(see docs/setup/setup.md)."
        ) from exc


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    logging.basicConfig(level=settings.log_level)

    engine = make_engine(settings.db_path)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        _ensure_schema(engine)
        yield

    app = FastAPI(
        title="IT Asset Tracker",
        version="0.1.0",
        description=(
            "Local single-operator IT asset & maintenance inventory (MVP). "
            "Operator login via the CLI-provisioned account; bind to loopback only."
        ),
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.settings = settings

    # CORS is intentionally NOT enabled: the browser talks to the backend
    # through the same-origin Vite proxy (/api). Wildcard CORS is never used.
    app.include_router(assets_router)
    app.include_router(locations_router)
    app.include_router(custodians_router)
    app.include_router(maintenance_router)
    app.include_router(imports_router)
    app.include_router(exports_router)
    app.include_router(overview_router)
    app.include_router(audit_router)
    app.include_router(auth_router)

    # Per-process secrets (never persisted or logged): one signs import
    # preview tokens (ADR 0010), the other signs operator session cookies
    # (ADR 0014). A restart invalidates both — run the preview / log in again.
    app.state.preview_secret = secrets.token_hex(32)
    app.state.session_secret = secrets.token_hex(32)

    @app.middleware("http")
    async def enforce_write_auth(request: Request, call_next):  # noqa: ANN202
        """Writes need a verified operator once one exists (ADR 0014).

        - /api/auth/* is always reachable (login must work, logout always
          succeeds); reads are open by design (loopback is the boundary).
        - Zero operators in the database = bootstrap mode: writes stay open
          with the fallback actor label so a fresh install is not locked out.
        """
        if (
            request.method in {"POST", "PATCH", "PUT", "DELETE"}
            and request.url.path.startswith("/api/")
            and not request.url.path.startswith("/api/auth/")
        ):
            with request.app.state.session_factory() as session:
                enforced = auth_service.operator_count(session) > 0
                username = auth_service.verify_session_token(
                    request.cookies.get(auth_service.SESSION_COOKIE_NAME),
                    request.app.state.session_secret,
                )
            if enforced and username is None:
                return JSONResponse(
                    status_code=401,
                    content={
                        "error": {
                            "code": "unauthenticated",
                            "message": "Sign in to make changes.",
                        }
                    },
                )
            # The verified username (or the bootstrap fallback) becomes the
            # audit actor for this request.
            request.state.actor_label = username or request.app.state.settings.operator_label
        return await call_next(request)

    @app.middleware("http")
    async def add_request_id(request: Request, call_next):  # noqa: ANN202
        # Correlation id for logs and audit events; returned to the client.
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.get("/api/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok", "app": "it-asset-tracker", "version": "0.1.0"}

    @app.exception_handler(BusinessError)
    def handle_business_error(_: Request, exc: BusinessError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.error("business error %s: %s", exc.code, exc.message)
        else:
            logger.warning("business error %s (%s)", exc.code, exc.status_code)
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        field_errors = []
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", []) if part != "body"]
            field = ".".join(loc) if loc else "body"
            field_errors.append({"field": field, "message": err.get("msg", "Invalid value.")})
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "The submitted data is invalid.",
                    "details": {"field_errors": field_errors},
                }
            },
        )

    @app.exception_handler(StarletteHTTPException)
    def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": code, "message": message}},
        )

    @app.exception_handler(IntegrityError)
    def handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        # Log only the exception class, never the statement/user payload.
        logger.warning("database integrity error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "integrity_error",
                    "message": "The change conflicts with existing data.",
                }
            },
        )

    @app.exception_handler(Exception)
    def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Stack traces stay in the server log; clients get a generic message.
        logger.exception("Unhandled server error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Unexpected server error."}},
        )

    return app


# Module-level app for `uvicorn app.main:app`.
app = create_app()

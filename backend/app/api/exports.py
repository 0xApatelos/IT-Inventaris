"""CSV export endpoint.

Exports ALL rows matching the active filters (same filter parameters as the
asset list, no pagination), ordered by asset tag. See ADR 0010 and the
in-app note next to the export button.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.asset import AssetCondition, AssetStatus
from app.services import export_service

router = APIRouter(prefix="/api/exports", tags=["exports"])


@router.get("/assets.csv")
def export_assets(
    q: str | None = Query(default=None, max_length=100),
    status: AssetStatus | None = None,
    condition: AssetCondition | None = None,
    category: str | None = Query(default=None, max_length=100),
    location_id: int | None = Query(default=None, ge=1),
    custodian_id: int | None = Query(default=None, ge=1),
    session: Session = Depends(get_db),
) -> Response:
    content = export_service.export_assets_csv(
        session,
        q=q,
        status=status,
        condition=condition,
        category=category,
        location_id=location_id,
        custodian_id=custodian_id,
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{export_service.export_filename()}"'
        },
    )

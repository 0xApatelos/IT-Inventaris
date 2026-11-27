from app.api.assets import router as assets_router
from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.custodians import router as custodians_router
from app.api.exports import router as exports_router
from app.api.imports import router as imports_router
from app.api.locations import router as locations_router
from app.api.maintenance import router as maintenance_router
from app.api.overview import router as overview_router

__all__ = [
    "assets_router",
    "audit_router",
    "auth_router",
    "custodians_router",
    "exports_router",
    "imports_router",
    "locations_router",
    "maintenance_router",
    "overview_router",
]

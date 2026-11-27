"""Authentication endpoints (ADR 0014): login, logout, status.

Login sets an HttpOnly, SameSite=Lax session cookie (no `Secure` flag — the
app runs on plain loopback HTTP; a public deployment must add TLS first).
Every successful login is audited (`auth.login`); failures return a generic
401 and never reveal whether the username exists.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id
from app.services import audit_service, auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


def _session_secret(request: Request) -> str:
    return request.app.state.session_secret


@router.post("/login")
def login(
    payload: LoginPayload,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> dict:
    operator = auth_service.authenticate(session, payload.username, payload.password)
    settings = request.app.state.settings
    token = auth_service.create_session_token(
        operator.username, _session_secret(request), settings.session_ttl_hours
    )
    response.set_cookie(
        key=auth_service.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=settings.session_ttl_hours * 3600,
    )
    audit_service.record_event(
        session,
        entity_type="operator",
        entity_id=operator.id,
        action="auth.login",
        after={"username": operator.username},
        request_id=get_request_id(request),
        actor_label=operator.username,
    )
    session.commit()
    return {"username": operator.username, "display_name": operator.display_name}


@router.post("/logout")
def logout(response: Response) -> dict:
    # Always succeeds: clearing an unknown cookie is not an error.
    response.delete_cookie(key=auth_service.SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/status")
def status(
    request: Request,
    session: Session = Depends(get_db),
) -> dict:
    username = auth_service.verify_session_token(
        request.cookies.get(auth_service.SESSION_COOKIE_NAME), _session_secret(request)
    )
    operators = auth_service.operator_count(session)
    enforced = operators > 0
    result = {
        "mode": "enforced" if enforced else "bootstrap",
        "authenticated": username is not None,
        "username": username,
        "display_name": None,
    }
    if username:
        operator = auth_service.get_operator(session, username)
        if operator is not None:
            result["display_name"] = operator.display_name
    return result

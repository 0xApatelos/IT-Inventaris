"""Operator authentication (ADR 0014): scrypt password hashing, signed
session cookies, bootstrap/enforced mode, actor attribution.

Honest scope of this design:
- ONE operator role; the CLI provisions accounts (no web registration).
- The session cookie is HMAC-signed with a PER-PROCESS secret: restarting the
  backend invalidates all sessions (log in again) — same trade-off as the
  import preview tokens (ADR 0010).
- Enforcement covers WRITES only (POST/PATCH/PUT/DELETE under /api, except
  /api/auth). Reads stay open: the loopback bind remains the primary boundary
  for data visibility.
- With zero operators in the database the app runs in BOOTSTRAP mode: writes
  stay open and the audit actor falls back to the configured display label,
  so a fresh install is not locked out. Creating the first operator switches
  the app to ENFORCED mode.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import BusinessError
from app.models import Operator
from app.services import audit_service
from app.text_utils import collapse_whitespace

SESSION_COOKIE_NAME = "asset_session"
SESSION_SCOPES = "v1"

USERNAME_MAX_LENGTH = 64
PASSWORD_MIN_LENGTH = 8

# scrypt parameters (encoded into the stored hash string for future tuning).
SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32

USERNAME_ALPHABET = set("abcdefghijklmnopqrstuvwxyz0123456789._-")


# ----------------------------------------------------------- passwords (scrypt)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt$n={SCRYPT_N},r={SCRYPT_R},p={SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification; unknown formats simply fail.

    Stored format: `scrypt$n=16384,r=8,p=1$<salt_hex>$<hash_hex>`.
    """
    try:
        mechanism, param_text, salt_hex, digest_hex = stored.split("$")
        if mechanism != "scrypt":
            return False
        params = dict(part.split("=") for part in param_text.split(","))
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(params["n"]),
            r=int(params["r"]),
            p=int(params["p"]),
            dklen=len(bytes.fromhex(digest_hex)),
        )
    except (ValueError, KeyError, TypeError):
        return False
    return hmac.compare_digest(digest, bytes.fromhex(digest_hex))


def validate_username(username: str) -> str:
    cleaned = collapse_whitespace(username).lower()
    if not cleaned:
        raise BusinessError("invalid_username", "Username is required.", 422)
    if len(cleaned) > USERNAME_MAX_LENGTH:
        raise BusinessError(
            "invalid_username",
            f"Username must be at most {USERNAME_MAX_LENGTH} characters.",
            422,
        )
    if not set(cleaned) <= USERNAME_ALPHABET:
        raise BusinessError(
            "invalid_username",
            "Username may only contain a-z, digits, dots, dashes and underscores.",
            422,
        )
    return cleaned


# ------------------------------------------------------------------- sessions


def _secret_bytes(secret: str) -> bytes:
    return secret.encode("utf-8")


def _sign(payload_b64: str, secret: str) -> str:
    return hmac.new(_secret_bytes(secret), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()


def create_session_token(username: str, secret: str, ttl_hours: int) -> str:
    """`v1.<payload_b64>.<hmac>` where payload is {"sub", "exp"}."""
    payload = json.dumps(
        {"sub": username, "exp": int(time.time()) + ttl_hours * 3600},
        separators=(",", ":"),
        sort_keys=True,
    )
    payload_b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    return f"{SESSION_SCOPES}.{payload_b64}.{_sign(payload_b64, secret)}"


def verify_session_token(token: str | None, secret: str) -> str | None:
    """Return the verified username, or None (invalid/expired/malformed)."""
    if not token:
        return None
    try:
        scope, payload_b64, signature = token.split(".")
        if scope != SESSION_SCOPES or not hmac.compare_digest(
            signature, _sign(payload_b64, secret)
        ):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")))
        username = payload.get("sub")
        expires = payload.get("exp")
    except (ValueError, TypeError):
        return None
    if not isinstance(username, str) or not isinstance(expires, (int, float)):
        return None
    if time.time() > expires:
        return None
    return username


# --------------------------------------------------------- operator data plane


def operator_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Operator)) or 0


def get_operator(session: Session, username: str) -> Operator | None:
    return session.scalars(
        select(Operator).where(Operator.username == username.lower()).limit(1)
    ).first()


def create_operator(
    session: Session,
    *,
    username: str,
    password: str,
    display_name: str | None = None,
) -> Operator:
    """Create an operator (CLI only). Raises on invalid input or duplicates."""
    cleaned = validate_username(username)
    if len(password) < PASSWORD_MIN_LENGTH:
        raise BusinessError(
            "invalid_password",
            f"Password must be at least {PASSWORD_MIN_LENGTH} characters.",
            422,
        )
    if get_operator(session, cleaned) is not None:
        raise BusinessError(
            "username_taken",
            f"An operator named '{cleaned}' already exists.",
            409,
        )
    operator = Operator(
        username=cleaned,
        display_name=collapse_whitespace(display_name or cleaned)[:120] or cleaned,
        password_hash=hash_password(password),
    )
    session.add(operator)
    session.flush()
    audit_service.record_event(
        session,
        entity_type="operator",
        entity_id=operator.id,
        action="operator.created",
        after={"username": operator.username, "source": "cli"},
        actor_label="cli",
    )
    session.commit()
    return operator


def set_password(session: Session, username: str, password: str) -> Operator:
    """Reset an operator's password (CLI only)."""
    if len(password) < PASSWORD_MIN_LENGTH:
        raise BusinessError(
            "invalid_password",
            f"Password must be at least {PASSWORD_MIN_LENGTH} characters.",
            422,
        )
    operator = get_operator(session, username)
    if operator is None:
        raise BusinessError("operator_not_found", f"No operator named '{username}'.", 404)
    operator.password_hash = hash_password(password)
    audit_service.record_event(
        session,
        entity_type="operator",
        entity_id=operator.id,
        action="operator.password_reset",
        after={"username": operator.username, "source": "cli"},
        actor_label="cli",
    )
    session.commit()
    return operator


def authenticate(session: Session, username: str, password: str) -> Operator:
    """Verify credentials; generic 401 on any failure (no user enumeration)."""
    cleaned = validate_username(username)
    operator = get_operator(session, cleaned)
    if operator is None or not verify_password(password, operator.password_hash):
        raise BusinessError(
            "invalid_credentials",
            "Wrong username or password.",
            401,
        )
    return operator

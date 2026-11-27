"""Operator authentication (v2 slice 3, ADR 0014).

The test suite runs in BOOTSTRAP mode (no operators in the throwaway
database), which is exactly why all pre-existing tests keep passing
unchanged: writes are open and the actor label falls back. These tests
create operators against the SAME throwaway database (via
client.app.state.session_factory) and pin the ENFORCED mode behavior.
"""

import base64
import hashlib
import hmac

from conftest import create_asset, create_custodian, create_location

from app.services import auth_service

# ------------------------------------------------------------- password hash


def test_password_hash_roundtrip_and_params():
    stored = auth_service.hash_password("correct horse battery")
    assert stored.startswith(
        f"scrypt$n={auth_service.SCRYPT_N},r={auth_service.SCRYPT_R},p={auth_service.SCRYPT_P}$"
    )
    assert auth_service.verify_password("correct horse battery", stored)
    assert not auth_service.verify_password("wrong password", stored)


def test_password_hash_is_salted_and_rejects_garbage():
    a = auth_service.hash_password("same-password")
    b = auth_service.hash_password("same-password")
    assert a != b  # unique salts
    assert auth_service.verify_password("same-password", a)
    assert auth_service.verify_password("same-password", b)
    assert not auth_service.verify_password("same-password", "garbage")


def test_username_validation():
    assert auth_service.validate_username("  Alice  ") == "alice"
    assert auth_service.validate_username("bob_1.ops-2") == "bob_1.ops-2"
    for bad in ("", "a b", "üser", "x" * 65):
        try:
            auth_service.validate_username(bad)
        except Exception:
            continue
        raise AssertionError(f"expected rejection for {bad!r}")


# ------------------------------------------------------------- session token


def test_session_token_roundtrip_tamper_and_expiry():
    secret = "unit-secret"
    token = auth_service.create_session_token("alice", secret, ttl_hours=1)
    assert auth_service.verify_session_token(token, secret) == "alice"
    assert auth_service.verify_session_token(token, "other-secret") is None
    assert auth_service.verify_session_token(token[:-4] + "ffff", secret) is None
    assert auth_service.verify_session_token(None, secret) is None
    payload = base64.urlsafe_b64encode(b'{"exp":1,"sub":"alice"}').decode("ascii")
    expired = (
        "v1."
        + payload
        + "."
        + hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    )
    assert auth_service.verify_session_token(expired, secret) is None


# ---------------------------------------------- bootstrap vs enforced mode


def test_bootstrap_mode_writes_open_without_operators(client):
    # No operators exist → writes stay open, actor is the fallback label.
    assert client.get("/api/auth/status").json()["mode"] == "bootstrap"
    location = create_location(client)
    asset = create_asset(client, location_id=location["id"])
    history = client.get(f"/api/assets/{asset['id']}/history").json()
    assert history["audit"][0]["actor_label"] == "local-operator"


def test_login_unknown_user_is_generic_401_and_stays_bootstrap(client):
    response = client.post("/api/auth/login", json={"username": "nobody", "password": "irrelevant"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"
    assert "asset_session" not in response.cookies
    assert client.get("/api/auth/status").json()["mode"] == "bootstrap"


def test_login_logout_and_enforcement_flow(client):
    create_location(client)  # some data to act on
    _create_operator(client, "raka", "round-train-gate")

    # Mode flipped to enforced; writes now require a session.
    status = client.get("/api/auth/status").json()
    assert status == {
        "mode": "enforced",
        "authenticated": False,
        "username": None,
        "display_name": None,
    }
    blocked = client.post("/api/locations", json={"name": "Blocked Loc"})
    assert blocked.status_code == 401
    assert blocked.json()["error"]["code"] == "unauthenticated"

    # Wrong password: generic 401, no cookie.
    wrong = client.post("/api/auth/login", json={"username": "raka", "password": "not-it"})
    assert wrong.status_code == 401
    assert "asset_session" not in wrong.cookies

    # Correct login sets the cookie and is audited.
    login = client.post(
        "/api/auth/login", json={"username": "raka", "password": "round-train-gate"}
    )
    assert login.status_code == 200
    assert login.json() == {"username": "raka", "display_name": "raka"}
    assert "asset_session" in login.cookies
    assert client.get("/api/auth/status").json()["authenticated"] is True

    # An authenticated write passes and is attributed to the operator.
    created = client.post(
        "/api/locations", json={"name": "Session Loc"}, headers=_cookies_header(login)
    )
    assert created.status_code == 201, created.text

    # Reads never require a session.
    assert client.get("/api/locations").status_code == 200

    # Logout clears the cookie.
    logout = client.post("/api/auth/logout", headers=_cookies_header(login))
    assert logout.status_code == 200
    assert logout.headers["set-cookie"].startswith("asset_session=")
    assert client.get("/api/auth/status").json()["authenticated"] is False

    # The audit trail recorded the login and the CLI-style creation.
    audit = client.get("/api/audit", params={"action": "auth.login"}).json()
    assert audit["total"] == 1
    assert audit["items"][0]["actor_label"] == "raka"
    # entity_type=operator matches BOTH the creation (CLI-style) and the login.
    operator_audit = client.get("/api/audit", params={"entity_type": "operator"}).json()
    assert operator_audit["total"] == 2
    assert [item["action"] for item in operator_audit["items"]] == [
        "auth.login",
        "operator.created",
    ]


def test_workflow_write_with_session_is_attributed_to_operator(client):
    location = create_location(client)
    custodian = create_custodian(client)
    asset = create_asset(client, location_id=location["id"])
    _create_operator(client, "ati", "quiet-lantern-hall")
    login = client.post(
        "/api/auth/login", json={"username": "ati", "password": "quiet-lantern-hall"}
    )

    response = client.post(
        f"/api/assets/{asset['id']}/assign",
        json={"custodian_id": custodian["id"], "reason": "onboarding"},
        headers={"Idempotency-Key": "auth-attr-1", **_cookies_header(login)},
    )
    assert response.status_code == 200, response.text

    history = client.get(f"/api/assets/{asset['id']}/history").json()
    # Assignment rows carry no actor field — attribution lives in the audit trail.
    audit_assign = next(e for e in history["audit"] if e["action"] == "asset.assign")
    assert audit_assign["actor_label"] == "ati"


def test_invalid_session_cookie_is_treated_as_signed_out(client):
    _create_operator(client, "mira", "cobalt-river-nine")
    client.cookies.set("asset_session", "v1.zm9vLmJhcg.0123456789abcdef")
    blocked = client.post("/api/locations", json={"name": "Nope"})
    assert blocked.status_code == 401
    assert client.get("/api/auth/status").json()["authenticated"] is False


def test_second_operator_reuses_enforced_mode(client):
    _create_operator(client, "one", "alpha-bravo-charlie")
    _create_operator(client, "two", "delta-echo-foxtrot")
    assert client.get("/api/auth/status").json()["mode"] == "enforced"
    login = client.post(
        "/api/auth/login", json={"username": "two", "password": "delta-echo-foxtrot"}
    )
    assert login.status_code == 200
    assert login.json()["username"] == "two"


def test_import_commit_is_blocked_without_session_in_enforced_mode(client):
    location = create_location(client)
    create_asset(client, location_id=location["id"])
    _create_operator(client, "guard", "marble-lake-tower")
    response = client.post(
        "/api/imports/assets/preview",
        content=b"asset_tag,name,category,location\nIT-X,L,Laptop,R\n",
        headers={"Content-Type": "text/csv"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


# ------------------------------------------------------------------ helpers


def _cookies_header(login_response):
    """Build an explicit Cookie header from the login's Set-Cookie."""
    raw = login_response.headers["set-cookie"]
    return {"Cookie": raw.split(";", 1)[0]}


def _create_operator(client, username: str, password: str) -> dict:
    """Create the operator through the service against the test app's DB."""
    with client.app.state.session_factory() as session:
        operator = auth_service.create_operator(session, username=username, password=password)
        return {"username": operator.username, "id": operator.id}

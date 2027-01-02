from dataclasses import replace
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from authlib.integrations.starlette_client import OAuthError
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from rental_search_agent.api.app import create_app
from rental_search_agent.db.access import access_for, request_access
from rental_search_agent.db.models import AuthSession, Invite, User

CALLBACK = "/api/auth/google/callback"


@pytest.mark.parametrize(
    "rows, access",
    [
        ([], "none"),
        ([("a@x.com", "active")], "invited"),
        ([("@x.com", "active")], "invited"),
        ([("@com", "active"), ("@y.x.com", "active")], "none"),
        ([("a@x.com", "requested")], "requested"),
        ([("a@x.com", "requested"), ("@x.com", "active")], "invited"),
        ([("a@x.com", "revoked")], "revoked"),
        ([("@x.com", "active"), ("a@x.com", "revoked")], "revoked"),
        ([("@x.com", "revoked")], "none"),
    ],
)
def test_access(sessions, invite, rows, access):
    for entry, status in rows:
        invite(entry, status)
    with sessions() as db:
        assert access_for(db, "A@x.com", "invite") == access


def test_public_sign_up_lets_in_everyone_but_the_revoked(sessions, invite):
    invite("gone@x.com", "revoked")
    with sessions() as db:
        assert access_for(db, "new@x.com", "public") == "invited"
        assert access_for(db, "gone@x.com", "public") == "revoked"


def test_asking_again_does_not_undo_a_revoked_invite(sessions, invite):
    invite("a@x.com", "revoked")
    with sessions.begin() as db:
        assert request_access(db, "a@x.com") == "revoked"
    with sessions() as db:
        assert access_for(db, "a@x.com", "invite") == "revoked"


def test_request_access(client_for, sessions):
    client = client_for("New@X.com", invited=False)
    assert client.get("/api/me").json() == {"email": "new@x.com", "name": "", "picture_url": "", "access": "none"}
    for _ in range(2):
        assert client.post("/api/access-request").json() == {"access": "requested"}
    with sessions() as db:
        assert db.scalars(select(Invite.value)).all() == ["new@x.com"]


def test_revoking_works_on_the_next_request(client_for, invite):
    client = client_for("a@x.com")
    assert client.get("/api/me").json()["access"] == "invited"
    invite("a@x.com", "revoked")
    assert client.get("/api/me").json()["access"] == "revoked"


def test_signed_out(app):
    response = TestClient(app).get("/api/me")
    assert (response.status_code, response.json()["code"]) == (401, "signed_out")


def test_signing_out_ends_the_session_everywhere_it_was_copied(client_for, app):
    client = client_for("a@x.com")
    copy = TestClient(app, cookies=dict(client.cookies))
    assert copy.get("/api/me").status_code == 200
    assert client.post("/api/auth/sign-out").status_code == 204
    assert client.get("/api/me").status_code == 401
    assert copy.get("/api/me").status_code == 401


def test_the_database_never_holds_the_session_token(client_for, sessions):
    token = client_for("a@x.com").cookies["hs_session"]
    with sessions() as db:
        stored = db.scalars(select(AuthSession.token_hash)).one()
    assert len(stored) == 32 and token.encode() not in stored


def test_an_expired_session_is_signed_out(client_for, sessions):
    client = client_for("a@x.com")
    with sessions.begin() as db:
        db.execute(update(AuthSession).values(expires_at=func.now() - timedelta(seconds=1)))
    assert client.get("/api/me").status_code == 401


def test_cookies_of_a_hosted_app_are_locked_down(settings, engine):
    hosted = replace(
        settings,
        app_env="hosted",
        dev_sign_in=False,
        public_origin="https://homes.example",
        google_client_id="id",
        google_client_secret="secret",
    )
    app = create_app(hosted, engine)
    _stub_google(app, sub="1", email="a@x.com", email_verified=True)
    response = TestClient(app, base_url="https://homes.example").get(CALLBACK, follow_redirects=False)
    cookie = next(c for c in response.headers.get_list("set-cookie") if c.startswith("__Host-hs_session="))
    for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
        assert part in cookie
    assert "Domain" not in cookie


# --- Google ---------------------------------------------------------------


@pytest.fixture
def google_app(settings, engine):
    return create_app(replace(settings, google_client_id="id", google_client_secret="secret"), engine)


def _stub_google(app, error: Exception | None = None, **claims) -> None:
    async def authorize_access_token(request):
        if error:
            raise error
        return {"userinfo": claims}

    app.state.google.authorize_access_token = authorize_access_token


def test_google_gets_our_own_callback_address(google_app):
    async def metadata():
        return {"authorization_endpoint": "https://accounts.google.test/auth"}

    google_app.state.google.load_server_metadata = metadata
    client = TestClient(google_app, headers={"Host": "evil.example"})
    target = urlsplit(client.get("/api/auth/google", follow_redirects=False).headers["location"])
    sent = parse_qs(target.query)
    assert target.hostname == "accounts.google.test"
    assert sent["redirect_uri"] == ["http://localhost:3100" + CALLBACK]
    assert sent["code_challenge_method"] == ["S256"]
    assert {"state", "nonce"} <= set(sent)
    assert sent["prompt"] == ["select_account"]  # or someone in the wrong account could never leave it


def test_without_a_google_client_sign_in_is_unavailable(app):
    response = TestClient(app).get("/api/auth/google")
    assert (response.status_code, response.json()["code"]) == (503, "sign_in_unavailable")


def test_signing_in_with_google(google_app):
    _stub_google(google_app, sub="1", email="Ann@X.com", email_verified=True, name="Ann", picture="https://p")
    client = TestClient(google_app)
    response = client.get(CALLBACK, follow_redirects=False)
    assert response.headers["location"] == "http://localhost:3100/search"
    assert client.get("/api/me").json() == {
        "email": "ann@x.com", "name": "Ann", "picture_url": "https://p", "access": "none",
    }


def test_the_same_google_account_with_a_new_email_is_the_same_user(google_app, sessions):
    for email in ("old@x.com", "new@x.com"):
        _stub_google(google_app, sub="1", email=email, email_verified=True)
        TestClient(google_app).get(CALLBACK, follow_redirects=False)
    with sessions() as db:
        assert db.scalars(select(User.email)).all() == ["new@x.com"]


@pytest.mark.parametrize(
    "error, claims, problem",
    [
        (None, {"sub": "1", "email": "a@x.com", "email_verified": False}, "email_unverified"),
        (None, {"sub": "1", "email": "a@x.com"}, "email_unverified"),
        (OAuthError(error="access_denied"), {}, "sign_in"),
        (RuntimeError("token endpoint said secret-code"), {}, "sign_in"),
    ],
)
def test_a_sign_in_that_does_not_finish_returns_to_the_start(google_app, sessions, caplog, error, claims, problem):
    _stub_google(google_app, error, **claims)
    client = TestClient(google_app)
    response = client.get(CALLBACK, follow_redirects=False)
    assert response.headers["location"] == f"http://localhost:3100/?problem={problem}"
    assert client.get("/api/me").status_code == 401
    assert "secret-code" not in caplog.text
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.parametrize(
    "raw, used",
    [
        ("/search/abc", "/search/abc"),
        ("/search/abc/listing/1?x=1", "/search/abc/listing/1?x=1"),
        ("/account", "/account"),
        ("/accounts", "/search"),
        ("//evil.example", "/search"),
        ("https://evil.example", "/search"),
        ("/\\evil.example", "/search"),
        ("/search\\..\\..//evil", "/search"),
        ("/search/a\r\nSet-Cookie: x=1", "/search"),
        ("/searching", "/search"),
        (None, "/search"),
    ],
)
def test_sign_in_only_returns_to_our_own_pages(google_app, raw, used):
    async def metadata():
        return {"authorization_endpoint": "https://accounts.google.test/auth"}

    google_app.state.google.load_server_metadata = metadata
    _stub_google(google_app, sub="1", email="a@x.com", email_verified=True)
    client = TestClient(google_app)
    client.get("/api/auth/google", params={"next": raw} if raw else {}, follow_redirects=False)
    assert client.get(CALLBACK, follow_redirects=False).headers["location"] == "http://localhost:3100" + used


# --- Protection -----------------------------------------------------------


@pytest.mark.parametrize("origin", ["https://evil.example", "", "null", "http://localhost:3100.evil.example", None])
def test_changes_need_our_origin(client_for, origin):
    client = client_for("a@x.com", invited=False)
    client.headers.pop("Origin")
    response = client.post("/api/access-request", headers={} if origin is None else {"Origin": origin})
    assert (response.status_code, response.json()["code"]) == (403, "bad_origin")
    assert client.get("/api/me").json()["access"] == "none"


def test_local_sign_in_exists_only_when_turned_on(settings, engine):
    app = create_app(replace(settings, dev_sign_in=False), engine)
    client = TestClient(app, headers={"Origin": settings.public_origin})
    assert client.post("/api/auth/dev", json={"email": "a@x.com"}).status_code == 404
    assert client.get("/api/health").json() == {"dev_sign_in": False, "google_sign_in": False}


@pytest.mark.parametrize("secret, google", [("", False), ("secret", True)])
def test_health_says_how_to_sign_in(settings, engine, secret, google):
    app = create_app(replace(settings, google_client_id="id", google_client_secret=secret), engine)
    assert TestClient(app).get("/api/health").json() == {"dev_sign_in": True, "google_sign_in": google}


def test_health_without_a_database(settings):
    app = create_app(replace(settings, database_url="postgresql+psycopg://x:x@localhost:1/x_test"))
    response = TestClient(app).get("/api/health")
    assert (response.status_code, response.json()["code"]) == (503, "unavailable")


def test_problems_never_repeat_what_was_sent(client_for):
    response = client_for("a@x.com").post("/api/auth/dev", json={"email": ["742 Evergreen Terrace"]})
    assert response.status_code == 422
    assert response.json()["code"] == "invalid"
    assert "Evergreen" not in response.text


def test_an_unexpected_error_is_plain(app, caplog):
    @app.get("/api/boom")
    def boom():
        raise RuntimeError("secret detail")

    response = TestClient(app, raise_server_exceptions=False).get("/api/boom")
    assert (response.status_code, response.json()["code"]) == (500, "internal")
    assert "secret detail" not in response.text

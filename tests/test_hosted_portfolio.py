from unittest.mock import Mock

import pytest

from backend import db, workspace
from portfolio.bootstrap import require_empty_or_marked
from test_api import client

URL = "postgresql+psycopg://corvo_portfolio_app:test-only@db.example/corvo_portfolio?options=-csearch_path%3Dcorvo_portfolio&sslmode=require"


@pytest.mark.parametrize("url", [
    URL.replace("corvo_portfolio_app", "assessment_owner"),
    URL.replace("/corvo_portfolio?", "/assessment?"),
    URL.replace("path%3Dcorvo_portfolio", "path%3Dcorvo_portfolio%2Cpublic"),
    URL.replace("sslmode=require", "sslmode=disable"),
    URL.replace("db.example", "db-pooler.example"),
    URL + "&service=another_connection",
    "sqlite:////tmp/corvo_portfolio.db",
])
def test_hosted_mode_refuses_unisolated_connections(monkeypatch, url):
    monkeypatch.setenv("WORKSPACE_MODE", "portfolio")
    monkeypatch.setenv("CORVO_PORTFOLIO_ENABLED", "true")
    with pytest.raises(RuntimeError, match="dedicated PostgreSQL"):
        db.connect(url)


def test_hosted_mode_requires_both_explicit_flags(monkeypatch):
    monkeypatch.setenv("WORKSPACE_MODE", "portfolio")
    monkeypatch.setenv("CORVO_PORTFOLIO_ENABLED", "false")
    with pytest.raises(RuntimeError, match="dedicated PostgreSQL"):
        db.connect(URL)
    monkeypatch.setenv("CORVO_PORTFOLIO_ENABLED", "true")
    engine, _ = db.connect(URL)
    assert engine.url.database == "corvo_portfolio"
    engine.dispose()


def test_hosted_bootstrap_rejects_unmarked_nonempty_schema(monkeypatch):
    from portfolio import bootstrap

    inspector = Mock()
    inspector.get_table_names.return_value = ["items"]
    inspector.get_view_names.return_value = []
    monkeypatch.setattr(bootstrap, "inspect", lambda _: inspector)
    session = Mock()
    with pytest.raises(RuntimeError, match="unmarked nonempty"):
        require_empty_or_marked(object(), session)
    session.get.assert_not_called()


def test_hosted_demo_password_is_requester_only(client, monkeypatch):
    from backend import api, security

    monkeypatch.setenv("WORKSPACE_MODE", "portfolio")
    monkeypatch.setenv("CORVO_PUBLIC_REQUESTER", "true")
    monkeypatch.setattr(security, "portfolio_enabled", lambda session: True)
    monkeypatch.setattr(api, "portfolio_enabled", lambda session: True)
    with api.Session.begin() as session:
        security.seed_portfolio_guest(session)
    published = client.get("/api/auth/options").json()["roles"]
    assert published == [{"role": "requester", "password": security.PORTFOLIO_GUEST_PASSWORD}]
    accepted = client.post("/api/auth/login", json={"role": "requester", "password": published[0]["password"]})
    assert accepted.status_code == 200
    assert accepted.json()["user_id"] == security.PORTFOLIO_GUEST_ID
    for role in ("buyer", "admin"):
        assert client.post("/api/auth/login", json={"role": role, "password": published[0]["password"]}).status_code == 401
    monkeypatch.setenv("CORVO_PUBLIC_REQUESTER", "false")
    assert client.get("/api/auth/options").json()["roles"] == []
    assert client.post("/api/auth/login", json={"role": "requester", "password": published[0]["password"]}).status_code == 401


@pytest.fixture
def disposable_portfolio(client, monkeypatch):
    """Use the test database for storage with the Render database identity."""
    from sqlalchemy.engine import make_url
    from backend import api, security
    from backend.investigations.fixtures import MARKER, VERSION

    monkeypatch.setenv("WORKSPACE_MODE", "portfolio")
    monkeypatch.setenv("CORVO_PORTFOLIO_ENABLED", "true")
    monkeypatch.setenv("CORVO_PUBLIC_REQUESTER", "true")
    monkeypatch.setenv("CORVO_DISPOSABLE_ROLE_DEMO", "true")
    monkeypatch.setattr(api.engine, "url", make_url(URL.replace("db.example", "127.0.0.1")))
    monkeypatch.setattr(security, "DEMO", False)
    with api.Session.begin() as session:
        session.add(db.Dataset(id=MARKER, payload={"fixture": VERSION}))
        session.flush()
        security.seed_portfolio_guest(session)
        session.flush()
        security.seed_portfolio_guest(session)
    client.headers.pop("Authorization")
    return client


def test_disposable_roles_are_separate_guests_with_limited_permissions(disposable_portfolio):
    client = disposable_portfolio
    options = client.get("/api/auth/options").json()
    assert options["workspace_mode"] == "portfolio"
    assert not options["registration_enabled"]
    credentials = {r["role"]: r["password"] for r in options["roles"]}
    assert set(credentials) == {"requester", "buyer", "admin"}
    assert len(set(credentials.values())) == 3
    for role, password in credentials.items():
        for other, wrong in credentials.items():
            if other != role:
                assert client.post("/api/auth/login", json={"role": role, "password": wrong}).status_code == 401
        result = client.post("/api/auth/login", json={"role": role, "password": password})
        assert result.status_code == 200
        assert result.json()["user_id"] == "portfolio-public-" + role
        headers = {"Authorization": "Bearer " + result.json()["access_token"]}
        assert client.get("/api/auth/me", headers=headers).json()["role"] == role
        assert client.get("/api/overview", headers=headers).status_code == 200
        assert client.get("/api/policies", headers=headers).status_code == (403 if role == "requester" else 200)
        assert client.get("/api/users", headers=headers).status_code == 403
        assert client.post("/api/admin/import-data", headers=headers, files={"file": ("fiction.zip", b"")}).status_code == 403
        assert client.post("/api/auth/logout", headers=headers).status_code == 200
        assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_extra_role_access_requires_disposable_database_and_guest(disposable_portfolio, monkeypatch):
    from backend import api
    from sqlalchemy.engine import make_url

    client = disposable_portfolio
    def passwords():
        return {r["role"]: r["password"] for r in client.get("/api/auth/options").json()["roles"]}

    original = passwords()
    admin = {"role": "admin", "password": original["admin"]}
    token = client.post("/api/auth/login", json=admin).json()["access_token"]
    with monkeypatch.context() as patch:
        patch.setattr(api.engine, "url", make_url(URL))
        assert set(passwords()) == {"requester"}
        assert client.post("/api/auth/login", json=admin).status_code == 401
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401
    with monkeypatch.context() as patch:
        patch.delenv("CORVO_DISPOSABLE_ROLE_DEMO")
        assert set(passwords()) == {"requester"}
        assert client.post("/api/auth/login", json=admin).status_code == 401
    with api.Session.begin() as session:
        guest = session.get(db.User, "portfolio-public-admin")
        guest.payload = {**guest.payload, "enabled": False}
        session.get(db.User, "portfolio-public-buyer").role = "admin"
    assert set(passwords()) == {"requester"}
    assert client.post("/api/auth/login", json=admin).status_code == 401
    monkeypatch.setenv("CORVO_PUBLIC_REQUESTER", "false")
    assert passwords() == {}

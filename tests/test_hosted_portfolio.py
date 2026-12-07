from unittest.mock import Mock

import pytest

from backend import db, workspace
from portfolio.bootstrap import require_empty_or_marked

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

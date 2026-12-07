"""Migrate an isolated portfolio database and install its fictional fixtures."""
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.db import Dataset, connect
from backend.investigations.fixtures import MARKER, VERSION, seed, workspace_database
from backend.workspace import PORTFOLIO_SCHEMA, hosted_portfolio_requested


def require_empty_or_marked(connection, session):
    inspector = inspect(connection)
    existing = inspector.get_table_names(schema=PORTFOLIO_SCHEMA) + inspector.get_view_names(schema=PORTFOLIO_SCHEMA)
    if not existing:
        return
    marker = session.get(Dataset, MARKER) if Dataset.__tablename__ in existing else None
    if not marker or marker.payload != {"fixture": VERSION}:
        raise RuntimeError("Refusing to migrate an unmarked nonempty hosted portfolio schema")


def seed_fixtures(session, with_valve):
    seed(session)
    if with_valve:
        from portfolio.valve_fixture import seed as seed_valve

        seed_valve(session)


def main(*, with_valve=False):
    url = os.getenv("DATABASE_URL", "")
    if not url or not workspace_database(url):
        raise SystemExit("Set DATABASE_URL to a verified dedicated corvo_portfolio database")
    hosted = hosted_portfolio_requested()
    if hosted:
        # Validates separate credentials before migration.
        from backend.security import seed_portfolio_guest

    engine, factory = connect()
    config = Config("alembic.ini")
    try:
        if hosted:
            with engine.begin() as connection:
                connection.execute(text("SELECT pg_advisory_xact_lock(63827104)"))
                config.attributes["connection"] = connection
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    require_empty_or_marked(connection, session)
                    command.upgrade(config, "head")
                    seed_fixtures(session, with_valve)
                    seed_portfolio_guest(session)
                    session.commit()
        else:
            command.upgrade(config, "head")
            with factory.begin() as session:
                if engine.dialect.name == "postgresql":
                    session.execute(text("SELECT pg_advisory_xact_lock(246813579)"))
                seed_fixtures(session, with_valve)
    finally:
        engine.dispose()
    print("Portfolio fixture ready")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--with-valve", action="store_true")
    main(with_valve=parser.parse_args().with_valve)

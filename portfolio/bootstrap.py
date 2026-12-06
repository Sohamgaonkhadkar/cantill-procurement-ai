"""Migrate a dedicated local database and install the fictional exercise."""
import os

from alembic import command
from alembic.config import Config

from backend.db import connect
from backend.investigations.fixtures import seed, workspace_database


def main():
    url = os.getenv("DATABASE_URL", "")
    if not url or not workspace_database(url):
        raise SystemExit("Set DATABASE_URL to a dedicated localhost database named corvo_portfolio")
    command.upgrade(Config("alembic.ini"), "head")
    engine, factory = connect()
    with factory.begin() as session:
        seed(session)
    engine.dispose()
    print("Portfolio fixture ready")


if __name__ == "__main__":
    main()

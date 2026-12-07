from alembic import context
from sqlalchemy import text

from backend.db import Base, connect


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        if connection.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(135792468)"))
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    engine, _ = connect()
    with engine.connect() as connection:
        migrate(connection)
    engine.dispose()

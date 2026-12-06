"""Index the stable source identity used by the approval ledger."""
import sqlalchemy as sa
from alembic import op

from backend.domain import digest

revision = "006"
down_revision = "005"


def upgrade():
    op.add_column("pr_lines", sa.Column("source_key", sa.String(), nullable=True))
    table = sa.table("pr_lines", sa.column("id", sa.String()), sa.column("payload", sa.JSON()),
                     sa.column("source_key", sa.String()))
    connection = op.get_bind()
    cursor = ""
    while batch := connection.execute(sa.select(table.c.id, table.c.payload)
            .where(table.c.id > cursor).order_by(table.c.id).limit(500)).all():
        connection.execute(table.update().where(table.c.id == sa.bindparam("line_id"))
                           .values(source_key=sa.bindparam("identity")), [
            {"line_id": row.id, "identity": digest([row.payload["pr_no"], row.payload["pr_line"]])}
            for row in batch
        ])
        cursor = batch[-1].id
    # Keep the column nullable during rolling deployments. Existing releases can
    # still accept requests while new application writes supply the source key.
    op.create_index("ix_pr_lines_source_key", "pr_lines", ["source_key"])


def downgrade():
    op.drop_index("ix_pr_lines_source_key", table_name="pr_lines")
    op.drop_column("pr_lines", "source_key")

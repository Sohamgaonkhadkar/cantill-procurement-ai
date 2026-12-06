"""Add persisted investigation cases and review bindings."""
from alembic import op
import sqlalchemy as sa

revision = "005"
down_revision = "004"


def upgrade():
    op.create_table(
        "investigations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("actor", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_investigations_actor", "investigations", ["actor"])
    op.create_table(
        "investigation_reviews",
        sa.Column("run_id", sa.String(), sa.ForeignKey("processing_runs.id"), primary_key=True),
        sa.Column("investigation_id", sa.String(), sa.ForeignKey("investigations.id"), nullable=False),
        sa.Column("requirement_id", sa.String(), nullable=False),
        sa.Column("request_revision", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
    )


def downgrade():
    op.drop_table("investigation_reviews")
    op.drop_table("investigations")

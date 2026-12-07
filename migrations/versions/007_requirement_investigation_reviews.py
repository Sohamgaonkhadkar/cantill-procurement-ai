"""Bind each prepared investigation review to its existing requirement."""
import sqlalchemy as sa
from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.create_table(
        "requirement_investigation_reviews",
        sa.Column("record_id", sa.String(), sa.ForeignKey("run_requirements.id"), primary_key=True),
        sa.Column("investigation_id", sa.String(), sa.ForeignKey("investigations.id"), nullable=False),
        sa.Column("request_revision", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(), nullable=False),
    )


def downgrade():
    op.drop_table("requirement_investigation_reviews")

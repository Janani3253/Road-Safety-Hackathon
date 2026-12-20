"""Store the time that verification expires.

Revision ID: 20261216_0003
Revises: 20261216_0002
"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0003"
down_revision = "20261216_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("verification_expired_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("incidents", "verification_expired_at")

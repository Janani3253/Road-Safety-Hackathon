"""Associate incident reports with their authenticated reporter.

Revision ID: 20261219_0008
Revises: 20261218_0007
"""

from alembic import op
import sqlalchemy as sa


revision = "20261219_0008"
down_revision = "20261218_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("reported_by_user_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_incidents_reported_by_user_id_users",
        "incidents",
        "users",
        ["reported_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "idx_incidents_reported_by_user_id",
        "incidents",
        ["reported_by_user_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_incidents_reported_by_user_id", table_name="incidents")
    op.drop_constraint(
        "fk_incidents_reported_by_user_id_users",
        "incidents",
        type_="foreignkey",
    )
    op.drop_column("incidents", "reported_by_user_id")

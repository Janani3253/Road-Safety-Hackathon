"""Add an idempotency key for mobile incident-report retries.

Revision ID: 20261219_0009
Revises: 20261219_0008
"""

from alembic import op
import sqlalchemy as sa


revision = "20261219_0009"
down_revision = "20261219_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("client_request_id", sa.String(length=100), nullable=True),
    )
    op.create_unique_constraint(
        "uq_incidents_reporter_client_request_id",
        "incidents",
        ["reported_by_user_id", "client_request_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_incidents_reporter_client_request_id",
        "incidents",
        type_="unique",
    )
    op.drop_column("incidents", "client_request_id")

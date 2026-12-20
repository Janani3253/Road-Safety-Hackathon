"""Add user and emergency contact information.

Revision ID: 20261218_0007
Revises: 20261218_0006
"""

from alembic import op
import sqlalchemy as sa


revision = "20261218_0007"
down_revision = "20261218_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("phone_number", sa.String(length=20)))
    op.add_column(
        "users", sa.Column("emergency_contact_name", sa.String(length=150))
    )
    op.add_column(
        "users", sa.Column("emergency_contact_phone", sa.String(length=20))
    )


def downgrade() -> None:
    op.drop_column("users", "emergency_contact_phone")
    op.drop_column("users", "emergency_contact_name")
    op.drop_column("users", "phone_number")

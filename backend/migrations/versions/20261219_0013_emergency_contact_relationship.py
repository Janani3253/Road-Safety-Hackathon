"""Add emergency contact relationship to users.

Revision ID: 20261219_0013
Revises: 20261219_0012
"""

from alembic import context, op
import sqlalchemy as sa


revision = "20261219_0013"
down_revision = "20261219_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "emergency_contact_relationship",
            sa.String(length=80),
            nullable=True,
        ),
    )


def downgrade() -> None:
    if not context.is_offline_mode():
        connection = op.get_bind()
        populated = connection.execute(
            sa.text(
                "SELECT COUNT(*) FROM users "
                "WHERE emergency_contact_relationship IS NOT NULL"
            )
        ).scalar_one()
        if populated:
            raise RuntimeError(
                "Cannot downgrade while emergency contact relationship data exists."
            )
    op.drop_column("users", "emergency_contact_relationship")

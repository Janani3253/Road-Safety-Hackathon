"""Add authentication role constraint.

Revision ID: 20261218_0006
Revises: 20261217_0005
"""

from alembic import op


revision = "20261218_0006"
down_revision = "20261217_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'dispatcher', 'operator')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_role", "users", type_="check")

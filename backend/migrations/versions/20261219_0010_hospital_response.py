"""Add hospital accounts and dispatcher-approved hospital requests.

Revision ID: 20261219_0010
Revises: 20261219_0009
"""

from alembic import context, op
import sqlalchemy as sa


revision = "20261219_0010"
down_revision = "20261219_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("hospital_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_hospital_id_hospitals",
        "users",
        "hospitals",
        ["hospital_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'dispatcher', 'operator', 'hospital')",
    )
    op.create_check_constraint(
        "ck_users_hospital_link",
        "users",
        "(role = 'hospital' AND hospital_id IS NOT NULL) OR "
        "(role != 'hospital' AND hospital_id IS NULL)",
    )
    op.create_table(
        "hospital_requests",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("incident_id", sa.BigInteger(), nullable=False),
        sa.Column("hospital_id", sa.BigInteger(), nullable=False),
        sa.Column("requested_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("responded_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("delivered_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("request_notes", sa.Text(), nullable=True),
        sa.Column("response_reason", sa.Text(), nullable=True),
        sa.Column("information_request", sa.Text(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', "
            "'information_requested', 'expired', 'cancelled')",
            name="ck_hospital_requests_status",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_hospital_requests_incident_id_incidents",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            name="fk_hospital_requests_hospital_id_hospitals",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name="fk_hospital_requests_requested_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["responded_by_user_id"],
            ["users.id"],
            name="fk_hospital_requests_responded_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["delivered_by_user_id"],
            ["users.id"],
            name="fk_hospital_requests_delivered_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "incident_id",
            "hospital_id",
            name="uq_hospital_requests_incident_hospital",
        ),
    )
    op.create_index(
        "idx_hospital_requests_hospital_status",
        "hospital_requests",
        ["hospital_id", "status", "created_at"],
    )
    op.create_index(
        "idx_hospital_requests_incident_status",
        "hospital_requests",
        ["incident_id", "status"],
    )


def downgrade() -> None:
    if not context.is_offline_mode():
        connection = op.get_bind()
        request_count = connection.execute(
            sa.text("SELECT COUNT(*) FROM hospital_requests")
        ).scalar_one()
        hospital_user_count = connection.execute(
            sa.text("SELECT COUNT(*) FROM users WHERE role = 'hospital'")
        ).scalar_one()
        if request_count or hospital_user_count:
            raise RuntimeError(
                "Cannot downgrade while hospital requests or hospital accounts exist; "
                "export and explicitly preserve those records first."
            )

    op.drop_index(
        "idx_hospital_requests_incident_status",
        table_name="hospital_requests",
    )
    op.drop_index(
        "idx_hospital_requests_hospital_status",
        table_name="hospital_requests",
    )
    op.drop_table("hospital_requests")
    op.drop_constraint("ck_users_hospital_link", "users", type_="check")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'dispatcher', 'operator')",
    )
    op.drop_constraint("fk_users_hospital_id_hospitals", "users", type_="foreignkey")
    op.drop_column("users", "hospital_id")

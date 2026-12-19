"""Add consent tracking and reviewed hospital applications.

Revision ID: 20261219_0011
Revises: 20261219_0010
"""

from alembic import context, op
import sqlalchemy as sa


revision = "20261219_0011"
down_revision = "20261219_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "emergency_contact_consent",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "hospitals",
        sa.Column("registration_license_id", sa.String(length=100), nullable=True),
    )
    op.add_column("hospitals", sa.Column("city", sa.String(length=100), nullable=True))
    op.add_column("hospitals", sa.Column("state", sa.String(length=100), nullable=True))
    op.add_column(
        "hospitals", sa.Column("postal_code", sa.String(length=20), nullable=True)
    )
    op.add_column(
        "hospitals",
        sa.Column("emergency_department_phone", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "hospitals",
        sa.Column("reported_ambulance_count", sa.Integer(), nullable=True),
    )
    op.create_table(
        "hospital_applications",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("hospital_name", sa.String(length=180), nullable=False),
        sa.Column("registration_license_id", sa.String(length=100), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("postal_code", sa.String(length=20), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("emergency_department_phone", sa.String(length=30), nullable=False),
        sa.Column("administrator_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("facilities", sa.JSON(), nullable=True),
        sa.Column(
            "reported_ambulance_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("emergency_department_status", sa.String(length=20), nullable=True),
        sa.Column(
            "status",
            sa.String(length=30),
            server_default=sa.text("'pending_verification'"),
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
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
            "status IN ('pending_verification', 'approved', 'rejected')",
            name="ck_hospital_applications_status",
        ),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_hospital_applications_coordinate_pair",
        ),
        sa.CheckConstraint(
            "latitude IS NULL OR latitude BETWEEN -90 AND 90",
            name="ck_hospital_applications_latitude",
        ),
        sa.CheckConstraint(
            "longitude IS NULL OR longitude BETWEEN -180 AND 180",
            name="ck_hospital_applications_longitude",
        ),
        sa.CheckConstraint(
            "reported_ambulance_count >= 0",
            name="ck_hospital_applications_ambulance_count",
        ),
        sa.CheckConstraint(
            "emergency_department_status IS NULL OR "
            "emergency_department_status IN ('ready', 'limited', 'unavailable')",
            name="ck_hospital_applications_emergency_status",
        ),
        sa.CheckConstraint(
            "status = 'pending_verification' OR password_hash IS NULL",
            name="ck_hospital_applications_resolved_password",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_hospital_applications_reviewer_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_hospital_applications_email"),
    )
    op.create_index(
        "idx_hospital_applications_status_created",
        "hospital_applications",
        ["status", "created_at"],
    )


def downgrade() -> None:
    if not context.is_offline_mode():
        connection = op.get_bind()
        if connection.execute(
            sa.text("SELECT COUNT(*) FROM hospital_applications")
        ).scalar_one():
            raise RuntimeError(
                "Cannot downgrade while hospital application records exist."
            )
        if connection.execute(
            sa.text(
                "SELECT COUNT(*) FROM users WHERE emergency_contact_consent = true"
            )
        ).scalar_one():
            raise RuntimeError(
                "Cannot downgrade while emergency-contact consent records exist."
            )
        if connection.execute(
            sa.text(
                "SELECT COUNT(*) FROM hospitals WHERE registration_license_id IS NOT NULL "
                "OR city IS NOT NULL OR state IS NOT NULL OR postal_code IS NOT NULL "
                "OR emergency_department_phone IS NOT NULL "
                "OR reported_ambulance_count IS NOT NULL"
            )
        ).scalar_one():
            raise RuntimeError(
                "Cannot downgrade while reviewed hospital registration data exists."
            )

    op.drop_index(
        "idx_hospital_applications_status_created",
        table_name="hospital_applications",
    )
    op.drop_table("hospital_applications")
    op.drop_column("hospitals", "reported_ambulance_count")
    op.drop_column("hospitals", "emergency_department_phone")
    op.drop_column("hospitals", "postal_code")
    op.drop_column("hospitals", "state")
    op.drop_column("hospitals", "city")
    op.drop_column("hospitals", "registration_license_id")
    op.drop_column("users", "emergency_contact_consent")

"""Create the initial RescuePulse database schema.

Revision ID: 20261216_0001
Revises:
"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=40), server_default=sa.text("'operator'"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_table(
        "hospitals",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'active'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "incidents",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'reported'"), nullable=False),
        sa.Column("location_description", sa.String(length=500), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=10, scale=7), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_incidents_status_created", "incidents", ["status", "created_at"]
    )
    op.create_table(
        "ambulances",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("vehicle_number", sa.String(length=30), nullable=False),
        sa.Column("hospital_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'available'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"], ["hospitals.id"], name="fk_ambulances_hospital"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "vehicle_number", name="uq_ambulances_vehicle_number"
        ),
    )
    op.create_table(
        "victim_assessments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("incident_id", sa.BigInteger(), nullable=False),
        sa.Column("assessed_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assessed_by_user_id"], ["users.id"], name="fk_victim_assessments_user"
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_victim_assessments_incident",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_victim_assessments_incident",
        "victim_assessments",
        ["incident_id"],
    )
    op.create_table(
        "hospital_calls",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("incident_id", sa.BigInteger(), nullable=False),
        sa.Column("hospital_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"], ["hospitals.id"], name="fk_hospital_calls_hospital"
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"], ["incidents.id"], name="fk_hospital_calls_incident"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_hospital_calls_incident", "hospital_calls", ["incident_id"]
    )
    op.create_index(
        "idx_hospital_calls_hospital", "hospital_calls", ["hospital_id"]
    )
    op.create_table(
        "rescue_assignments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("incident_id", sa.BigInteger(), nullable=False),
        sa.Column("ambulance_id", sa.BigInteger(), nullable=False),
        sa.Column("assigned_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'assigned'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["ambulance_id"], ["ambulances.id"], name="fk_rescue_assignments_ambulance"
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"], ["users.id"], name="fk_rescue_assignments_user"
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"], ["incidents.id"], name="fk_rescue_assignments_incident"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_rescue_assignments_ambulance", "rescue_assignments", ["ambulance_id"]
    )
    op.create_index(
        "idx_rescue_assignments_incident", "rescue_assignments", ["incident_id"]
    )


def downgrade() -> None:
    op.drop_index("idx_rescue_assignments_incident", table_name="rescue_assignments")
    op.drop_index("idx_rescue_assignments_ambulance", table_name="rescue_assignments")
    op.drop_table("rescue_assignments")
    op.drop_index("idx_hospital_calls_hospital", table_name="hospital_calls")
    op.drop_index("idx_hospital_calls_incident", table_name="hospital_calls")
    op.drop_table("hospital_calls")
    op.drop_index(
        "idx_victim_assessments_incident", table_name="victim_assessments"
    )
    op.drop_table("victim_assessments")
    op.drop_table("ambulances")
    op.drop_index("idx_incidents_status_created", table_name="incidents")
    op.drop_table("incidents")
    op.drop_table("hospitals")
    op.drop_table("users")


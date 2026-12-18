"""Add Phase 2 incident verification and assessment fields.

Revision ID: 20261216_0002
Revises: 20261216_0001
"""

from alembic import op
import sqlalchemy as sa

revision = "20261216_0002"
down_revision = "20261216_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("accident_type", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "victim_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "reported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "detection_source",
            sa.String(length=30),
            server_default=sa.text("'manual_report'"),
            nullable=False,
        ),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "verification_status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "verification_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "incidents",
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "incidents",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "severity",
            sa.String(length=20),
            server_default=sa.text("'medium'"),
            nullable=False,
        ),
    )
    op.alter_column(
        "incidents",
        "status",
        existing_type=sa.String(length=30),
        server_default=sa.text("'verification_pending'"),
    )
    op.create_check_constraint(
        "ck_incidents_status",
        "incidents",
        "status IN ('reported', 'verification_pending', 'verified', "
        "'assessment_completed', 'ambulance_assigned', 'hospital_assigned', "
        "'rescue_in_progress', 'completed', 'cancelled')",
    )
    op.create_check_constraint(
        "ck_incidents_verification_status",
        "incidents",
        "verification_status IN ('pending', 'confirmed', 'cancelled', 'expired')",
    )
    op.create_check_constraint(
        "ck_incidents_detection_source",
        "incidents",
        "detection_source IN ('manual_report', 'mobile_sensor')",
    )
    op.create_check_constraint(
        "ck_incidents_severity",
        "incidents",
        "severity IN ('low', 'medium', 'high', 'critical')",
    )
    op.create_check_constraint(
        "ck_incidents_victim_count", "incidents", "victim_count >= 0"
    )
    op.create_check_constraint(
        "ck_incidents_latitude",
        "incidents",
        "latitude IS NULL OR latitude BETWEEN -90 AND 90",
    )
    op.create_check_constraint(
        "ck_incidents_longitude",
        "incidents",
        "longitude IS NULL OR longitude BETWEEN -180 AND 180",
    )
    op.create_index(
        "idx_incidents_severity_created", "incidents", ["severity", "created_at"]
    )
    op.create_index(
        "idx_incidents_verification_status", "incidents", ["verification_status"]
    )

    op.add_column(
        "victim_assessments",
        sa.Column(
            "total_victim_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "victim_assessments",
        sa.Column(
            "conscious_victim_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "victim_assessments",
        sa.Column(
            "unconscious_victim_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "victim_assessments",
        sa.Column("visible_injuries", sa.Text(), nullable=True),
    )
    op.add_column(
        "victim_assessments",
        sa.Column("observations", sa.Text(), nullable=True),
    )
    op.add_column(
        "victim_assessments",
        sa.Column(
            "assessed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "victim_assessments",
        sa.Column(
            "priority",
            sa.String(length=20),
            server_default=sa.text("'medium'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_victim_assessments_total_nonnegative",
        "victim_assessments",
        "total_victim_count >= 0",
    )
    op.create_check_constraint(
        "ck_victim_assessments_conscious_nonnegative",
        "victim_assessments",
        "conscious_victim_count >= 0",
    )
    op.create_check_constraint(
        "ck_victim_assessments_unconscious_nonnegative",
        "victim_assessments",
        "unconscious_victim_count >= 0",
    )
    op.create_check_constraint(
        "ck_victim_assessments_counts_within_total",
        "victim_assessments",
        "conscious_victim_count + unconscious_victim_count <= total_victim_count",
    )
    op.create_check_constraint(
        "ck_victim_assessments_priority",
        "victim_assessments",
        "priority IN ('low', 'medium', 'high', 'critical')",
    )
    op.create_index(
        "idx_victim_assessments_assessed_at",
        "victim_assessments",
        ["assessed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_victim_assessments_assessed_at", table_name="victim_assessments"
    )
    op.drop_constraint(
        "ck_victim_assessments_priority",
        "victim_assessments",
        type_="check",
    )
    op.drop_constraint(
        "ck_victim_assessments_counts_within_total",
        "victim_assessments",
        type_="check",
    )
    op.drop_constraint(
        "ck_victim_assessments_unconscious_nonnegative",
        "victim_assessments",
        type_="check",
    )
    op.drop_constraint(
        "ck_victim_assessments_conscious_nonnegative",
        "victim_assessments",
        type_="check",
    )
    op.drop_constraint(
        "ck_victim_assessments_total_nonnegative",
        "victim_assessments",
        type_="check",
    )
    op.drop_column("victim_assessments", "priority")
    op.drop_column("victim_assessments", "assessed_at")
    op.drop_column("victim_assessments", "observations")
    op.drop_column("victim_assessments", "visible_injuries")
    op.drop_column("victim_assessments", "unconscious_victim_count")
    op.drop_column("victim_assessments", "conscious_victim_count")
    op.drop_column("victim_assessments", "total_victim_count")

    op.drop_index("idx_incidents_verification_status", table_name="incidents")
    op.drop_index("idx_incidents_severity_created", table_name="incidents")
    op.drop_constraint("ck_incidents_longitude", "incidents", type_="check")
    op.drop_constraint("ck_incidents_latitude", "incidents", type_="check")
    op.drop_constraint("ck_incidents_victim_count", "incidents", type_="check")
    op.drop_constraint("ck_incidents_severity", "incidents", type_="check")
    op.drop_constraint(
        "ck_incidents_detection_source", "incidents", type_="check"
    )
    op.drop_constraint(
        "ck_incidents_verification_status", "incidents", type_="check"
    )
    op.drop_constraint("ck_incidents_status", "incidents", type_="check")
    op.alter_column(
        "incidents",
        "status",
        existing_type=sa.String(length=30),
        server_default=sa.text("'reported'"),
    )
    op.drop_column("incidents", "severity")
    op.drop_column("incidents", "cancelled_at")
    op.drop_column("incidents", "verified_at")
    op.drop_column("incidents", "verification_expires_at")
    op.drop_column("incidents", "verification_status")
    op.drop_column("incidents", "detection_source")
    op.drop_column("incidents", "reported_at")
    op.drop_column("incidents", "victim_count")
    op.drop_column("incidents", "accident_type")

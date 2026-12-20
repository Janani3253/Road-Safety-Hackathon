"""Add nullable matching data to existing entities.

Revision ID: 20261217_0004
Revises: 20261216_0003
"""

from alembic import op
import sqlalchemy as sa

revision = "20261217_0004"
down_revision = "20261216_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ambulances", sa.Column("latitude", sa.Numeric(10, 7)))
    op.add_column("ambulances", sa.Column("longitude", sa.Numeric(10, 7)))
    op.add_column(
        "ambulances",
        sa.Column("location_updated_at", sa.DateTime(timezone=True)),
    )
    op.create_check_constraint(
        "ck_ambulances_coordinate_pair",
        "ambulances",
        "(latitude IS NULL AND longitude IS NULL) OR "
        "(latitude IS NOT NULL AND longitude IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_ambulances_latitude",
        "ambulances",
        "latitude IS NULL OR latitude BETWEEN -90 AND 90",
    )
    op.create_check_constraint(
        "ck_ambulances_longitude",
        "ambulances",
        "longitude IS NULL OR longitude BETWEEN -180 AND 180",
    )
    op.create_index("idx_ambulances_status", "ambulances", ["status"])

    op.add_column("hospitals", sa.Column("latitude", sa.Numeric(10, 7)))
    op.add_column("hospitals", sa.Column("longitude", sa.Numeric(10, 7)))
    op.add_column("hospitals", sa.Column("facilities", sa.JSON()))
    op.add_column(
        "hospitals",
        sa.Column("emergency_department_status", sa.String(length=20)),
    )
    op.add_column(
        "hospitals",
        sa.Column("operational_data_updated_at", sa.DateTime(timezone=True)),
    )
    op.create_check_constraint(
        "ck_hospitals_coordinate_pair",
        "hospitals",
        "(latitude IS NULL AND longitude IS NULL) OR "
        "(latitude IS NOT NULL AND longitude IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_hospitals_latitude",
        "hospitals",
        "latitude IS NULL OR latitude BETWEEN -90 AND 90",
    )
    op.create_check_constraint(
        "ck_hospitals_longitude",
        "hospitals",
        "longitude IS NULL OR longitude BETWEEN -180 AND 180",
    )
    op.create_check_constraint(
        "ck_hospitals_emergency_department_status",
        "hospitals",
        "emergency_department_status IS NULL OR "
        "emergency_department_status IN ('ready', 'limited', 'unavailable')",
    )
    op.create_index("idx_hospitals_status", "hospitals", ["status"])

    op.add_column(
        "victim_assessments",
        sa.Column("required_facilities", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("victim_assessments", "required_facilities")
    op.drop_index("idx_hospitals_status", table_name="hospitals")
    op.drop_constraint(
        "ck_hospitals_emergency_department_status",
        "hospitals",
        type_="check",
    )
    op.drop_constraint("ck_hospitals_longitude", "hospitals", type_="check")
    op.drop_constraint("ck_hospitals_latitude", "hospitals", type_="check")
    op.drop_constraint(
        "ck_hospitals_coordinate_pair", "hospitals", type_="check"
    )
    op.drop_column("hospitals", "emergency_department_status")
    op.drop_column("hospitals", "operational_data_updated_at")
    op.drop_column("hospitals", "facilities")
    op.drop_column("hospitals", "longitude")
    op.drop_column("hospitals", "latitude")

    op.drop_index("idx_ambulances_status", table_name="ambulances")
    op.drop_constraint("ck_ambulances_longitude", "ambulances", type_="check")
    op.drop_constraint("ck_ambulances_latitude", "ambulances", type_="check")
    op.drop_constraint(
        "ck_ambulances_coordinate_pair", "ambulances", type_="check"
    )
    op.drop_column("ambulances", "location_updated_at")
    op.drop_column("ambulances", "longitude")
    op.drop_column("ambulances", "latitude")

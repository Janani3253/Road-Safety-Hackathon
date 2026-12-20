"""Add shared hospital monitoring and atomic assignment fields to incidents.

Revision ID: 20261219_0014
Revises: 20261219_0013
"""

from alembic import context, op
import sqlalchemy as sa


revision = "20261219_0014"
down_revision = "20261219_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("assigned_hospital_id", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "incidents",
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "incidents",
        sa.Column("response_stage", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "incidents",
        sa.Column(
            "response_stage_updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_incidents_assigned_hospital_id_hospitals",
        "incidents",
        "hospitals",
        ["assigned_hospital_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_incidents_response_stage",
        "incidents",
        "response_stage IS NULL OR response_stage IN ("
        "'accepted', 'ambulance_dispatched', 'reached_scene', "
        "'patient_picked_up', 'reached_hospital', 'treatment_in_progress', 'resolved')",
    )
    op.create_index(
        "idx_incidents_assigned_hospital_id",
        "incidents",
        ["assigned_hospital_id"],
    )


def downgrade() -> None:
    if not context.is_offline_mode():
        connection = op.get_bind()
        assigned_count = connection.execute(
            sa.text(
                "SELECT COUNT(*) FROM incidents "
                "WHERE assigned_hospital_id IS NOT NULL OR response_stage IS NOT NULL"
            )
        ).scalar_one()
        if assigned_count:
            raise RuntimeError(
                "Cannot downgrade while shared hospital assignment records exist."
            )
    op.drop_index("idx_incidents_assigned_hospital_id", table_name="incidents")
    op.drop_constraint("ck_incidents_response_stage", "incidents", type_="check")
    op.drop_constraint(
        "fk_incidents_assigned_hospital_id_hospitals",
        "incidents",
        type_="foreignkey",
    )
    op.drop_column("incidents", "response_stage_updated_at")
    op.drop_column("incidents", "response_stage")
    op.drop_column("incidents", "assigned_at")
    op.drop_column("incidents", "assigned_hospital_id")

"""Add live rescue coordination persistence.

Revision ID: 20261217_0005
Revises: 20261217_0004
"""

from alembic import op
import sqlalchemy as sa


revision = "20261217_0005"
down_revision = "20261217_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "rescue_assignments",
        sa.Column("hospital_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_rescue_assignments_hospital",
        "rescue_assignments",
        "hospitals",
        ["hospital_id"],
        ["id"],
    )
    op.add_column(
        "rescue_assignments",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "hospital_calls",
        sa.Column("response_notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "hospital_calls",
        sa.Column("approved_by_user_id", sa.BigInteger(), nullable=True),
    )
    op.create_foreign_key(
        "fk_hospital_calls_approved_by",
        "hospital_calls",
        "users",
        ["approved_by_user_id"],
        ["id"],
    )
    op.add_column(
        "hospital_calls",
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "hospital_calls",
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "hospital_calls",
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_hospital_calls_status",
        "hospital_calls",
        "status IN ('pending', 'initiated', 'answered', 'failed', 'unavailable')",
    )

    op.create_table(
        "coordination_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("incident_id", sa.BigInteger(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=True),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_coordination_events_incident",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_coordination_events_actor",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_coordination_events_incident",
        "coordination_events",
        ["incident_id"],
    )
    op.create_index(
        "idx_coordination_events_created",
        "coordination_events",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_coordination_events_created", table_name="coordination_events")
    op.drop_index(
        "idx_coordination_events_incident", table_name="coordination_events"
    )
    op.drop_table("coordination_events")
    op.drop_constraint("ck_hospital_calls_status", "hospital_calls", type_="check")
    op.drop_column("hospital_calls", "answered_at")
    op.drop_column("hospital_calls", "initiated_at")
    op.drop_column("hospital_calls", "approved_at")
    op.drop_constraint(
        "fk_hospital_calls_approved_by", "hospital_calls", type_="foreignkey"
    )
    op.drop_column("hospital_calls", "approved_by_user_id")
    op.drop_column("hospital_calls", "response_notes")
    op.drop_constraint(
        "fk_rescue_assignments_hospital",
        "rescue_assignments",
        type_="foreignkey",
    )
    op.drop_column("rescue_assignments", "approved_at")
    op.drop_column("rescue_assignments", "hospital_id")

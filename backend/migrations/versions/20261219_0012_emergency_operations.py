"""Add server escalation, SMS delivery tracking and hospital verification.

Revision ID: 20261219_0012
Revises: 20261219_0011
"""

from alembic import context, op
import sqlalchemy as sa


revision = "20261219_0012"
down_revision = "20261219_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("auto_escalated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "idx_incidents_verification_deadline",
        "incidents",
        ["status", "verification_status", "verification_expires_at"],
    )
    op.add_column(
        "hospitals",
        sa.Column(
            "is_verified",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_table(
        "sms_deliveries",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("incident_id", sa.BigInteger(), nullable=False),
        sa.Column("contact_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "provider", sa.String(length=30), server_default=sa.text("'mock'"), nullable=False
        ),
        sa.Column("provider_message_id", sa.String(length=80), nullable=True),
        sa.Column(
            "status", sa.String(length=30), server_default=sa.text("'queued'"), nullable=False
        ),
        sa.Column(
            "attempt_count", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('queued', 'sending', 'submitted', 'delivered', 'failed', "
            "'undelivered', 'suppressed_no_consent', 'suppressed_no_contact', "
            "'not_configured', 'unknown')",
            name="ck_sms_deliveries_status",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name="fk_sms_deliveries_incident_id_incidents",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["contact_user_id"],
            ["users.id"],
            name="fk_sms_deliveries_contact_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "incident_id",
            "contact_user_id",
            name="uq_sms_deliveries_incident_contact",
        ),
        sa.UniqueConstraint(
            "provider_message_id",
            name="uq_sms_deliveries_provider_message_id",
        ),
    )
    op.create_index(
        "idx_sms_deliveries_status_created",
        "sms_deliveries",
        ["status", "created_at"],
    )

def downgrade() -> None:
    if not context.is_offline_mode():
        connection = op.get_bind()
        sms_count = connection.execute(
            sa.text("SELECT COUNT(*) FROM sms_deliveries")
        ).scalar_one()
        escalated_count = connection.execute(
            sa.text("SELECT COUNT(*) FROM incidents WHERE auto_escalated_at IS NOT NULL")
        ).scalar_one()
        verified_hospital_count = connection.execute(
            sa.text("SELECT COUNT(*) FROM hospitals WHERE is_verified = true")
        ).scalar_one()
        if sms_count or escalated_count or verified_hospital_count:
            raise RuntimeError(
                "Cannot downgrade while SMS delivery, escalation, or verified "
                "hospital records exist."
            )
    op.drop_index(
        "idx_incidents_verification_deadline",
        table_name="incidents",
    )
    op.drop_index("idx_sms_deliveries_status_created", table_name="sms_deliveries")
    op.drop_table("sms_deliveries")
    op.drop_column("hospitals", "is_verified")
    op.drop_column("incidents", "auto_escalated_at")

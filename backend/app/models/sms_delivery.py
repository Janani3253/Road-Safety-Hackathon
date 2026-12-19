from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class SmsDelivery(Base):
    __tablename__ = "sms_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'sending', 'submitted', 'delivered', 'failed', "
            "'undelivered', 'suppressed_no_consent', 'suppressed_no_contact', "
            "'not_configured', 'unknown')",
            name="ck_sms_deliveries_status",
        ),
        UniqueConstraint(
            "incident_id",
            "contact_user_id",
            name="uq_sms_deliveries_incident_contact",
        ),
        Index("idx_sms_deliveries_status_created", "status", "created_at"),
        UniqueConstraint(
            "provider_message_id",
            name="uq_sms_deliveries_provider_message_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "incidents.id",
            name="fk_sms_deliveries_incident_id_incidents",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    contact_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "users.id",
            name="fk_sms_deliveries_contact_user_id_users",
            ondelete="SET NULL",
        ),
    )
    provider: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'mock'")
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default=text("'queued'")
    )
    attempt_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    last_error_code: Mapped[str | None] = mapped_column(String(80))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

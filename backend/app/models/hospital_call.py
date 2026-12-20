from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class HospitalCall(Base):
    __tablename__ = "hospital_calls"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'initiated', 'answered', 'failed', 'unavailable')",
            name="ck_hospital_calls_status",
        ),
        Index("idx_hospital_calls_incident", "incident_id"),
        Index("idx_hospital_calls_hospital", "hospital_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("incidents.id", name="fk_hospital_calls_incident"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("hospitals.id", name="fk_hospital_calls_hospital"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending", server_default=text("'pending'")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    response_notes: Mapped[str | None] = mapped_column(Text)
    approved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", name="fk_hospital_calls_approved_by")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    initiated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


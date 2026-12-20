from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class HospitalRequest(Base):
    __tablename__ = "hospital_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', "
            "'information_requested', 'expired', 'cancelled')",
            name="ck_hospital_requests_status",
        ),
        UniqueConstraint(
            "incident_id",
            "hospital_id",
            name="uq_hospital_requests_incident_hospital",
        ),
        Index(
            "idx_hospital_requests_hospital_status",
            "hospital_id",
            "status",
            "created_at",
        ),
        Index(
            "idx_hospital_requests_incident_status",
            "incident_id",
            "status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "incidents.id",
            name="fk_hospital_requests_incident_id_incidents",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "hospitals.id",
            name="fk_hospital_requests_hospital_id_hospitals",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    requested_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "users.id",
            name="fk_hospital_requests_requested_by_user_id_users",
            ondelete="SET NULL",
        ),
    )
    responded_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "users.id",
            name="fk_hospital_requests_responded_by_user_id_users",
            ondelete="SET NULL",
        ),
    )
    delivered_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "users.id",
            name="fk_hospital_requests_delivered_by_user_id_users",
            ondelete="SET NULL",
        ),
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, server_default="pending"
    )
    request_notes: Mapped[str | None] = mapped_column(Text)
    response_reason: Mapped[str | None] = mapped_column(Text)
    information_request: Mapped[str | None] = mapped_column(Text)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

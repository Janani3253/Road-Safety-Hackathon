from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('reported', 'verification_pending', 'verified', "
            "'assessment_completed', 'ambulance_assigned', 'hospital_assigned', "
            "'rescue_in_progress', 'completed', 'cancelled')",
            name="ck_incidents_status",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'confirmed', 'cancelled', 'expired')",
            name="ck_incidents_verification_status",
        ),
        CheckConstraint(
            "detection_source IN ('manual_report', 'mobile_sensor')",
            name="ck_incidents_detection_source",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_incidents_severity",
        ),
        CheckConstraint("victim_count >= 0", name="ck_incidents_victim_count"),
        CheckConstraint(
            "latitude IS NULL OR latitude BETWEEN -90 AND 90",
            name="ck_incidents_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR longitude BETWEEN -180 AND 180",
            name="ck_incidents_longitude",
        ),
        UniqueConstraint(
            "reported_by_user_id",
            "client_request_id",
            name="uq_incidents_reporter_client_request_id",
        ),
        CheckConstraint(
            "response_stage IS NULL OR response_stage IN ("
            "'accepted', 'ambulance_dispatched', 'reached_scene', "
            "'patient_picked_up', 'reached_hospital', 'treatment_in_progress', 'resolved')",
            name="ck_incidents_response_stage",
        ),
        Index("idx_incidents_status_created", "status", "created_at"),
        Index(
            "idx_incidents_verification_deadline",
            "status",
            "verification_status",
            "verification_expires_at",
        ),
        Index("idx_incidents_severity_created", "severity", "created_at"),
        Index("idx_incidents_verification_status", "verification_status"),
        Index("idx_incidents_reported_by_user_id", "reported_by_user_id"),
        Index("idx_incidents_assigned_hospital_id", "assigned_hospital_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    reported_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "users.id",
            name="fk_incidents_reported_by_user_id_users",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    client_request_id: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="verification_pending",
        server_default=text("'verification_pending'"),
    )
    location_description: Mapped[str | None] = mapped_column(String(500))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    accident_type: Mapped[str | None] = mapped_column(String(80))
    victim_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    detection_source: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="manual_report",
        server_default=text("'manual_report'"),
    )
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default=text("'pending'")
    )
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium", server_default=text("'medium'")
    )
    verification_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_expired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    auto_escalated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_hospital_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "hospitals.id",
            name="fk_incidents_assigned_hospital_id_hospitals",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_stage: Mapped[str | None] = mapped_column(String(40))
    response_stage_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    assessments: Mapped[list["VictimAssessment"]] = relationship(
        back_populates="incident"
    )


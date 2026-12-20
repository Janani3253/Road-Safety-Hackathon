from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class HospitalApplication(Base):
    __tablename__ = "hospital_applications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_verification', 'approved', 'rejected')",
            name="ck_hospital_applications_status",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_hospital_applications_coordinate_pair",
        ),
        CheckConstraint(
            "latitude IS NULL OR latitude BETWEEN -90 AND 90",
            name="ck_hospital_applications_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR longitude BETWEEN -180 AND 180",
            name="ck_hospital_applications_longitude",
        ),
        CheckConstraint(
            "reported_ambulance_count >= 0",
            name="ck_hospital_applications_ambulance_count",
        ),
        CheckConstraint(
            "emergency_department_status IS NULL OR "
            "emergency_department_status IN ('ready', 'limited', 'unavailable')",
            name="ck_hospital_applications_emergency_status",
        ),
        CheckConstraint(
            "status = 'pending_verification' OR password_hash IS NULL",
            name="ck_hospital_applications_resolved_password",
        ),
        UniqueConstraint("email", name="uq_hospital_applications_email"),
        Index(
            "idx_hospital_applications_status_created",
            "status",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    hospital_name: Mapped[str] = mapped_column(String(180), nullable=False)
    registration_license_id: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    emergency_department_phone: Mapped[str] = mapped_column(
        String(30), nullable=False
    )
    administrator_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    facilities: Mapped[list[str] | None] = mapped_column(JSON)
    reported_ambulance_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    emergency_department_status: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        server_default=text("'pending_verification'"),
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "users.id",
            name="fk_hospital_applications_reviewer_users",
            ondelete="SET NULL",
        ),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

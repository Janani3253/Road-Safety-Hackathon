from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint(
            "role IN ('admin', 'dispatcher', 'operator', 'hospital')",
            name="ck_users_role",
        ),
        CheckConstraint(
            "(role = 'hospital' AND hospital_id IS NOT NULL) OR "
            "(role != 'hospital' AND hospital_id IS NULL)",
            name="ck_users_hospital_link",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(20))
    emergency_contact_name: Mapped[str | None] = mapped_column(String(150))
    emergency_contact_relationship: Mapped[str | None] = mapped_column(String(80))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(20))
    emergency_contact_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(40), nullable=False, default="operator", server_default=text("'operator'")
    )
    hospital_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "hospitals.id",
            name="fk_users_hospital_id_hospitals",
            ondelete="RESTRICT",
        ),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


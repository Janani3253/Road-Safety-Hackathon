from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class RescueAssignment(Base):
    __tablename__ = "rescue_assignments"
    __table_args__ = (
        Index("idx_rescue_assignments_incident", "incident_id"),
        Index("idx_rescue_assignments_ambulance", "ambulance_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("incidents.id", name="fk_rescue_assignments_incident"),
        nullable=False,
    )
    ambulance_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ambulances.id", name="fk_rescue_assignments_ambulance"),
        nullable=False,
    )
    hospital_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("hospitals.id", name="fk_rescue_assignments_hospital"),
    )
    assigned_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", name="fk_rescue_assignments_user")
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="assigned", server_default=text("'assigned'")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


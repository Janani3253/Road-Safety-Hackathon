from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.models.user import User


def ensure_incident_access(db: Session, incident_id: int, user: User) -> None:
    if user.role in {"dispatcher", "admin"}:
        return
    incident = db.scalar(select(Incident).where(Incident.id == incident_id))
    if incident is None or incident.reported_by_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )

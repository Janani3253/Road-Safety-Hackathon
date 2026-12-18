from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.incident import Incident
from app.models.victim_assessment import VictimAssessment
from app.schemas.incidents import IncidentCreate, IncidentStatus, IncidentUpdate, Severity
from app.services.persistence import PersistenceConflict, commit_session

STATUS_TRANSITIONS: dict[str, set[str]] = {
    "reported": {"verification_pending", "cancelled"},
    "verification_pending": {"cancelled"},
    "verified": {"assessment_completed", "cancelled"},
    "assessment_completed": {"ambulance_assigned", "cancelled"},
    "ambulance_assigned": {"hospital_assigned", "cancelled"},
    "hospital_assigned": {"rescue_in_progress", "cancelled"},
    "rescue_in_progress": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


class IncidentNotFound(Exception):
    pass


class IncidentConflict(Exception):
    pass


def _get_incident(
    db: Session, incident_id: int, *, for_update: bool = False
) -> Incident:
    query = select(Incident).where(Incident.id == incident_id)
    if for_update:
        query = query.with_for_update()
    incident = db.scalar(query)
    if incident is None:
        raise IncidentNotFound
    return incident


def create_incident(
    db: Session,
    data: IncidentCreate,
    *,
    reporter_user_id: int,
) -> Incident:
    client_request_id = data.client_request_id
    if client_request_id is not None:
        existing = db.scalar(
            select(Incident).where(
                Incident.reported_by_user_id == reporter_user_id,
                Incident.client_request_id == client_request_id,
            )
        )
        if existing is not None:
            return existing

    now = datetime.now(UTC)
    incident = Incident(
        **data.model_dump(),
        reported_by_user_id=reporter_user_id,
        status=IncidentStatus.verification_pending.value,
        verification_status="pending",
        reported_at=now,
        verification_expires_at=now
        + timedelta(minutes=get_settings().incident_verification_timeout_minutes),
    )
    db.add(incident)
    try:
        commit_session(db)
    except PersistenceConflict:
        if client_request_id is not None:
            existing = db.scalar(
                select(Incident).where(
                    Incident.reported_by_user_id == reporter_user_id,
                    Incident.client_request_id == client_request_id,
                )
            )
            if existing is not None:
                return existing
        raise
    db.refresh(incident)
    return incident


def list_incidents(
    db: Session,
    *,
    status: IncidentStatus | None,
    severity: Severity | None,
    limit: int,
    offset: int,
) -> tuple[list[Incident], int]:
    filters: list[Any] = []
    if status is not None:
        filters.append(Incident.status == status.value)
    if severity is not None:
        filters.append(Incident.severity == severity.value)

    total = db.scalar(
        select(func.count()).select_from(Incident).where(*filters)
    ) or 0
    items = list(
        db.scalars(
            select(Incident)
            .where(*filters)
            .order_by(Incident.reported_at.desc(), Incident.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return items, total


def get_incident(db: Session, incident_id: int) -> Incident:
    return _get_incident(db, incident_id)


def update_incident(
    db: Session, incident_id: int, changes: dict[str, Any]
) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    for field, value in changes.items():
        setattr(incident, field, value.value if hasattr(value, "value") else value)
    commit_session(db)
    db.refresh(incident)
    return incident


def update_incident_status(
    db: Session, incident_id: int, new_status: IncidentStatus
) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    target = new_status.value
    if target == incident.status:
        return incident
    if target not in STATUS_TRANSITIONS.get(incident.status, set()):
        raise IncidentConflict(
            f"Status transition from {incident.status} to {target} is not allowed"
        )
    if target == "assessment_completed":
        assessment_count = db.scalar(
            select(func.count())
            .select_from(VictimAssessment)
            .where(VictimAssessment.incident_id == incident_id)
        ) or 0
        if assessment_count == 0:
            raise IncidentConflict(
                "A victim assessment is required before completing assessment status"
            )
    incident.status = target
    if target == "cancelled":
        if incident.verification_status == "pending":
            incident.verification_status = "cancelled"
        incident.cancelled_at = datetime.now(UTC)
        from app.services.hospital_requests import close_open_hospital_requests

        close_open_hospital_requests(
            db,
            incident_id,
            actor_user_id=None,
            reason="incident_cancelled",
        )
    commit_session(db)
    db.refresh(incident)
    return incident


def _verification_deadline(incident: Incident) -> datetime:
    if incident.verification_expires_at is not None:
        deadline = incident.verification_expires_at
    else:
        deadline = incident.reported_at + timedelta(
            minutes=get_settings().incident_verification_timeout_minutes
        )
    if deadline.tzinfo is None:
        return deadline.replace(tzinfo=UTC)
    return deadline.astimezone(UTC)


def confirm_incident(db: Session, incident_id: int) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    if incident.verification_status != "pending" or incident.status not in {
        "reported",
        "verification_pending",
    }:
        raise IncidentConflict("Only incidents awaiting verification can be confirmed")
    now = datetime.now(UTC)
    if now >= _verification_deadline(incident):
        raise IncidentConflict(
            "The verification window has expired; expire the incident instead"
        )
    incident.verification_status = "confirmed"
    incident.verified_at = now
    incident.status = "verified"
    commit_session(db)
    db.refresh(incident)
    return incident


def cancel_incident(db: Session, incident_id: int) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    if incident.verification_status != "pending" or incident.status not in {
        "reported",
        "verification_pending",
    }:
        raise IncidentConflict(
            "Only incidents awaiting verification can be cancelled as a false alarm"
        )
    incident.verification_status = "cancelled"
    incident.status = "cancelled"
    incident.cancelled_at = datetime.now(UTC)
    commit_session(db)
    db.refresh(incident)
    return incident


def expire_incident_verification(db: Session, incident_id: int) -> Incident:
    incident = _get_incident(db, incident_id, for_update=True)
    if incident.verification_status == "expired":
        return incident
    if incident.verification_status != "pending" or incident.status not in {
        "reported",
        "verification_pending",
    }:
        raise IncidentConflict("Only pending incident verification can expire")
    now = datetime.now(UTC)
    if now < _verification_deadline(incident):
        raise IncidentConflict("The configured verification timeout has not elapsed")
    incident.verification_status = "expired"
    incident.status = "cancelled"
    incident.verification_expired_at = now
    incident.cancelled_at = now
    commit_session(db)
    db.refresh(incident)
    return incident

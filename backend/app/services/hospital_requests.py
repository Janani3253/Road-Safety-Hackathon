from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.coordination_event import CoordinationEvent
from app.models.hospital import Hospital
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.user import User
from app.models.victim_assessment import VictimAssessment
from app.schemas.hospitals import (
    HospitalAssessmentSummary,
    HospitalIncidentSummary,
    HospitalOperationsOverview,
    HospitalRead,
    HospitalRequestRead,
)
from app.services.coordination import CoordinationConflict, CoordinationNotFound, _incident
from app.services.persistence import PersistenceConflict, commit_session


def _event(
    db: Session,
    *,
    incident_id: int,
    event_type: str,
    status: str,
    actor_user_id: int | None,
    details: dict,
) -> None:
    db.add(
        CoordinationEvent(
            incident_id=incident_id,
            event_type=event_type,
            status=status,
            actor_user_id=actor_user_id,
            details=details,
        )
    )


def close_open_hospital_requests(
    db: Session,
    incident_id: int,
    *,
    actor_user_id: int | None,
    reason: str,
) -> list[tuple[int, int]]:
    requests = list(
        db.scalars(
            select(HospitalRequest)
            .where(
                HospitalRequest.incident_id == incident_id,
                HospitalRequest.status.in_(("pending", "information_requested")),
            )
            .with_for_update()
        )
    )
    for request in requests:
        request.status = "cancelled"
        request.updated_at = datetime.now(UTC)
        _event(
            db,
            incident_id=incident_id,
            event_type="hospital_request_cancelled",
            status="cancelled",
            actor_user_id=actor_user_id,
            details={
                "hospital_request_id": request.id,
                "hospital_id": request.hospital_id,
                "reason": reason,
            },
        )
    return [(request.id, request.hospital_id) for request in requests]


def _latest_assessment(db: Session, incident_id: int) -> VictimAssessment | None:
    return db.scalar(
        select(VictimAssessment)
        .where(VictimAssessment.incident_id == incident_id)
        .order_by(VictimAssessment.assessed_at.desc(), VictimAssessment.id.desc())
        .limit(1)
    )


def _request_read(
    db: Session,
    request: HospitalRequest,
    hospital: Hospital,
    incident: Incident,
) -> HospitalRequestRead:
    assessment = _latest_assessment(db, incident.id)
    assessment_summary = (
        HospitalAssessmentSummary(
            assessed_at=assessment.assessed_at,
            total_victim_count=assessment.total_victim_count,
            conscious_victim_count=assessment.conscious_victim_count,
            unconscious_victim_count=assessment.unconscious_victim_count,
            visible_injuries=assessment.visible_injuries,
            observations=assessment.observations,
            required_facilities=assessment.required_facilities,
            priority=assessment.priority,
        )
        if assessment is not None
        else None
    )
    return HospitalRequestRead(
        id=request.id,
        incident_id=incident.id,
        hospital_id=hospital.id,
        hospital_name=hospital.name,
        status=request.status,
        request_notes=request.request_notes,
        response_reason=request.response_reason,
        information_request=request.information_request,
        delivered_at=request.delivered_at,
        responded_at=request.responded_at,
        expires_at=request.expires_at,
        created_at=request.created_at,
        incident=HospitalIncidentSummary(
            id=incident.id,
            status=incident.status,
            verification_status=incident.verification_status,
            severity=incident.severity,
            location_description=incident.location_description,
            latitude=float(incident.latitude) if incident.latitude is not None else None,
            longitude=float(incident.longitude) if incident.longitude is not None else None,
            accident_type=incident.accident_type,
            victim_count=incident.victim_count,
            created_at=incident.created_at,
            assessment=assessment_summary,
        ),
    )


def list_requests_for_incident(
    db: Session,
    incident_id: int,
) -> list[HospitalRequestRead]:
    rows = db.execute(
        select(HospitalRequest, Hospital, Incident)
        .join(Hospital, Hospital.id == HospitalRequest.hospital_id)
        .join(Incident, Incident.id == HospitalRequest.incident_id)
        .where(HospitalRequest.incident_id == incident_id)
        .order_by(HospitalRequest.created_at.desc(), HospitalRequest.id.desc())
    ).all()
    return [_request_read(db, request, hospital, incident) for request, hospital, incident in rows]


def create_hospital_request(
    db: Session,
    incident_id: int,
    hospital_id: int,
    dispatcher: User,
    request_notes: str | None,
    expires_at: datetime | None = None,
) -> tuple[HospitalRequestRead, bool]:
    incident = _incident(db, incident_id)
    hospital = db.scalar(
        select(Hospital).where(Hospital.id == hospital_id).with_for_update()
    )
    if hospital is None:
        raise CoordinationNotFound("Hospital not found")
    if hospital.status != "active":
        raise CoordinationConflict("Hospital is not explicitly active")

    existing = db.scalar(
        select(HospitalRequest).where(
            HospitalRequest.incident_id == incident.id,
            HospitalRequest.hospital_id == hospital.id,
        )
    )
    if existing is not None:
        return _request_read(db, existing, hospital, incident), False

    request = HospitalRequest(
        incident_id=incident.id,
        hospital_id=hospital.id,
        requested_by_user_id=dispatcher.id,
        status="pending",
        request_notes=request_notes,
        expires_at=expires_at,
    )
    db.add(request)
    _event(
        db,
        incident_id=incident.id,
        event_type="hospital_request_created",
        status="pending",
        actor_user_id=dispatcher.id,
        details={"hospital_id": hospital.id},
    )
    try:
        commit_session(db)
    except PersistenceConflict:
        raise CoordinationConflict(
            "A hospital request for this incident and hospital already exists"
        ) from None
    db.refresh(request)
    return _request_read(db, request, hospital, incident), True


def cancel_hospital_request(
    db: Session,
    incident_id: int,
    request_id: int,
    dispatcher: User,
) -> HospitalRequestRead:
    request = db.scalar(
        select(HospitalRequest)
        .where(
            HospitalRequest.id == request_id,
            HospitalRequest.incident_id == incident_id,
        )
        .with_for_update()
    )
    if request is None:
        raise CoordinationNotFound("Hospital request not found")
    if request.status not in {"pending", "information_requested"}:
        raise CoordinationConflict("Only unresolved hospital requests can be cancelled")
    request.status = "cancelled"
    request.updated_at = datetime.now(UTC)
    hospital = db.get(Hospital, request.hospital_id)
    incident = db.get(Incident, request.incident_id)
    if hospital is None or incident is None:
        raise CoordinationNotFound("Hospital request references unavailable data")
    _event(
        db,
        incident_id=incident_id,
        event_type="hospital_request_cancelled",
        status="cancelled",
        actor_user_id=dispatcher.id,
        details={"hospital_request_id": request.id, "hospital_id": hospital.id},
    )
    commit_session(db)
    db.refresh(request)
    return _request_read(db, request, hospital, incident)


def get_hospital_operations(
    db: Session,
    user: User,
    limit: int = 100,
) -> HospitalOperationsOverview:
    if user.hospital_id is None:
        raise CoordinationConflict("Hospital account is not linked to a hospital")
    hospital = db.scalar(
        select(Hospital).where(Hospital.id == user.hospital_id)
    )
    if hospital is None or hospital.status != "active":
        raise CoordinationNotFound("Hospital is unavailable")

    rows = db.execute(
        select(HospitalRequest, Incident)
        .join(Incident, Incident.id == HospitalRequest.incident_id)
        .where(HospitalRequest.hospital_id == hospital.id)
        .order_by(HospitalRequest.created_at.desc(), HospitalRequest.id.desc())
        .limit(limit)
    ).all()
    requests = [
        _request_read(db, request, hospital, incident)
        for request, incident in rows
    ]
    counts = dict(
        db.execute(
            select(HospitalRequest.status, func.count())
            .where(HospitalRequest.hospital_id == hospital.id)
            .group_by(HospitalRequest.status)
        ).all()
    )
    active_incident_statuses = {
        "verified",
        "assessment_completed",
        "ambulance_assigned",
        "hospital_assigned",
        "rescue_in_progress",
    }
    currently_accepted = db.scalar(
        select(func.count())
        .select_from(HospitalRequest)
        .join(Incident, Incident.id == HospitalRequest.incident_id)
        .where(
            HospitalRequest.hospital_id == hospital.id,
            HospitalRequest.status == "accepted",
            Incident.status.in_(active_incident_statuses),
        )
    ) or 0
    return HospitalOperationsOverview(
        hospital=HospitalRead.model_validate(hospital),
        requests=requests,
        pending_count=counts.get("pending", 0),
        accepted_count=counts.get("accepted", 0),
        rejected_count=counts.get("rejected", 0),
        information_requested_count=counts.get("information_requested", 0),
        cancelled_count=counts.get("cancelled", 0),
        expired_count=counts.get("expired", 0),
        currently_accepted_count=currently_accepted,
    )


def acknowledge_hospital_request(
    db: Session,
    request_id: int,
    hospital_user: User,
) -> HospitalRequestRead:
    request = db.scalar(
        select(HospitalRequest)
        .where(
            HospitalRequest.id == request_id,
            HospitalRequest.hospital_id == hospital_user.hospital_id,
        )
        .with_for_update()
    )
    if request is None:
        raise CoordinationNotFound("Hospital request not found")
    if request.status != "pending":
        raise CoordinationConflict("This hospital request is no longer pending")
    if request.delivered_at is None:
        request.delivered_at = datetime.now(UTC)
        request.delivered_by_user_id = hospital_user.id
        _event(
            db,
            incident_id=request.incident_id,
            event_type="hospital_request_delivered",
            status="pending",
            actor_user_id=hospital_user.id,
            details={"hospital_request_id": request.id},
        )
        commit_session(db)
        db.refresh(request)
    hospital = db.get(Hospital, request.hospital_id)
    incident = db.get(Incident, request.incident_id)
    if hospital is None or incident is None:
        raise CoordinationNotFound("Hospital request references unavailable data")
    return _request_read(db, request, hospital, incident)


def respond_to_hospital_request(
    db: Session,
    request_id: int,
    hospital_user: User,
    decision: str,
    response_reason: str | None,
    information_request: str | None,
) -> HospitalRequestRead:
    request = db.scalar(
        select(HospitalRequest)
        .where(
            HospitalRequest.id == request_id,
            HospitalRequest.hospital_id == hospital_user.hospital_id,
        )
    )
    if request is None:
        raise CoordinationNotFound("Hospital request not found")
    incident = db.scalar(
        select(Incident)
        .where(Incident.id == request.incident_id)
        .with_for_update()
    )
    if incident is None:
        raise CoordinationNotFound("Incident not found")
    request = db.scalar(
        select(HospitalRequest)
        .where(
            HospitalRequest.id == request_id,
            HospitalRequest.hospital_id == hospital_user.hospital_id,
        )
        .with_for_update()
    )
    if request is None:
        raise CoordinationNotFound("Hospital request not found")
    if request.status != "pending":
        raise CoordinationConflict("This hospital request has already been resolved")
    if request.delivered_at is None:
        raise CoordinationConflict("Acknowledge the request before responding")
    if (
        incident.verification_status != "confirmed"
        or incident.status
        not in {
            "verified",
            "assessment_completed",
            "ambulance_assigned",
            "hospital_assigned",
            "rescue_in_progress",
        }
    ):
        request.status = "cancelled"
        commit_session(db)
        raise CoordinationConflict("Incident is no longer active for hospital response")

    request.status = decision
    request.response_reason = response_reason
    request.information_request = information_request
    request.responded_by_user_id = hospital_user.id
    request.responded_at = datetime.now(UTC)
    _event(
        db,
        incident_id=request.incident_id,
        event_type="hospital_request_responded",
        status=decision,
        actor_user_id=hospital_user.id,
        details={"hospital_request_id": request.id},
    )
    commit_session(db)
    db.refresh(request)
    hospital = db.get(Hospital, request.hospital_id)
    if hospital is None:
        raise CoordinationNotFound("Hospital not found")
    return _request_read(db, request, hospital, incident)


def update_hospital_operations(
    db: Session,
    user: User,
    emergency_department_status: str | None,
    facilities: list[str],
) -> HospitalRead:
    if user.hospital_id is None:
        raise CoordinationConflict("Hospital account is not linked to a hospital")
    hospital = db.scalar(
        select(Hospital)
        .where(Hospital.id == user.hospital_id)
        .with_for_update()
    )
    if hospital is None or hospital.status != "active":
        raise CoordinationNotFound("Hospital is unavailable")
    hospital.emergency_department_status = emergency_department_status
    hospital.facilities = facilities
    hospital.operational_data_updated_at = datetime.now(UTC)
    commit_session(db)
    db.refresh(hospital)
    return HospitalRead.model_validate(hospital)

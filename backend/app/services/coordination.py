from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ambulance import Ambulance
from app.models.coordination_event import CoordinationEvent
from app.models.hospital import Hospital
from app.models.hospital_call import HospitalCall
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.rescue_assignment import RescueAssignment
from app.models.user import User
from app.services.persistence import PersistenceConflict, commit_session


ACTIVE_RESCUE_STATUSES = {
    "verified",
    "assessment_completed",
    "ambulance_assigned",
    "hospital_assigned",
    "rescue_in_progress",
}
RESCUE_PROGRESS_TRANSITIONS = {
    "assigned": {"en_route", "cancelled"},
    "en_route": {"arrived", "cancelled"},
    "arrived": {"transporting", "cancelled"},
    "transporting": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}
ACTIVE_ASSIGNMENT_STATUSES = {"assigned", "en_route", "arrived", "transporting"}


class CoordinationNotFound(Exception):
    pass


class CoordinationConflict(Exception):
    pass


def _incident(db: Session, incident_id: int) -> Incident:
    incident = db.scalar(
        select(Incident).where(Incident.id == incident_id).with_for_update()
    )
    if incident is None:
        raise CoordinationNotFound("Incident not found")
    if incident.verification_status != "confirmed":
        raise CoordinationConflict("Only confirmed incidents can be coordinated")
    if incident.status not in ACTIVE_RESCUE_STATUSES:
        raise CoordinationConflict(
            "Incident is not active and cannot receive rescue coordination"
        )
    return incident


def _approval_user(db: Session, user_id: int) -> User:
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise CoordinationNotFound("Approval user not found")
    if not user.is_active:
        raise CoordinationConflict("Approval user is not active")
    if user.role not in {"dispatcher", "admin"}:
        raise CoordinationConflict("Approval user is not authorized for coordination")
    return user


def _event(
    db: Session,
    incident_id: int,
    event_type: str,
    *,
    status: str | None,
    actor_user_id: int | None,
    details: dict,
) -> CoordinationEvent:
    event = CoordinationEvent(
        incident_id=incident_id,
        event_type=event_type,
        status=status,
        actor_user_id=actor_user_id,
        details=details,
    )
    db.add(event)
    return event


def assign_ambulance(
    db: Session,
    incident_id: int,
    ambulance_id: int,
    approved_by_user_id: int,
    notes: str | None,
) -> RescueAssignment:
    incident = _incident(db, incident_id)
    approval = _approval_user(db, approved_by_user_id)
    active_assignment = db.scalar(
        select(RescueAssignment)
        .where(
            RescueAssignment.incident_id == incident_id,
            RescueAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
        )
        .limit(1)
        .with_for_update()
    )
    if active_assignment is not None:
        raise CoordinationConflict(
            "Incident already has an active ambulance assignment"
        )
    ambulance = db.scalar(
        select(Ambulance)
        .where(Ambulance.id == ambulance_id)
        .with_for_update()
    )
    if ambulance is None:
        raise CoordinationNotFound("Ambulance not found")
    if ambulance.status != "available":
        raise CoordinationConflict(
            "Ambulance is not explicitly available and cannot be assigned"
        )

    now = datetime.now(UTC)
    assignment = RescueAssignment(
        incident_id=incident_id,
        ambulance_id=ambulance_id,
        assigned_by_user_id=approval.id,
        status="assigned",
        approved_at=now,
    )
    db.add(assignment)
    incident.status = "ambulance_assigned"
    ambulance.status = "assigned"
    _event(
        db,
        incident_id,
        "ambulance_assigned",
        status="assigned",
        actor_user_id=approval.id,
        details={
            "ambulance_id": ambulance.id,
            "vehicle_number": ambulance.vehicle_number,
            "approved": True,
            "notes": notes,
        },
    )
    commit_session(db)
    db.refresh(assignment)
    return assignment


def select_hospital(
    db: Session,
    incident_id: int,
    hospital_id: int,
    approved_by_user_id: int,
    notes: str | None,
) -> RescueAssignment:
    incident = _incident(db, incident_id)
    approval = _approval_user(db, approved_by_user_id)
    hospital = db.scalar(select(Hospital).where(Hospital.id == hospital_id))
    if hospital is None:
        raise CoordinationNotFound("Hospital not found")
    if hospital.status != "active":
        raise CoordinationConflict("Hospital is not explicitly active")

    assignment = db.scalar(
        select(RescueAssignment)
        .where(RescueAssignment.incident_id == incident_id)
        .order_by(RescueAssignment.created_at.desc(), RescueAssignment.id.desc())
        .limit(1)
    )
    if assignment is None:
        raise CoordinationConflict(
            "An ambulance assignment is required before hospital selection"
        )
    if assignment.hospital_id is not None:
        if assignment.hospital_id != hospital.id:
            raise CoordinationConflict(
                "A hospital is already selected for this incident"
            )
        return assignment

    accepted_request = db.scalar(
        select(HospitalRequest.id).where(
            HospitalRequest.incident_id == incident_id,
            HospitalRequest.hospital_id == hospital.id,
            HospitalRequest.status == "accepted",
        )
    )
    if accepted_request is None:
        raise CoordinationConflict(
            "The hospital must accept its request before it can be selected"
        )

    now = datetime.now(UTC)
    assignment.hospital_id = hospital.id
    assignment.approved_at = now
    incident.status = "hospital_assigned"
    _event(
        db,
        incident_id,
        "hospital_selected",
        status="hospital_assigned",
        actor_user_id=approval.id,
        details={
            "hospital_id": hospital.id,
            "hospital_name": hospital.name,
            "approved": True,
            "notes": notes,
        },
    )
    commit_session(db)
    db.refresh(assignment)
    return assignment


def update_rescue_progress(
    db: Session,
    incident_id: int,
    assignment_id: int,
    status: str,
    approved_by_user_id: int,
    notes: str | None,
) -> RescueAssignment:
    incident = _incident(db, incident_id)
    approval = _approval_user(db, approved_by_user_id)
    assignment = db.scalar(
        select(RescueAssignment).where(
            RescueAssignment.id == assignment_id,
            RescueAssignment.incident_id == incident_id,
        )
    )
    if assignment is None:
        raise CoordinationNotFound("Rescue assignment not found")
    if status not in RESCUE_PROGRESS_TRANSITIONS.get(assignment.status, set()):
        raise CoordinationConflict(
            f"Rescue status transition from {assignment.status} to {status} is not allowed"
        )
    assignment.status = status
    if status == "completed":
        incident.status = "completed"
        ambulance = db.get(Ambulance, assignment.ambulance_id)
        if ambulance is not None:
            ambulance.status = "available"
    elif status == "cancelled":
        incident.status = "cancelled"
        ambulance = db.get(Ambulance, assignment.ambulance_id)
        if ambulance is not None:
            ambulance.status = "available"
    else:
        incident.status = "rescue_in_progress"
    if status in {"completed", "cancelled"}:
        from app.services.hospital_requests import close_open_hospital_requests

        close_open_hospital_requests(
            db,
            incident_id,
            actor_user_id=approval.id,
            reason=f"incident_{status}",
        )
    _event(
        db,
        incident_id,
        "rescue_status_updated",
        status=status,
        actor_user_id=approval.id,
        details={"assignment_id": assignment.id, "notes": notes},
    )
    commit_session(db)
    db.refresh(assignment)
    return assignment


class MockTelephonyAdapter:
    """Controlled prototype adapter; it never places a real call."""

    def simulate(self, hospital: Hospital) -> tuple[str, datetime, str | None]:
        if not hospital.phone:
            return (
                "unavailable",
                datetime.now(UTC),
                "No verified hospital contact number is recorded.",
            )
        return (
            "initiated",
            datetime.now(UTC),
            "Mock telephony attempt only. No real call was placed.",
        )


def initiate_hospital_call(
    db: Session,
    incident_id: int,
    hospital_id: int,
    approved_by_user_id: int,
    notes: str | None,
) -> HospitalCall:
    incident = _incident(db, incident_id)
    approval = _approval_user(db, approved_by_user_id)
    hospital = db.scalar(select(Hospital).where(Hospital.id == hospital_id))
    if hospital is None:
        raise CoordinationNotFound("Hospital not found")

    now = datetime.now(UTC)
    mock_status, initiated_at, mock_response = MockTelephonyAdapter().simulate(hospital)
    call = HospitalCall(
        incident_id=incident_id,
        hospital_id=hospital_id,
        status=mock_status,
        notes=notes,
        response_notes=mock_response,
        approved_by_user_id=approval.id,
        approved_at=now,
        initiated_at=initiated_at if mock_status == "initiated" else None,
    )
    db.add(call)
    _event(
        db,
        incident_id,
        "mock_hospital_call",
        status=mock_status,
        actor_user_id=approval.id,
        details={
            "hospital_id": hospital.id,
            "hospital_name": hospital.name,
            "real_call_placed": False,
            "notes": notes,
        },
    )
    commit_session(db)
    db.refresh(call)
    return call


def update_hospital_call(
    db: Session,
    incident_id: int,
    call_id: int,
    status: str,
    response_notes: str | None,
    actor_user_id: int,
) -> HospitalCall:
    incident = _incident(db, incident_id)
    actor = _approval_user(db, actor_user_id)
    call = db.scalar(
        select(HospitalCall).where(
            HospitalCall.id == call_id,
            HospitalCall.incident_id == incident_id,
        )
    )
    if call is None:
        raise CoordinationNotFound("Hospital call record not found")
    if call.status not in {"pending", "initiated"}:
        raise CoordinationConflict(
            f"Hospital call in status {call.status} cannot be updated"
        )
    now = datetime.now(UTC)
    call.status = status
    call.response_notes = response_notes
    if status == "initiated":
        call.initiated_at = now
    if status == "answered":
        call.answered_at = now
    _event(
        db,
        incident_id,
        "hospital_call_status_updated",
        status=status,
        actor_user_id=actor.id,
        details={
            "call_id": call.id,
            "hospital_id": call.hospital_id,
            "response_notes": response_notes,
        },
    )
    commit_session(db)
    db.refresh(call)
    return call


def get_coordination(db: Session, incident_id: int):
    incident = db.scalar(select(Incident).where(Incident.id == incident_id))
    if incident is None:
        raise CoordinationNotFound("Incident not found")
    assignments = list(
        db.scalars(
            select(RescueAssignment)
            .where(RescueAssignment.incident_id == incident_id)
            .order_by(RescueAssignment.created_at.desc(), RescueAssignment.id.desc())
        )
    )
    calls = list(
        db.scalars(
            select(HospitalCall)
            .where(HospitalCall.incident_id == incident_id)
            .order_by(HospitalCall.created_at.desc(), HospitalCall.id.desc())
        )
    )
    timeline = list(
        db.scalars(
            select(CoordinationEvent)
            .where(CoordinationEvent.incident_id == incident_id)
            .order_by(CoordinationEvent.created_at.desc(), CoordinationEvent.id.desc())
        )
    )
    return incident, assignments, calls, timeline

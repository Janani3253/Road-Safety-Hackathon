from datetime import UTC, datetime, timedelta
import math

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.demo import (
    DEMO_AMBULANCE_PREFIX,
    DEMO_HOSPITAL_PREFIX,
    DEMO_INCIDENT_MARKER,
)
from app.core.config import get_settings
from app.models.coordination_event import CoordinationEvent
from app.models.ambulance import Ambulance
from app.models.hospital import Hospital
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.rescue_assignment import RescueAssignment
from app.models.user import User
from app.models.victim_assessment import VictimAssessment
from app.schemas.hospitals import (
    HospitalAssessmentSummary,
    DemoAmbulanceCreate,
    HospitalIncidentSummary,
    HospitalAmbulanceRead,
    HospitalMonitoringOverview,
    HospitalMonitoringSummary,
    HospitalOperationsOverview,
    HospitalRead,
    HospitalRequestRead,
    SharedHospitalIncidentRead,
)
from app.schemas.incidents import IncidentReporterInfo
from app.services.coordination import CoordinationConflict, CoordinationNotFound, _incident
from app.services.matching import _distance_km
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


def _has_fresh_ambulance_location(
    ambulance: Ambulance,
    *,
    now: datetime | None = None,
) -> bool:
    latitude = ambulance.latitude
    longitude = ambulance.longitude
    updated_at = ambulance.location_updated_at
    if (
        ambulance.status != "available"
        or latitude is None
        or longitude is None
        or updated_at is None
    ):
        return False
    latitude_value = float(latitude)
    longitude_value = float(longitude)
    if (
        not math.isfinite(latitude_value)
        or not math.isfinite(longitude_value)
        or not -90 <= latitude_value <= 90
        or not -180 <= longitude_value <= 180
    ):
        return False
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    age = (now or datetime.now(UTC)) - updated_at.astimezone(UTC)
    return timedelta(minutes=-2) <= age <= timedelta(
        minutes=get_settings().ambulance_max_location_age_minutes
    )


def _validate_ambulance_assignment(
    ambulance: Ambulance,
    incident: Incident,
) -> None:
    if not _has_fresh_ambulance_location(ambulance):
        raise CoordinationConflict(
            "Ambulance must have valid, sufficiently recent GPS data before assignment"
        )
    if ambulance.vehicle_number.startswith(DEMO_AMBULANCE_PREFIX) and not (
        get_settings().demo_mode_enabled
        and (incident.notes or "").startswith(DEMO_INCIDENT_MARKER)
    ):
        raise CoordinationConflict(
            "DEMO ambulances require demo mode and a DEMO ONLY incident"
        )
    if incident.latitude is None or incident.longitude is None:
        raise CoordinationConflict(
            "Incident GPS coordinates are required for ambulance assignment"
        )
    distance = _distance_km(
        float(incident.latitude),
        float(incident.longitude),
        float(ambulance.latitude),
        float(ambulance.longitude),
    )
    if distance > get_settings().ambulance_max_distance_km:
        raise CoordinationConflict(
            "Ambulance is outside the configured assignment distance"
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


_UNSET = object()


def _request_read(
    db: Session,
    request: HospitalRequest,
    hospital: Hospital,
    incident: Incident,
    *,
    assignment: tuple[RescueAssignment, Ambulance] | None | object = _UNSET,
    assessment: VictimAssessment | None | object = _UNSET,
    reporter_user: User | None | object = _UNSET,
) -> HospitalRequestRead:
    if assignment is _UNSET:
        assignment = db.execute(
            select(RescueAssignment, Ambulance)
            .join(Ambulance, Ambulance.id == RescueAssignment.ambulance_id)
            .where(
                RescueAssignment.incident_id == incident.id,
                RescueAssignment.hospital_id == hospital.id,
                RescueAssignment.status.in_(("assigned", "en_route", "arrived", "transporting")),
            )
            .order_by(RescueAssignment.created_at.desc(), RescueAssignment.id.desc())
            .limit(1)
        ).first()
    if assessment is _UNSET:
        assessment = _latest_assessment(db, incident.id)
    if reporter_user is _UNSET:
        reporter_user = (
            db.get(User, incident.reported_by_user_id)
            if incident.reported_by_user_id is not None
            else None
        )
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
    assigned_ambulance = assignment[1] if assignment else None
    demo_tracking = bool(
        assigned_ambulance
        and assigned_ambulance.vehicle_number.startswith(DEMO_AMBULANCE_PREFIX)
        and hospital.name.startswith(DEMO_HOSPITAL_PREFIX)
        and (incident.notes or "").startswith(DEMO_INCIDENT_MARKER)
    )
    ambulance_latitude = (
        float(assigned_ambulance.latitude)
        if demo_tracking and assigned_ambulance.latitude is not None
        else None
    )
    ambulance_longitude = (
        float(assigned_ambulance.longitude)
        if demo_tracking and assigned_ambulance.longitude is not None
        else None
    )
    distance_to_incident = (
        round(
            _distance_km(
                float(incident.latitude),
                float(incident.longitude),
                ambulance_latitude,
                ambulance_longitude,
            ),
            3,
        )
        if demo_tracking
        and incident.latitude is not None
        and incident.longitude is not None
        and ambulance_latitude is not None
        and ambulance_longitude is not None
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
        assigned_ambulance=assigned_ambulance.vehicle_number if assigned_ambulance else None,
        assignment_status=assignment[0].status if assignment else None,
        assignment_created_at=assignment[0].created_at if assignment else None,
        ambulance_location_updated_at=(
            assigned_ambulance.location_updated_at if assigned_ambulance else None
        ),
        assigned_ambulance_latitude=ambulance_latitude,
        assigned_ambulance_longitude=ambulance_longitude,
        demo_tracking=demo_tracking,
        distance_to_incident_km=distance_to_incident,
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
            reporter=(
                IncidentReporterInfo.model_validate(reporter_user)
                if reporter_user is not None
                else None
            ),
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
    if not rows:
        return []

    incident = rows[0][2]
    assessment = _latest_assessment(db, incident_id)
    reporter_user = (
        db.get(User, incident.reported_by_user_id)
        if incident.reported_by_user_id is not None
        else None
    )
    assignments_by_hospital: dict[int, tuple[RescueAssignment, Ambulance]] = {}
    for assignment, ambulance in db.execute(
        select(RescueAssignment, Ambulance)
        .join(Ambulance, Ambulance.id == RescueAssignment.ambulance_id)
        .where(
            RescueAssignment.incident_id == incident_id,
            RescueAssignment.hospital_id.is_not(None),
            RescueAssignment.status.in_(
                ("assigned", "en_route", "arrived", "transporting")
            ),
        )
        .order_by(RescueAssignment.created_at.desc(), RescueAssignment.id.desc())
    ):
        if assignment.hospital_id is not None and assignment.hospital_id not in assignments_by_hospital:
            assignments_by_hospital[assignment.hospital_id] = (assignment, ambulance)

    return [
        _request_read(
            db,
            request,
            hospital,
            row_incident,
            assignment=assignments_by_hospital.get(hospital.id),
            assessment=assessment,
            reporter_user=reporter_user,
        )
        for request, hospital, row_incident in rows
    ]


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
    is_demo_hospital = hospital.name.startswith(DEMO_HOSPITAL_PREFIX)
    is_demo_incident = (incident.notes or "").startswith(DEMO_INCIDENT_MARKER)
    if is_demo_hospital and not (
        get_settings().demo_mode_enabled and is_demo_incident
    ):
        raise CoordinationConflict(
            "DEMO hospitals can only receive requests for explicitly marked demo incidents"
        )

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
        request_notes=(
            f"{DEMO_INCIDENT_MARKER} {request_notes or 'Synthetic demo request'}"
            if is_demo_hospital
            else request_notes
        ),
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


def create_automatic_hospital_requests(db: Session, incident_id: int) -> list[int]:
    from app.services.matching import get_hospital_recommendations

    incident = db.scalar(
        select(Incident).where(Incident.id == incident_id).with_for_update()
    )
    if incident is None or incident.verification_status != "confirmed":
        return []
    matching = get_hospital_recommendations(
        db,
        incident_id,
        limit=3,
        use_route_estimates=False,
    )
    created_ids: list[int] = []
    for candidate in matching.recommendations:
        existing = db.scalar(
            select(HospitalRequest.id).where(
                HospitalRequest.incident_id == incident_id,
                HospitalRequest.hospital_id == candidate.id,
            )
        )
        if existing is not None:
            continue
        request = HospitalRequest(
            incident_id=incident_id,
            hospital_id=candidate.id,
            requested_by_user_id=None,
            status="pending",
            request_notes=(
                (
                    f"{DEMO_INCIDENT_MARKER} Automatically matched synthetic "
                    "demo hospital data; this request is only for a test incident."
                )
                if candidate.name.startswith(DEMO_HOSPITAL_PREFIX)
                else (
                    "Automatically matched from recently updated, administrator-verified "
                    "hospital data. The hospital must confirm current availability."
                )
            ),
        )
        db.add(request)
        db.flush()
        created_ids.append(request.id)
        _event(
            db,
            incident_id=incident_id,
            event_type="hospital_request_created",
            status="pending",
            actor_user_id=None,
            details={
                "hospital_id": candidate.id,
                "hospital_request_id": request.id,
                "automatic_matching": True,
            },
        )
    return created_ids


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
    incident_ids = {incident.id for _, incident in rows}
    reporter_ids = {
        incident.reported_by_user_id
        for _, incident in rows
        if incident.reported_by_user_id is not None
    }
    reporters_by_id: dict[int, User] = (
        {
            u.id: u
            for u in db.scalars(select(User).where(User.id.in_(reporter_ids)))
        }
        if reporter_ids
        else {}
    )
    assessments_by_incident: dict[int, VictimAssessment] = {}
    if incident_ids:
        for item in db.scalars(
            select(VictimAssessment)
            .where(VictimAssessment.incident_id.in_(incident_ids))
            .order_by(
                VictimAssessment.assessed_at.desc(),
                VictimAssessment.id.desc(),
            )
        ):
            if item.incident_id not in assessments_by_incident:
                assessments_by_incident[item.incident_id] = item
    assignments_by_incident: dict[int, tuple[RescueAssignment, Ambulance]] = {}
    if incident_ids:
        for assignment, ambulance in db.execute(
            select(RescueAssignment, Ambulance)
            .join(Ambulance, Ambulance.id == RescueAssignment.ambulance_id)
            .where(
                RescueAssignment.incident_id.in_(incident_ids),
                RescueAssignment.hospital_id == hospital.id,
                RescueAssignment.status.in_(
                    ("assigned", "en_route", "arrived", "transporting")
                ),
            )
            .order_by(
                RescueAssignment.created_at.desc(),
                RescueAssignment.id.desc(),
            )
        ):
            if assignment.incident_id not in assignments_by_incident:
                assignments_by_incident[assignment.incident_id] = (assignment, ambulance)

    requests = [
        _request_read(
            db,
            request,
            hospital,
            incident,
            assignment=assignments_by_incident.get(incident.id),
            assessment=assessments_by_incident.get(incident.id),
            reporter_user=(
                reporters_by_id.get(incident.reported_by_user_id)
                if incident.reported_by_user_id is not None
                else None
            ),
        )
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
        available_ambulances=[
            {
                "id": ambulance.id,
                "vehicle_number": ambulance.vehicle_number,
                "status": ambulance.status,
                "latitude": (
                    float(ambulance.latitude)
                    if ambulance.latitude is not None
                    else None
                ),
                "longitude": (
                    float(ambulance.longitude)
                    if ambulance.longitude is not None
                    else None
                ),
                "demo_tracking": ambulance.vehicle_number.startswith(
                    DEMO_AMBULANCE_PREFIX
                ),
                "location_updated_at": ambulance.location_updated_at,
            }
            for ambulance in db.scalars(
                select(Ambulance)
                .where(
                    Ambulance.hospital_id == hospital.id,
                    Ambulance.status == "available",
                )
                .order_by(Ambulance.vehicle_number, Ambulance.id)
            )
            if _has_fresh_ambulance_location(ambulance)
        ],
    )


def create_demo_ambulance(
    db: Session,
    hospital_user: User,
    payload: DemoAmbulanceCreate,
) -> HospitalAmbulanceRead:
    if not get_settings().demo_mode_enabled:
        raise CoordinationConflict("Demo mode is disabled")
    if hospital_user.hospital_id is None:
        raise CoordinationConflict("Hospital account is not linked to a hospital")
    hospital = db.scalar(
        select(Hospital)
        .where(Hospital.id == hospital_user.hospital_id)
        .with_for_update()
    )
    if hospital is None or hospital.status != "active":
        raise CoordinationNotFound("Hospital is unavailable")
    if not hospital.name.startswith(DEMO_HOSPITAL_PREFIX):
        raise CoordinationConflict(
            "Synthetic ambulances can only be created for a DEMO ONLY hospital"
        )
    if db.scalar(
        select(Ambulance.id).where(
            Ambulance.vehicle_number == payload.vehicle_number
        )
    ) is not None:
        raise CoordinationConflict("This demo vehicle number already exists")

    now = datetime.now(UTC)
    ambulance = Ambulance(
        vehicle_number=payload.vehicle_number,
        hospital_id=hospital.id,
        status="available",
        latitude=payload.latitude,
        longitude=payload.longitude,
        location_updated_at=now,
    )
    db.add(ambulance)
    commit_session(db)
    db.refresh(ambulance)
    return HospitalAmbulanceRead(
        id=ambulance.id,
        vehicle_number=ambulance.vehicle_number,
        status=ambulance.status,
        latitude=float(ambulance.latitude) if ambulance.latitude is not None else None,
        longitude=float(ambulance.longitude) if ambulance.longitude is not None else None,
        demo_tracking=True,
        location_updated_at=ambulance.location_updated_at,
    )


def advance_demo_tracking(
    db: Session,
    request_id: int,
    hospital_user: User,
) -> HospitalRequestRead:
    if not get_settings().demo_mode_enabled:
        raise CoordinationConflict("Demo mode is disabled")
    if hospital_user.hospital_id is None:
        raise CoordinationConflict("Hospital account is not linked to a hospital")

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
    if request.status != "accepted":
        raise CoordinationConflict("Accept the hospital request before demo tracking")
    hospital = db.get(Hospital, request.hospital_id)
    incident = db.get(Incident, request.incident_id)
    if hospital is None or incident is None:
        raise CoordinationNotFound("Hospital request references unavailable data")
    if (
        not hospital.name.startswith(DEMO_HOSPITAL_PREFIX)
        or not (incident.notes or "").startswith(DEMO_INCIDENT_MARKER)
        or not (request.request_notes or "").startswith(DEMO_INCIDENT_MARKER)
    ):
        raise CoordinationConflict(
            "Demo GPS simulation is restricted to DEMO ONLY hospital requests and incidents"
        )

    assignment_row = db.execute(
        select(RescueAssignment, Ambulance)
        .join(Ambulance, Ambulance.id == RescueAssignment.ambulance_id)
        .where(
            RescueAssignment.incident_id == incident.id,
            RescueAssignment.hospital_id == hospital.id,
            RescueAssignment.status.in_(("assigned", "en_route", "arrived")),
        )
        .order_by(RescueAssignment.created_at.desc(), RescueAssignment.id.desc())
        .with_for_update()
        .limit(1)
    ).first()
    if assignment_row is None:
        raise CoordinationConflict("Assign a hospital ambulance before demo tracking")
    assignment, ambulance = assignment_row
    if not ambulance.vehicle_number.startswith(DEMO_AMBULANCE_PREFIX):
        raise CoordinationConflict(
            "Demo GPS simulation cannot update a non-demo ambulance"
        )
    if (
        ambulance.latitude is None
        or ambulance.longitude is None
        or incident.latitude is None
        or incident.longitude is None
    ):
        raise CoordinationConflict(
            "Both demo ambulance and incident coordinates are required"
        )
    if assignment.status == "arrived":
        return _request_read(db, request, hospital, incident)

    start_latitude = float(ambulance.latitude)
    start_longitude = float(ambulance.longitude)
    target_latitude = float(incident.latitude)
    target_longitude = float(incident.longitude)
    distance_km = _distance_km(
        start_latitude,
        start_longitude,
        target_latitude,
        target_longitude,
    )
    now = datetime.now(UTC)
    if distance_km <= 1:
        ambulance.latitude = target_latitude
        ambulance.longitude = target_longitude
        assignment.status = "arrived"
    else:
        fraction = 1 / distance_km
        ambulance.latitude = start_latitude + (
            target_latitude - start_latitude
        ) * fraction
        ambulance.longitude = start_longitude + (
            target_longitude - start_longitude
        ) * fraction
        assignment.status = "en_route"
    ambulance.location_updated_at = now
    incident.status = "rescue_in_progress"
    _event(
        db,
        incident_id=incident.id,
        event_type="demo_ambulance_location_updated",
        status=assignment.status,
        actor_user_id=hospital_user.id,
        details={
            "hospital_request_id": request.id,
            "ambulance_id": ambulance.id,
            "demo_tracking": True,
        },
    )
    commit_session(db)
    db.refresh(request)
    db.refresh(ambulance)
    db.refresh(assignment)
    return _request_read(db, request, hospital, incident)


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


def assign_hospital_request_ambulance(
    db: Session,
    request_id: int,
    ambulance_id: int,
    hospital_user: User,
) -> HospitalRequestRead:
    if hospital_user.hospital_id is None:
        raise CoordinationConflict("Hospital account is not linked to a hospital")
    request = db.scalar(
        select(HospitalRequest)
        .where(
            HospitalRequest.id == request_id,
            HospitalRequest.hospital_id == hospital_user.hospital_id,
        )
    )
    if request is None:
        raise CoordinationNotFound("Hospital request not found")
    incident = _incident(db, request.incident_id)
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
    if request.status != "accepted":
        raise CoordinationConflict("Accept the hospital request before assigning an ambulance")
    active_assignment = db.execute(
        select(RescueAssignment, Ambulance)
        .join(Ambulance, Ambulance.id == RescueAssignment.ambulance_id)
        .where(
            RescueAssignment.incident_id == incident.id,
            RescueAssignment.status.in_(("assigned", "en_route", "arrived", "transporting")),
        )
        .with_for_update()
    ).first()
    if active_assignment is not None:
        if (
            active_assignment[0].hospital_id == hospital_user.hospital_id
            and active_assignment[1].id == ambulance_id
        ):
            hospital = db.get(Hospital, request.hospital_id)
            if hospital is None:
                raise CoordinationNotFound("Hospital not found")
            return _request_read(db, request, hospital, incident)
        raise CoordinationConflict("An active ambulance is already assigned to this incident")
    ambulance = db.scalar(
        select(Ambulance)
        .where(
            Ambulance.id == ambulance_id,
            Ambulance.hospital_id == hospital_user.hospital_id,
        )
        .with_for_update()
    )
    if ambulance is None:
        raise CoordinationNotFound("Ambulance not found at this hospital")
    if ambulance.status != "available":
        raise CoordinationConflict("Ambulance is not currently available")
    _validate_ambulance_assignment(ambulance, incident)

    now = datetime.now(UTC)
    ambulance.status = "assigned"
    incident.status = "hospital_assigned"
    assignment = RescueAssignment(
        incident_id=incident.id,
        ambulance_id=ambulance.id,
        hospital_id=hospital_user.hospital_id,
        assigned_by_user_id=hospital_user.id,
        status="assigned",
        approved_at=now,
    )
    db.add(assignment)
    _event(
        db,
        incident_id=incident.id,
        event_type="hospital_ambulance_assigned",
        status="assigned",
        actor_user_id=hospital_user.id,
        details={
            "hospital_request_id": request.id,
            "ambulance_id": ambulance.id,
            "hospital_id": hospital_user.hospital_id,
        },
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


_DISPATCHED_STAGES = {
    "ambulance_dispatched",
    "reached_scene",
    "patient_picked_up",
    "reached_hospital",
    "treatment_in_progress",
}

_STAGE_TO_INCIDENT_STATUS: dict[str, str] = {
    "accepted": "hospital_assigned",
    "ambulance_dispatched": "ambulance_assigned",
    "reached_scene": "rescue_in_progress",
    "patient_picked_up": "rescue_in_progress",
    "reached_hospital": "rescue_in_progress",
    "treatment_in_progress": "rescue_in_progress",
    "resolved": "completed",
}


def _require_active_hospital(db: Session, user: User) -> Hospital:
    if user.hospital_id is None:
        raise CoordinationConflict("Hospital account is not linked to a hospital")
    hospital = db.scalar(select(Hospital).where(Hospital.id == user.hospital_id))
    if hospital is None or hospital.status != "active":
        raise CoordinationNotFound("Hospital is unavailable")
    return hospital


def _shared_incident_read(
    incident: Incident,
    hospital: Hospital,
    hospitals_by_id: dict[int, str],
    reporters_by_id: dict[int, User],
) -> SharedHospitalIncidentRead:
    if incident.assigned_hospital_id is None:
        assignment_status = "unassigned"
    elif incident.assigned_hospital_id == hospital.id:
        assignment_status = "assigned_to_me"
    else:
        assignment_status = "assigned_to_other"

    distance_km: float | None = None
    if (
        hospital.latitude is not None
        and hospital.longitude is not None
        and incident.latitude is not None
        and incident.longitude is not None
    ):
        distance_km = round(
            _distance_km(
                float(hospital.latitude),
                float(hospital.longitude),
                float(incident.latitude),
                float(incident.longitude),
            ),
            2,
        )

    reporter_info = None
    if (
        assignment_status == "assigned_to_me"
        and incident.reported_by_user_id is not None
        and incident.reported_by_user_id in reporters_by_id
    ):
        reporter_info = IncidentReporterInfo.model_validate(
            reporters_by_id[incident.reported_by_user_id]
        )

    return SharedHospitalIncidentRead(
        id=incident.id,
        status=incident.status,
        verification_status=incident.verification_status,
        severity=incident.severity,
        location_description=incident.location_description,
        latitude=float(incident.latitude) if incident.latitude is not None else None,
        longitude=float(incident.longitude) if incident.longitude is not None else None,
        accident_type=incident.accident_type,
        victim_count=incident.victim_count,
        detection_source=incident.detection_source,
        reported_at=incident.reported_at,
        distance_km=distance_km,
        assignment_status=assignment_status,
        assigned_hospital_id=incident.assigned_hospital_id,
        assigned_hospital_name=(
            hospitals_by_id.get(incident.assigned_hospital_id)
            if incident.assigned_hospital_id is not None
            else None
        ),
        assigned_at=incident.assigned_at,
        response_stage=incident.response_stage,
        response_stage_updated_at=incident.response_stage_updated_at,
        reporter=reporter_info,
    )


def get_hospital_monitoring_overview(
    db: Session,
    user: User,
    limit: int = 100,
) -> HospitalMonitoringOverview:
    hospital = _require_active_hospital(db, user)
    incidents = list(
        db.scalars(
            select(Incident)
            .where(Incident.verification_status != "cancelled")
            .order_by(Incident.reported_at.desc(), Incident.id.desc())
            .limit(limit)
        )
    )
    hospital_ids = {
        inc.assigned_hospital_id for inc in incidents if inc.assigned_hospital_id is not None
    }
    hospitals_by_id: dict[int, str] = (
        dict(
            db.execute(
                select(Hospital.id, Hospital.name).where(Hospital.id.in_(hospital_ids))
            ).all()
        )
        if hospital_ids
        else {}
    )
    assigned_reporter_ids = {
        inc.reported_by_user_id
        for inc in incidents
        if inc.assigned_hospital_id == hospital.id and inc.reported_by_user_id is not None
    }
    reporters_by_id: dict[int, User] = (
        {
            u.id: u
            for u in db.scalars(select(User).where(User.id.in_(assigned_reporter_ids)))
        }
        if assigned_reporter_ids
        else {}
    )

    items = [
        _shared_incident_read(inc, hospital, hospitals_by_id, reporters_by_id)
        for inc in incidents
    ]
    summary = HospitalMonitoringSummary(
        total_incidents=len(items),
        unassigned_incidents=sum(1 for i in items if i.assignment_status == "unassigned"),
        assigned_to_me=sum(1 for i in items if i.assignment_status == "assigned_to_me"),
        assigned_to_others=sum(
            1 for i in items if i.assignment_status == "assigned_to_other"
        ),
        ambulances_dispatched=sum(
            1 for i in items if i.response_stage in _DISPATCHED_STAGES
        ),
        resolved_incidents=sum(
            1 for i in items if i.response_stage == "resolved" or i.status == "completed"
        ),
    )
    return HospitalMonitoringOverview(
        hospital_id=hospital.id,
        hospital_name=hospital.name,
        summary=summary,
        incidents=items,
    )


def claim_shared_incident(
    db: Session,
    incident_id: int,
    user: User,
) -> SharedHospitalIncidentRead:
    hospital = _require_active_hospital(db, user)
    now = datetime.now(UTC)

    result = db.execute(
        update(Incident)
        .where(
            Incident.id == incident_id,
            Incident.assigned_hospital_id.is_(None),
            Incident.verification_status != "cancelled",
        )
        .values(
            assigned_hospital_id=hospital.id,
            assigned_at=now,
            response_stage="accepted",
            response_stage_updated_at=now,
            status="hospital_assigned",
            updated_at=now,
        )
    )
    if result.rowcount == 0:
        existing = db.scalar(select(Incident).where(Incident.id == incident_id))
        if existing is None:
            raise CoordinationNotFound("Incident not found")
        if existing.verification_status == "cancelled" or existing.status == "cancelled":
            raise CoordinationConflict("This incident has been cancelled.")
        if existing.assigned_hospital_id is not None:
            assigned_hospital = db.get(Hospital, existing.assigned_hospital_id)
            assigned_name = assigned_hospital.name if assigned_hospital else "another hospital"
            raise CoordinationConflict(
                f"This incident has already been assigned to {assigned_name}."
            )
        raise CoordinationConflict("Incident cannot be accepted at this time.")

    # Sync existing HospitalRequest record for backward compatibility
    existing_req = db.scalar(
        select(HospitalRequest).where(
            HospitalRequest.incident_id == incident_id,
            HospitalRequest.hospital_id == hospital.id,
        )
    )
    if existing_req is None:
        db.add(
            HospitalRequest(
                incident_id=incident_id,
                hospital_id=hospital.id,
                requested_by_user_id=user.id,
                responded_by_user_id=user.id,
                delivered_by_user_id=user.id,
                status="accepted",
                delivered_at=now,
                responded_at=now,
                request_notes="Accepted via shared emergency monitoring dashboard.",
            )
        )
    else:
        existing_req.status = "accepted"
        existing_req.delivered_at = existing_req.delivered_at or now
        existing_req.delivered_by_user_id = existing_req.delivered_by_user_id or user.id
        existing_req.responded_at = now
        existing_req.responded_by_user_id = user.id

    _event(
        db,
        incident_id=incident_id,
        event_type="hospital_accepted_incident",
        status="accepted",
        actor_user_id=user.id,
        details={"hospital_id": hospital.id, "hospital_name": hospital.name},
    )
    commit_session(db)

    incident = db.scalar(select(Incident).where(Incident.id == incident_id))
    assert incident is not None
    reporters_by_id: dict[int, User] = {}
    if incident.reported_by_user_id is not None:
        reporter = db.get(User, incident.reported_by_user_id)
        if reporter is not None:
            reporters_by_id[reporter.id] = reporter
    return _shared_incident_read(
        incident,
        hospital,
        {hospital.id: hospital.name},
        reporters_by_id,
    )


def update_shared_incident_stage(
    db: Session,
    incident_id: int,
    user: User,
    stage: str,
    notes: str | None = None,
) -> SharedHospitalIncidentRead:
    hospital = _require_active_hospital(db, user)
    incident = db.scalar(
        select(Incident).where(Incident.id == incident_id).with_for_update()
    )
    if incident is None:
        raise CoordinationNotFound("Incident not found")
    if incident.assigned_hospital_id is None:
        raise CoordinationConflict("Accept this incident before updating its status.")
    if incident.assigned_hospital_id != hospital.id:
        assigned_hospital = db.get(Hospital, incident.assigned_hospital_id)
        assigned_name = assigned_hospital.name if assigned_hospital else "another hospital"
        raise CoordinationConflict(
            f"This incident is assigned to {assigned_name} and cannot be modified."
        )

    now = datetime.now(UTC)
    incident.response_stage = stage
    incident.response_stage_updated_at = now
    incident.status = _STAGE_TO_INCIDENT_STATUS.get(stage, incident.status)
    incident.updated_at = now

    _event(
        db,
        incident_id=incident_id,
        event_type="hospital_response_stage_updated",
        status=stage,
        actor_user_id=user.id,
        details={
            "hospital_id": hospital.id,
            "hospital_name": hospital.name,
            "stage": stage,
            **({"notes": notes.strip()} if notes and notes.strip() else {}),
        },
    )
    commit_session(db)
    db.refresh(incident)

    reporters_by_id: dict[int, User] = {}
    if incident.reported_by_user_id is not None:
        reporter = db.get(User, incident.reported_by_user_id)
        if reporter is not None:
            reporters_by_id[reporter.id] = reporter
    return _shared_incident_read(
        incident,
        hospital,
        {hospital.id: hospital.name},
        reporters_by_id,
    )


def release_shared_incident(
    db: Session,
    incident_id: int,
    user: User,
    reason: str,
) -> SharedHospitalIncidentRead:
    hospital = _require_active_hospital(db, user)
    incident = db.scalar(
        select(Incident).where(Incident.id == incident_id).with_for_update()
    )
    if incident is None:
        raise CoordinationNotFound("Incident not found")
    if incident.assigned_hospital_id != hospital.id:
        raise CoordinationConflict(
            "You can only release an incident currently assigned to your hospital."
        )
    if incident.response_stage == "resolved" or incident.status == "completed":
        raise CoordinationConflict("Resolved incidents cannot be released.")

    now = datetime.now(UTC)
    incident.assigned_hospital_id = None
    incident.assigned_at = None
    incident.response_stage = None
    incident.response_stage_updated_at = now
    incident.status = "verified" if incident.verification_status == "confirmed" else "verification_pending"
    incident.updated_at = now

    existing_req = db.scalar(
        select(HospitalRequest).where(
            HospitalRequest.incident_id == incident_id,
            HospitalRequest.hospital_id == hospital.id,
        )
    )
    if existing_req is not None:
        existing_req.status = "rejected"
        existing_req.response_reason = reason
        existing_req.responded_at = now
        existing_req.responded_by_user_id = user.id

    _event(
        db,
        incident_id=incident_id,
        event_type="hospital_released_incident",
        status="unassigned",
        actor_user_id=user.id,
        details={
            "hospital_id": hospital.id,
            "hospital_name": hospital.name,
            "reason": reason,
        },
    )
    commit_session(db)
    db.refresh(incident)
    return _shared_incident_read(incident, hospital, {}, {})

import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import hash_password, require_roles
from app.database.session import get_db
from app.models.hospital import Hospital
from app.models.hospital_application import HospitalApplication
from app.models.user import User
from app.schemas.auth import UserRead
from app.schemas.hospitals import (
    HospitalAccountCreate,
    HospitalApplicationCreate,
    HospitalApplicationRead,
    HospitalApplicationReceipt,
    HospitalApplicationRejection,
    DemoAmbulanceCreate,
    HospitalAmbulanceAssignmentCreate,
    HospitalAmbulanceRead,
    HospitalMonitoringOverview,
    HospitalOperationsOverview,
    HospitalOperationalUpdate,
    HospitalReleaseIncidentRequest,
    HospitalResponseStageUpdate,
    HospitalVerificationUpdate,
    HospitalRead,
    HospitalRequestRead,
    HospitalRequestResponse,
    SharedHospitalIncidentRead,
)
from app.services.hospital_requests import (
    advance_demo_tracking,
    acknowledge_hospital_request,
    assign_hospital_request_ambulance,
    claim_shared_incident,
    create_demo_ambulance,
    get_hospital_monitoring_overview,
    get_hospital_operations,
    release_shared_incident,
    respond_to_hospital_request,
    update_hospital_operations,
    update_shared_incident_stage,
)
from app.services.coordination import CoordinationConflict, CoordinationNotFound
from app.services.persistence import PersistenceConflict, commit_session
from app.routers.realtime import manager


router = APIRouter(prefix="/hospitals", tags=["hospitals"])
logger = logging.getLogger(__name__)


def _hospital_error(exc: Exception) -> HTTPException:
    if isinstance(exc, CoordinationNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.post(
    "/applications",
    response_model=HospitalApplicationReceipt,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_hospital_application_endpoint(
    payload: HospitalApplicationCreate,
    db: Session = Depends(get_db),
) -> HospitalApplicationReceipt:
    email = str(payload.email).lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None or db.scalar(
        select(HospitalApplication.id).where(HospitalApplication.email == email)
    ) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account or application already exists for this email",
        )
    application = HospitalApplication(
        hospital_name=payload.hospital_name,
        registration_license_id=payload.registration_license_id,
        address=payload.address,
        city=payload.city,
        state=payload.state,
        postal_code=payload.postal_code,
        phone=payload.phone,
        emergency_department_phone=payload.emergency_department_phone,
        administrator_name=payload.administrator_name,
        email=email,
        password_hash=hash_password(payload.password),
        latitude=payload.latitude,
        longitude=payload.longitude,
        facilities=payload.facilities,
        reported_ambulance_count=payload.reported_ambulance_count,
        emergency_department_status=payload.emergency_department_status,
    )
    db.add(application)
    try:
        commit_session(db)
    except PersistenceConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account or application already exists for this email",
        ) from None
    db.refresh(application)
    return HospitalApplicationReceipt(
        application_id=application.id,
        status="pending_verification",
    )


@router.get(
    "/applications",
    response_model=list[HospitalApplicationRead],
)
def list_hospital_applications_endpoint(
    status_filter: Literal["pending_verification", "approved", "rejected"] | None = Query(
        default=None, alias="status"
    ),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> list[HospitalApplicationRead]:
    query = select(HospitalApplication)
    if status_filter is not None:
        query = query.where(HospitalApplication.status == status_filter)
    applications = db.scalars(
        query.order_by(HospitalApplication.created_at, HospitalApplication.id)
        .limit(limit)
    )
    return [
        HospitalApplicationRead.model_validate(application)
        for application in applications
    ]


@router.post(
    "/applications/{application_id}/approve",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def approve_hospital_application_endpoint(
    application_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    reviewer: User = Depends(require_roles("admin")),
) -> UserRead:
    application = db.scalar(
        select(HospitalApplication)
        .where(HospitalApplication.id == application_id)
        .with_for_update()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital application not found",
        )
    if application.status != "pending_verification":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending hospital applications can be approved",
        )
    if application.password_hash is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Application credentials are unavailable",
        )
    if db.scalar(select(User.id).where(User.email == application.email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this email",
        )

    password_hash = application.password_hash
    hospital = Hospital(
        name=application.hospital_name,
        registration_license_id=application.registration_license_id,
        address=application.address,
        city=application.city,
        state=application.state,
        postal_code=application.postal_code,
        phone=application.phone,
        emergency_department_phone=application.emergency_department_phone,
        reported_ambulance_count=application.reported_ambulance_count,
        latitude=application.latitude,
        longitude=application.longitude,
        facilities=application.facilities or None,
        emergency_department_status=application.emergency_department_status,
        operational_data_updated_at=(
            datetime.now(UTC)
            if application.emergency_department_status in {"ready", "limited"}
            else None
        ),
        is_verified=False,
        status="active",
    )
    try:
        db.add(hospital)
        db.flush()
        user = User(
            full_name=application.administrator_name,
            email=application.email,
            phone_number=application.phone,
            password_hash=password_hash,
            role="hospital",
            hospital_id=hospital.id,
            is_active=True,
        )
        db.add(user)
        application.status = "approved"
        application.password_hash = None
        application.reviewed_by_user_id = reviewer.id
        application.reviewed_at = datetime.now(UTC)
        commit_session(db)
    except PersistenceConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not approve this hospital application",
        ) from None
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not approve this hospital application",
        ) from None
    db.refresh(user)
    logger.info(
        "AUDIT hospital_application_approved application_id=%s hospital_id=%s user_id=%s reviewer_user_id=%s",
        application.id,
        hospital.id,
        user.id,
        reviewer.id,
    )
    return UserRead.model_validate(user)


@router.post(
    "/applications/{application_id}/reject",
    response_model=HospitalApplicationRead,
)
def reject_hospital_application_endpoint(
    payload: HospitalApplicationRejection,
    application_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    reviewer: User = Depends(require_roles("admin")),
) -> HospitalApplicationRead:
    application = db.scalar(
        select(HospitalApplication)
        .where(HospitalApplication.id == application_id)
        .with_for_update()
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital application not found",
        )
    if application.status != "pending_verification":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending hospital applications can be rejected",
        )
    application.status = "rejected"
    application.password_hash = None
    application.reviewed_by_user_id = reviewer.id
    application.reviewed_at = datetime.now(UTC)
    application.review_note = payload.review_note
    try:
        commit_session(db)
    except PersistenceConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not reject this hospital application",
        ) from None
    db.refresh(application)
    logger.info(
        "AUDIT hospital_application_rejected application_id=%s reviewer_user_id=%s",
        application.id,
        reviewer.id,
    )
    return HospitalApplicationRead.model_validate(application)


@router.get("", response_model=list[HospitalRead])
def hospital_directory_endpoint(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("dispatcher", "admin")),
) -> list[HospitalRead]:
    hospitals = db.scalars(select(Hospital).order_by(Hospital.name, Hospital.id))
    return [HospitalRead.model_validate(hospital) for hospital in hospitals]


@router.patch("/{hospital_id}/verification", response_model=HospitalRead)
def set_hospital_verification_endpoint(
    payload: HospitalVerificationUpdate,
    hospital_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> HospitalRead:
    hospital = db.scalar(
        select(Hospital).where(Hospital.id == hospital_id).with_for_update()
    )
    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital not found",
        )
    hospital.is_verified = payload.is_verified
    hospital.updated_at = datetime.now(UTC)
    commit_session(db)
    db.refresh(hospital)
    return HospitalRead.model_validate(hospital)


@router.post(
    "/{hospital_id}/users",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_user_endpoint(
    payload: HospitalAccountCreate,
    hospital_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> UserRead:
    hospital = db.scalar(select(Hospital).where(Hospital.id == hospital_id))
    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital not found",
        )
    if hospital.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hospital must be active before an account can be provisioned",
        )
    email = str(payload.email)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this email",
        )
    user = User(
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(payload.password),
        role="hospital",
        hospital_id=hospital.id,
        is_active=True,
    )
    db.add(user)
    try:
        commit_session(db)
    except PersistenceConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create the hospital account",
        ) from None
    db.refresh(user)
    logger.info(
        "AUDIT hospital_user_provisioned hospital_id=%s user_id=%s",
        hospital.id,
        user.id,
    )
    return UserRead.model_validate(user)


@router.get("/me", response_model=HospitalRead)
def hospital_profile_endpoint(
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalRead:
    hospital = db.scalar(select(Hospital).where(Hospital.id == actor.hospital_id))
    if hospital is None or hospital.status != "active":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hospital is unavailable",
        )
    return HospitalRead.model_validate(hospital)


@router.patch("/me/operations", response_model=HospitalRead)
async def update_hospital_operations_endpoint(
    payload: HospitalOperationalUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalRead:
    try:
        hospital = update_hospital_operations(
            db,
            actor,
            payload.emergency_department_status,
            payload.facilities,
        )
        await manager.broadcast(
            {
                "type": "hospital.operations.updated",
                "hospital_id": actor.hospital_id,
                "updated_at": hospital.operational_data_updated_at.isoformat()
                if hospital.operational_data_updated_at
                else None,
            }
        )
        return hospital
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/demo-ambulances",
    response_model=HospitalAmbulanceRead,
    status_code=status.HTTP_201_CREATED,
)
def create_demo_ambulance_endpoint(
    payload: DemoAmbulanceCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalAmbulanceRead:
    try:
        return create_demo_ambulance(db, actor, payload)
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.get("/me/requests", response_model=HospitalOperationsOverview)
def hospital_requests_endpoint(
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalOperationsOverview:
    try:
        return get_hospital_operations(db, actor, limit)
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.get("/me/monitoring", response_model=HospitalMonitoringOverview)
def hospital_monitoring_endpoint(
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalMonitoringOverview:
    try:
        return get_hospital_monitoring_overview(db, actor, limit)
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/monitoring/{incident_id}/accept",
    response_model=SharedHospitalIncidentRead,
)
async def accept_shared_incident_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> SharedHospitalIncidentRead:
    try:
        result = claim_shared_incident(db, incident_id, actor)
        await manager.broadcast(
            {
                "type": "incident.assigned",
                "incident_id": incident_id,
                "assigned_hospital_id": result.assigned_hospital_id,
                "assigned_hospital_name": result.assigned_hospital_name,
                "response_stage": result.response_stage,
                "status": result.status,
            },
            broadcast_hospitals=True,
        )
        return result
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.patch(
    "/me/monitoring/{incident_id}/stage",
    response_model=SharedHospitalIncidentRead,
)
async def update_shared_incident_stage_endpoint(
    payload: HospitalResponseStageUpdate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> SharedHospitalIncidentRead:
    try:
        result = update_shared_incident_stage(
            db, incident_id, actor, payload.stage, payload.notes
        )
        await manager.broadcast(
            {
                "type": "incident.response_stage_updated",
                "incident_id": incident_id,
                "assigned_hospital_id": result.assigned_hospital_id,
                "assigned_hospital_name": result.assigned_hospital_name,
                "response_stage": result.response_stage,
                "status": result.status,
            },
            broadcast_hospitals=True,
        )
        return result
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/monitoring/{incident_id}/release",
    response_model=SharedHospitalIncidentRead,
)
async def release_shared_incident_endpoint(
    payload: HospitalReleaseIncidentRequest,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> SharedHospitalIncidentRead:
    try:
        result = release_shared_incident(db, incident_id, actor, payload.reason)
        await manager.broadcast(
            {
                "type": "incident.unassigned",
                "incident_id": incident_id,
                "status": result.status,
            },
            broadcast_hospitals=True,
        )
        return result
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/requests/{request_id}/demo-tracking/step",
    response_model=HospitalRequestRead,
)
async def advance_demo_tracking_endpoint(
    request_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalRequestRead:
    try:
        request = advance_demo_tracking(db, request_id, actor)
        await manager.broadcast(
            {
                "type": "demo.tracking.updated",
                "incident_id": request.incident_id,
                "hospital_request_id": request.id,
                "hospital_id": actor.hospital_id,
                "status": request.assignment_status,
            },
            hospital_id=actor.hospital_id,
        )
        return request
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/requests/{request_id}/acknowledge",
    response_model=HospitalRequestRead,
)
async def acknowledge_hospital_request_endpoint(
    request_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalRequestRead:
    try:
        request = acknowledge_hospital_request(db, request_id, actor)
        await manager.broadcast(
            {
                "type": "hospital.request.delivered",
                "incident_id": request.incident_id,
                "hospital_request_id": request.id,
                "status": request.status,
            },
            hospital_id=actor.hospital_id,
        )
        return request
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/requests/{request_id}/response",
    response_model=HospitalRequestRead,
)
async def respond_to_hospital_request_endpoint(
    payload: HospitalRequestResponse,
    request_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalRequestRead:
    try:
        request = respond_to_hospital_request(
            db,
            request_id,
            actor,
            payload.decision,
            payload.response_reason,
            payload.information_request,
        )
        await manager.broadcast(
            {
                "type": "hospital.request.responded",
                "incident_id": request.incident_id,
                "hospital_request_id": request.id,
                "hospital_id": actor.hospital_id,
                "status": request.status,
            },
            hospital_id=actor.hospital_id,
        )
        return request
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc


@router.post(
    "/me/requests/{request_id}/ambulance",
    response_model=HospitalRequestRead,
)
async def assign_hospital_ambulance_endpoint(
    payload: HospitalAmbulanceAssignmentCreate,
    request_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("hospital")),
) -> HospitalRequestRead:
    try:
        request = assign_hospital_request_ambulance(
            db, request_id, payload.ambulance_id, actor
        )
        await manager.broadcast(
            {
                "type": "coordination.updated",
                "incident_id": request.incident_id,
                "resource": "hospital_ambulance_assignment",
                "hospital_id": actor.hospital_id,
            },
            hospital_id=actor.hospital_id,
        )
        return request
    except (CoordinationConflict, CoordinationNotFound) as exc:
        raise _hospital_error(exc) from exc

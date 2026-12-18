from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import hash_password, require_roles
from app.database.session import get_db
from app.models.hospital import Hospital
from app.models.user import User
from app.schemas.auth import UserRead
from app.schemas.hospitals import (
    HospitalAccountCreate,
    HospitalOperationsOverview,
    HospitalOperationalUpdate,
    HospitalRead,
    HospitalRequestRead,
    HospitalRequestResponse,
)
from app.services.hospital_requests import (
    acknowledge_hospital_request,
    get_hospital_operations,
    respond_to_hospital_request,
    update_hospital_operations,
)
from app.services.coordination import CoordinationConflict, CoordinationNotFound
from app.services.persistence import PersistenceConflict, commit_session
from app.routers.realtime import manager


router = APIRouter(prefix="/hospitals", tags=["hospitals"])


def _hospital_error(exc: Exception) -> HTTPException:
    if isinstance(exc, CoordinationNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("", response_model=list[HospitalRead])
def hospital_directory_endpoint(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("dispatcher", "admin")),
) -> list[HospitalRead]:
    hospitals = db.scalars(select(Hospital).order_by(Hospital.name, Hospital.id))
    return [HospitalRead.model_validate(hospital) for hospital in hospitals]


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

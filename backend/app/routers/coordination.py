from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.coordination import (
    AmbulanceAssignmentCreate,
    CoordinationEventRead,
    CoordinationOverview,
    HospitalCallCreate,
    HospitalCallRead,
    HospitalCallStatusUpdate,
    HospitalSelectionCreate,
    RescueAssignmentRead,
    RescueProgressUpdate,
)
from app.schemas.hospitals import (
    HospitalRequestCreate,
    HospitalRequestOverview,
    HospitalRequestRead,
)
from app.services.coordination import (
    CoordinationConflict,
    CoordinationNotFound,
    assign_ambulance,
    get_coordination,
    initiate_hospital_call,
    select_hospital,
    update_hospital_call,
    update_rescue_progress,
)
from app.services.hospital_requests import (
    cancel_hospital_request,
    create_hospital_request,
    list_requests_for_incident,
)
from app.core.auth import require_roles
from app.models.user import User
from app.routers.realtime import manager
from app.services.incident_access import ensure_incident_access


router = APIRouter(prefix="/incidents", tags=["rescue coordination"])


def _raise_coordination_error(exc: Exception) -> HTTPException:
    if isinstance(exc, CoordinationNotFound):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    )


def _require_approver_identity(approved_by_user_id: int, actor: User) -> None:
    if approved_by_user_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Approval identity must match the authenticated user",
        )


@router.get(
    "/{incident_id}/coordination",
    response_model=CoordinationOverview,
    summary="Get live rescue coordination history",
)
def coordination_overview_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> CoordinationOverview:
    try:
        ensure_incident_access(db, incident_id, actor)
        _, assignments, calls, timeline = get_coordination(db, incident_id)
        return CoordinationOverview(
            incident_id=incident_id,
            assignments=[
                RescueAssignmentRead.model_validate(item) for item in assignments
            ],
            hospital_calls=[
                HospitalCallRead.model_validate(item) for item in calls
            ],
            timeline=[
                CoordinationEventRead.model_validate(item) for item in timeline
            ],
            hospital_requests=list_requests_for_incident(db, incident_id),
        )
    except CoordinationNotFound as exc:
        raise _raise_coordination_error(exc) from exc


@router.post(
    "/{incident_id}/hospital-requests",
    response_model=HospitalRequestRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_hospital_request_endpoint(
    payload: HospitalRequestCreate,
    response: Response,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> HospitalRequestRead:
    try:
        request, created = create_hospital_request(
            db,
            incident_id,
            payload.hospital_id,
            actor,
            payload.request_notes,
            payload.expires_at,
        )
        response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        if created:
            await manager.broadcast(
                {
                    "type": "hospital.request.created",
                    "incident_id": incident_id,
                    "hospital_request_id": request.id,
                    "hospital_id": request.hospital_id,
                    "status": request.status,
                },
                hospital_id=request.hospital_id,
            )
        return request
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc


@router.post(
    "/{incident_id}/hospital-requests/{request_id}/cancel",
    response_model=HospitalRequestRead,
)
async def cancel_hospital_request_endpoint(
    incident_id: int = Path(gt=0),
    request_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> HospitalRequestRead:
    try:
        request = cancel_hospital_request(db, incident_id, request_id, actor)
        await manager.broadcast(
            {
                "type": "hospital.request.cancelled",
                "incident_id": incident_id,
                "hospital_request_id": request.id,
                "hospital_id": request.hospital_id,
                "status": request.status,
            },
            hospital_id=request.hospital_id,
        )
        return request
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc


@router.post(
    "/{incident_id}/ambulance-assignments",
    response_model=RescueAssignmentRead,
    status_code=status.HTTP_201_CREATED,
)
async def ambulance_assignment_endpoint(
    payload: AmbulanceAssignmentCreate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> RescueAssignmentRead:
    try:
        _require_approver_identity(payload.approved_by_user_id, actor)
        assignment = assign_ambulance(
            db,
            incident_id,
            payload.ambulance_id,
            actor.id,
            payload.notes,
        )
        response = RescueAssignmentRead.model_validate(assignment)
        await manager.broadcast({
            "type": "coordination.updated",
            "incident_id": incident_id,
            "resource": "ambulance_assignment",
        })
        return response
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc


@router.post(
    "/{incident_id}/hospital-selection",
    response_model=RescueAssignmentRead,
)
async def hospital_selection_endpoint(
    payload: HospitalSelectionCreate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> RescueAssignmentRead:
    try:
        _require_approver_identity(payload.approved_by_user_id, actor)
        assignment = select_hospital(
            db,
            incident_id,
            payload.hospital_id,
            actor.id,
            payload.notes,
        )
        response = RescueAssignmentRead.model_validate(assignment)
        await manager.broadcast({
            "type": "coordination.updated",
            "incident_id": incident_id,
            "resource": "hospital_selection",
        })
        return response
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc


@router.post(
    "/{incident_id}/hospital-calls",
    response_model=HospitalCallRead,
    status_code=status.HTTP_201_CREATED,
)
async def hospital_call_endpoint(
    payload: HospitalCallCreate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> HospitalCallRead:
    try:
        _require_approver_identity(payload.approved_by_user_id, actor)
        call = initiate_hospital_call(
            db,
            incident_id,
            payload.hospital_id,
            actor.id,
            payload.notes,
        )
        response = HospitalCallRead.model_validate(call)
        await manager.broadcast({
            "type": "coordination.updated",
            "incident_id": incident_id,
            "resource": "hospital_call",
        })
        return response
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc


@router.patch(
    "/{incident_id}/hospital-calls/{call_id}",
    response_model=HospitalCallRead,
)
async def hospital_call_status_endpoint(
    payload: HospitalCallStatusUpdate,
    incident_id: int = Path(gt=0),
    call_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> HospitalCallRead:
    try:
        call = update_hospital_call(
            db,
            incident_id,
            call_id,
            payload.status,
            payload.response_notes,
            actor.id,
        )
        response = HospitalCallRead.model_validate(call)
        await manager.broadcast({
            "type": "coordination.updated",
            "incident_id": incident_id,
            "resource": "hospital_call_status",
        })
        return response
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc


@router.patch(
    "/{incident_id}/rescue-progress/{assignment_id}",
    response_model=RescueAssignmentRead,
)
async def rescue_progress_endpoint(
    payload: RescueProgressUpdate,
    incident_id: int = Path(gt=0),
    assignment_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("dispatcher", "admin")),
) -> RescueAssignmentRead:
    try:
        _require_approver_identity(payload.approved_by_user_id, actor)
        assignment = update_rescue_progress(
            db,
            incident_id,
            assignment_id,
            payload.status,
            actor.id,
            payload.notes,
        )
        response = RescueAssignmentRead.model_validate(assignment)
        await manager.broadcast({
            "type": "coordination.updated",
            "incident_id": incident_id,
            "resource": "rescue_progress",
        })
        return response
    except (CoordinationNotFound, CoordinationConflict) as exc:
        raise _raise_coordination_error(exc) from exc

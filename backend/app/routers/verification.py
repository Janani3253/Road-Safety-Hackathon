from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.hospital_request import HospitalRequest
from app.routers.realtime import manager
from app.schemas.incidents import IncidentRead
from app.services.incidents import (
    IncidentConflict,
    IncidentNotFound,
    cancel_incident,
    confirm_incident,
    expire_incident_verification,
)
from app.services.persistence import PersistenceConflict
from app.core.auth import require_roles
from app.models.user import User
from app.services.incident_access import ensure_incident_access

router = APIRouter(prefix="/incidents", tags=["verification"])


def _handle_error(exc: Exception) -> HTTPException:
    if isinstance(exc, IncidentNotFound):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found"
        )
    if isinstance(exc, IncidentConflict):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        )
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Incident could not be updated because it conflicts with existing data",
    )


@router.post(
    "/{incident_id}/confirm",
    response_model=IncidentRead,
    summary="Confirm a reported incident",
)
async def confirm_incident_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> IncidentRead:
    try:
        ensure_incident_access(db, incident_id, actor)
        incident = confirm_incident(db, incident_id)
        await manager.broadcast(
            {
                "type": "incident.confirmed",
                "incident_id": incident_id,
                "status": incident.status,
            },
            broadcast_hospitals=True,
        )
        for request_id, hospital_id in db.execute(
            select(HospitalRequest.id, HospitalRequest.hospital_id).where(
                HospitalRequest.incident_id == incident_id,
                HospitalRequest.status == "pending",
            )
        ):
            await manager.broadcast(
                {
                    "type": "hospital.request.created",
                    "incident_id": incident_id,
                    "hospital_request_id": request_id,
                    "hospital_id": hospital_id,
                    "status": "pending",
                },
                hospital_id=hospital_id,
            )
        return incident
    except (IncidentNotFound, IncidentConflict, PersistenceConflict) as exc:
        raise _handle_error(exc) from exc


@router.post(
    "/{incident_id}/cancel",
    response_model=IncidentRead,
    summary="Cancel a pending false alarm",
)
def cancel_incident_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> IncidentRead:
    try:
        ensure_incident_access(db, incident_id, actor)
        return cancel_incident(db, incident_id)
    except (IncidentNotFound, IncidentConflict, PersistenceConflict) as exc:
        raise _handle_error(exc) from exc


@router.post(
    "/{incident_id}/expire",
    response_model=IncidentRead,
    summary="Expire verification after its configured timeout",
)
async def expire_verification_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> IncidentRead:
    try:
        ensure_incident_access(db, incident_id, actor)
        incident = expire_incident_verification(db, incident_id)
        await manager.broadcast(
            {
                "type": "incident.expired",
                "incident_id": incident_id,
                "status": incident.status,
            },
            broadcast_hospitals=True,
        )
        for request_id, hospital_id in db.execute(
            select(HospitalRequest.id, HospitalRequest.hospital_id).where(
                HospitalRequest.incident_id == incident_id,
                HospitalRequest.status == "pending",
            )
        ):
            await manager.broadcast(
                {
                    "type": "hospital.request.created",
                    "incident_id": incident_id,
                    "hospital_request_id": request_id,
                    "hospital_id": hospital_id,
                    "status": "pending",
                },
                hospital_id=hospital_id,
            )
        return incident
    except (IncidentNotFound, IncidentConflict, PersistenceConflict) as exc:
        raise _handle_error(exc) from exc

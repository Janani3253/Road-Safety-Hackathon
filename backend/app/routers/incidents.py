from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.incidents import (
    IncidentCreate,
    IncidentListResponse,
    IncidentRead,
    IncidentStatus,
    IncidentStatusUpdate,
    IncidentUpdate,
    Severity,
)
from app.services.incidents import (
    IncidentConflict,
    IncidentNotFound,
    attach_reporter_details,
    create_incident,
    get_incident,
    list_incidents,
    update_incident,
    update_incident_status,
)
from app.services.persistence import PersistenceConflict
from app.core.auth import require_roles
from app.models.user import User
from app.routers.realtime import manager
from app.services.incident_access import ensure_incident_access

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post(
    "",
    response_model=IncidentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Report a new accident incident",
)
async def create_incident_endpoint(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> IncidentRead:
    try:
        incident = create_incident(db, payload, reporter_user_id=actor.id)
        await manager.broadcast(
            {
                "type": "incident.created",
                "incident_id": incident.id,
                "status": incident.status,
            },
            broadcast_hospitals=True,
        )
        return incident
    except PersistenceConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Incident could not be saved because it conflicts with existing data",
        ) from exc


@router.get("", response_model=IncidentListResponse, summary="List incidents")
def list_incidents_endpoint(
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    severity: Severity | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("dispatcher", "admin")),
) -> IncidentListResponse:
    items, total = list_incidents(
        db,
        status=status_filter,
        severity=severity,
        limit=limit,
        offset=offset,
    )
    return IncidentListResponse(
        items=attach_reporter_details(db, items),
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentRead,
    summary="Get an incident",
)
def get_incident_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> IncidentRead:
    try:
        ensure_incident_access(db, incident_id, actor)
        incident = get_incident(db, incident_id)
        if actor.role in {"dispatcher", "admin"}:
            return attach_reporter_details(db, [incident])[0]
        return IncidentRead.model_validate(incident)
    except IncidentNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found"
        ) from exc


@router.patch(
    "/{incident_id}",
    response_model=IncidentRead,
    summary="Update incident information",
)
def update_incident_endpoint(
    payload: IncidentUpdate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("dispatcher", "admin")),
) -> IncidentRead:
    try:
        return update_incident(
            db, incident_id, payload.model_dump(exclude_unset=True)
        )
    except IncidentNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found"
        ) from exc
    except PersistenceConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Incident update conflicts with existing data",
        ) from exc
    except IncidentConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.patch(
    "/{incident_id}/status",
    response_model=IncidentRead,
    summary="Advance an incident through its status lifecycle",
)
def update_status_endpoint(
    payload: IncidentStatusUpdate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("dispatcher", "admin")),
) -> IncidentRead:
    try:
        return update_incident_status(db, incident_id, payload.status)
    except IncidentNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found"
        ) from exc
    except IncidentConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except PersistenceConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Incident status conflicts with existing data",
        ) from exc


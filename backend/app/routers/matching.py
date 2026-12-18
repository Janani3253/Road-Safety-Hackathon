from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.matching import (
    AmbulanceMatchingResponse,
    HospitalMatchingResponse,
    RescueMatchingResponse,
)
from app.services.matching import (
    IncidentNotEligible,
    IncidentNotFound,
    get_ambulance_recommendations,
    get_hospital_recommendations,
    get_rescue_recommendations,
)
from app.core.auth import require_roles
from app.models.user import User
from app.services.incident_access import ensure_incident_access

router = APIRouter(prefix="/incidents", tags=["rescue matching"])


def _raise_incident_error(exc: Exception) -> HTTPException:
    if isinstance(exc, IncidentNotFound):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=str(exc),
    )


@router.get(
    "/{incident_id}/ambulance-recommendations",
    response_model=AmbulanceMatchingResponse,
    summary="Rank currently eligible ambulance records for an incident",
)
def ambulance_recommendations_endpoint(
    incident_id: int = Path(gt=0),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> AmbulanceMatchingResponse:
    try:
        ensure_incident_access(db, incident_id, actor)
        return get_ambulance_recommendations(db, incident_id, limit=limit)
    except (IncidentNotFound, IncidentNotEligible) as exc:
        raise _raise_incident_error(exc) from exc


@router.get(
    "/{incident_id}/hospital-recommendations",
    response_model=HospitalMatchingResponse,
    summary="Rank currently eligible hospital records for an incident",
)
def hospital_recommendations_endpoint(
    incident_id: int = Path(gt=0),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> HospitalMatchingResponse:
    try:
        ensure_incident_access(db, incident_id, actor)
        return get_hospital_recommendations(db, incident_id, limit=limit)
    except (IncidentNotFound, IncidentNotEligible) as exc:
        raise _raise_incident_error(exc) from exc


@router.get(
    "/{incident_id}/rescue-recommendations",
    response_model=RescueMatchingResponse,
    summary="Return combined ambulance and hospital recommendations",
)
def rescue_recommendations_endpoint(
    incident_id: int = Path(gt=0),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> RescueMatchingResponse:
    try:
        ensure_incident_access(db, incident_id, actor)
        return get_rescue_recommendations(db, incident_id, limit=limit)
    except (IncidentNotFound, IncidentNotEligible) as exc:
        raise _raise_incident_error(exc) from exc

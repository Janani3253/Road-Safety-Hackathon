from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.assessments import VictimAssessmentCreate, VictimAssessmentRead
from app.services.incidents import (
    IncidentConflict,
    IncidentNotFound,
)
from app.services.assessments import list_assessments, record_assessment
from app.services.persistence import PersistenceConflict
from app.core.auth import require_roles
from app.models.user import User
from app.services.incident_access import ensure_incident_access

router = APIRouter(prefix="/incidents", tags=["victim assessments"])


@router.post(
    "/{incident_id}/assessments",
    response_model=VictimAssessmentRead,
    status_code=status.HTTP_201_CREATED,
    summary="Record victim assessment information",
)
def create_assessment_endpoint(
    payload: VictimAssessmentCreate,
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> VictimAssessmentRead:
    try:
        ensure_incident_access(db, incident_id, actor)
        return record_assessment(
            db,
            incident_id,
            payload,
            assessor_user_id=actor.id,
        )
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
            detail="Assessment conflicts with existing data",
        ) from exc


@router.get(
    "/{incident_id}/assessments",
    response_model=list[VictimAssessmentRead],
    summary="List victim assessments for an incident",
)
def list_assessments_endpoint(
    incident_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> list[VictimAssessmentRead]:
    try:
        ensure_incident_access(db, incident_id, actor)
        return list_assessments(db, incident_id)
    except IncidentNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found"
        ) from exc

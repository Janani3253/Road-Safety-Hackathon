from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.models.victim_assessment import VictimAssessment
from app.schemas.assessments import VictimAssessmentCreate
from app.services.incidents import IncidentConflict, IncidentNotFound
from app.services.persistence import commit_session


def record_assessment(
    db: Session,
    incident_id: int,
    data: VictimAssessmentCreate,
    *,
    assessor_user_id: int,
) -> VictimAssessment:
    incident = db.scalar(
        select(Incident).where(Incident.id == incident_id).with_for_update()
    )
    if incident is None:
        raise IncidentNotFound
    if incident.verification_status != "confirmed":
        raise IncidentConflict(
            "Victim assessments require a confirmed incident"
        )
    if incident.status in {"completed", "cancelled"}:
        raise IncidentConflict("Closed incidents cannot receive assessments")

    assessment = VictimAssessment(
        incident_id=incident_id,
        assessed_by_user_id=assessor_user_id,
        **data.model_dump(exclude={"accident_type"}),
        assessed_at=datetime.now(UTC),
        status="completed",
    )
    incident.victim_count = data.total_victim_count
    if data.accident_type is not None:
        incident.accident_type = data.accident_type
    if incident.status == "verified":
        incident.status = "assessment_completed"
    db.add(assessment)
    commit_session(db)
    db.refresh(assessment)
    return assessment


def list_assessments(db: Session, incident_id: int) -> list[VictimAssessment]:
    exists = db.scalar(select(Incident.id).where(Incident.id == incident_id))
    if exists is None:
        raise IncidentNotFound
    return list(
        db.scalars(
            select(VictimAssessment)
            .where(VictimAssessment.incident_id == incident_id)
            .order_by(VictimAssessment.assessed_at.desc(), VictimAssessment.id.desc())
        )
    )

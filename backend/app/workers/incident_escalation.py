import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, get_engine
from app.models.coordination_event import CoordinationEvent
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.routers.realtime import manager
from app.services.emergency_effects import submit_queued_sms
from app.services.hospital_requests import create_automatic_hospital_requests
from app.services.persistence import commit_session

logger = logging.getLogger(__name__)


def process_due_escalations(db: Session, *, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    incidents = list(
        db.scalars(
            select(Incident)
            .where(
                Incident.status.in_(("reported", "verification_pending")),
                Incident.verification_status == "pending",
                or_(
                    Incident.verification_expires_at <= now,
                    and_(
                        Incident.verification_expires_at.is_(None),
                        Incident.reported_at <= now - timedelta(seconds=60),
                    ),
                ),
            )
            .order_by(Incident.verification_expires_at, Incident.id)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
    )
    for incident in incidents:
        incident.verification_status = "confirmed"
        incident.status = "verified"
        incident.verified_at = now
        incident.auto_escalated_at = now
        db.add(
            CoordinationEvent(
                incident_id=incident.id,
                event_type="incident_auto_escalated",
                status="confirmed",
                actor_user_id=None,
                details={"trigger": "no_user_response", "timeout_seconds": 60},
            )
        )
        queue_confirmation_followups(db, incident)
    if incidents:
        commit_session(db)
    return len(incidents)


def queue_confirmation_followups(db: Session, incident: Incident) -> None:
    create_automatic_hospital_requests(db, incident.id)
    from app.services.emergency_effects import queue_emergency_contact_notification

    queue_emergency_contact_notification(db, incident)


def run_worker_cycle() -> tuple[int, int, list[tuple[int, int, int]]]:
    get_engine()
    notifications: list[tuple[int, int, int]] = []
    with SessionLocal(bind=get_engine()) as db:
        escalated = process_due_escalations(db)
        if escalated:
            rows = db.execute(
                select(
                    HospitalRequest.incident_id,
                    HospitalRequest.id,
                    HospitalRequest.hospital_id,
                )
                .join(Incident, Incident.id == HospitalRequest.incident_id)
                .where(
                    Incident.auto_escalated_at.is_not(None),
                    HospitalRequest.status == "pending",
                    HospitalRequest.delivered_at.is_(None),
                )
            ).all()
            notifications = [(row[0], row[1], row[2]) for row in rows]
    with SessionLocal(bind=get_engine()) as db:
        sms_submitted = submit_queued_sms(db)
    return escalated, sms_submitted, notifications


async def run_background_worker(poll_seconds: int, stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            _, _, notifications = await asyncio.to_thread(run_worker_cycle)
            for incident_id, request_id, hospital_id in notifications:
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
        except Exception:
            logger.exception("Background incident processing cycle failed")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds)
        except asyncio.TimeoutError:
            pass

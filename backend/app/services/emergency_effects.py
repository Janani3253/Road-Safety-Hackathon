from datetime import UTC, datetime, timedelta

import httpx

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.incident import Incident
from app.models.sms_delivery import SmsDelivery
from app.models.user import User


def queue_emergency_contact_notification(db: Session, incident: Incident) -> None:
    if incident.reported_by_user_id is None:
        return
    user = db.scalar(
        select(User).where(User.id == incident.reported_by_user_id).with_for_update()
    )
    if user is None:
        return
    existing = db.scalar(
        select(SmsDelivery.id).where(
            SmsDelivery.incident_id == incident.id,
            SmsDelivery.contact_user_id == user.id,
        )
    )
    if existing is not None:
        return
    if not user.emergency_contact_consent:
        delivery_status = "suppressed_no_consent"
    elif not user.emergency_contact_phone:
        delivery_status = "suppressed_no_contact"
    else:
        delivery_status = "queued"
    db.add(
        SmsDelivery(
            incident_id=incident.id,
            contact_user_id=user.id,
            provider=get_settings().sms_provider.strip().lower(),
            status=delivery_status,
        )
    )


def submit_queued_sms(db: Session, *, now: datetime | None = None) -> int:
    from app.services.sms import get_sms_provider, incident_notification_body

    now = now or datetime.now(UTC)
    provider = get_sms_provider()
    stale_before = now - timedelta(minutes=15)
    stale_claims = list(
        db.scalars(
            select(SmsDelivery)
            .where(
                SmsDelivery.status == "sending",
                SmsDelivery.claimed_at <= stale_before,
            )
            .with_for_update(skip_locked=True)
        )
    )
    for delivery in stale_claims:
        delivery.status = "unknown"
        delivery.last_error_code = "submission_outcome_unknown"
    if stale_claims:
        db.commit()
    deliveries = list(
        db.scalars(
            select(SmsDelivery)
            .where(SmsDelivery.status == "queued")
            .order_by(SmsDelivery.created_at, SmsDelivery.id)
            .limit(25)
            .with_for_update(skip_locked=True)
        )
    )
    for delivery in deliveries:
        user = (
            db.scalar(
                select(User)
                .where(User.id == delivery.contact_user_id)
                .with_for_update()
            )
            if delivery.contact_user_id is not None
            else None
        )
        if user is None or not user.emergency_contact_consent:
            delivery.status = "suppressed_no_consent"
            delivery.last_error_code = "consent_missing"
            continue
        if not user.emergency_contact_phone:
            delivery.status = "suppressed_no_contact"
            delivery.last_error_code = "contact_number_missing"
            continue
        if provider is None or not provider.is_configured():
            delivery.status = "not_configured"
            delivery.last_error_code = "sms_provider_disabled"
            continue
        delivery.status = "sending"
        delivery.claimed_at = now
        delivery.attempt_count += 1
        delivery.last_error_code = None
    db.commit()

    submitted = 0
    for delivery_id in [item.id for item in deliveries if item.status == "sending"]:
        delivery = db.get(SmsDelivery, delivery_id)
        if delivery is None:
            continue
        user = (
            db.get(User, delivery.contact_user_id)
            if delivery.contact_user_id is not None
            else None
        )
        if user is None or not user.emergency_contact_phone:
            delivery.status = "unknown"
            delivery.last_error_code = "contact_unavailable_after_claim"
            db.commit()
            continue
        incident = db.get(Incident, delivery.incident_id)
        if incident is None:
            delivery.status = "unknown"
            delivery.last_error_code = "incident_unavailable"
            db.commit()
            continue
        try:
            result = provider.submit(
                user.emergency_contact_phone,
                delivery.incident_id,
                delivery.id,
                message_body=incident_notification_body(incident),
            )
        except httpx.RequestError as error:
            delivery.status = "unknown"
            delivery.last_error_code = "provider_transport_error"
        else:
            if result.accepted and result.message_id:
                delivery.provider_message_id = result.message_id
                delivery.status = "submitted"
                delivery.submitted_at = now
                submitted += 1
            elif (result.error_code or "").startswith("sms_provider_http_5"):
                delivery.status = "unknown"
                delivery.last_error_code = result.error_code
            else:
                delivery.status = "failed"
                delivery.last_error_code = result.error_code or "provider_rejected"
        db.commit()
    return submitted

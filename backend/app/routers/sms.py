from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.sms_delivery import SmsDelivery
from app.models.user import User
from app.core.auth import require_roles
from app.schemas.sms import SmsDeliveryRead
from app.services.sms import verify_twilio_signature
from app.services.incident_access import ensure_incident_access

router = APIRouter(prefix="/sms", tags=["SMS delivery"])


@router.get(
    "/incidents/{incident_id}/deliveries",
    response_model=list[SmsDeliveryRead],
)
def list_incident_sms_deliveries(
    incident_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> list[SmsDeliveryRead]:
    ensure_incident_access(db, incident_id, actor)
    deliveries = db.scalars(
        select(SmsDelivery)
        .where(SmsDelivery.incident_id == incident_id)
        .order_by(SmsDelivery.created_at, SmsDelivery.id)
    )
    return [SmsDeliveryRead.model_validate(item) for item in deliveries]


@router.get(
    "/incidents/{incident_id}/delivery-status",
    response_model=list[SmsDeliveryRead],
)
def list_user_incident_sms_delivery_status(
    incident_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> list[SmsDeliveryRead]:
    ensure_incident_access(db, incident_id, actor)
    deliveries = db.scalars(
        select(SmsDelivery)
        .where(
            SmsDelivery.incident_id == incident_id,
            SmsDelivery.contact_user_id == actor.id,
        )
        .order_by(SmsDelivery.created_at, SmsDelivery.id)
    )
    return [SmsDeliveryRead.model_validate(item) for item in deliveries]


@router.post("/webhooks/twilio/{delivery_id}")
async def twilio_status_webhook(
    delivery_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    if (
        settings.sms_provider.strip().lower() != "twilio"
        or settings.telephony_api_key is None
        or not settings.sms_webhook_base_url
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SMS delivery callbacks are not configured",
        )
    form_values = parse_qs((await request.body()).decode("utf-8"), keep_blank_values=True)
    callback_url = (
        settings.sms_webhook_base_url.rstrip("/")
        + request.url.path
    )
    if not verify_twilio_signature(
        request_url=callback_url,
        form_values=form_values,
        signature=request.headers.get("X-Twilio-Signature"),
        auth_token=settings.telephony_api_key.get_secret_value(),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid SMS provider signature",
        )

    delivery = db.scalar(
        select(SmsDelivery)
        .where(SmsDelivery.id == delivery_id)
        .with_for_update()
    )
    if delivery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")
    provider_message_id = (form_values.get("MessageSid") or [""])[0]
    if (
        delivery.provider_message_id is None
        or provider_message_id != delivery.provider_message_id
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Message ID mismatch")

    callback_status = (form_values.get("MessageStatus") or [""])[0].lower()
    if delivery.status not in {"delivered", "failed", "undelivered"}:
        if callback_status == "delivered":
            from datetime import UTC, datetime

            delivery.status = "delivered"
            delivery.delivered_at = datetime.now(UTC)
            delivery.last_error_code = None
        elif callback_status in {"failed", "undelivered"}:
            delivery.status = callback_status
            delivery.last_error_code = "provider_delivery_failed"
        elif callback_status in {"accepted", "queued", "sending", "sent"}:
            delivery.status = "submitted"
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Unsupported SMS delivery status",
            )
        db.commit()
    return {"status": delivery.status}

from fastapi import APIRouter, Header, HTTPException, Request, status

from app.services.telephony import verify_webhook_signature


router = APIRouter(prefix="/telephony", tags=["telephony"])


@router.post("/webhooks/mock")
async def mock_telephony_webhook(
    request: Request,
    x_rescuepulse_signature: str | None = Header(default=None),
) -> dict:
    payload = await request.body()
    if not verify_webhook_signature(payload, x_rescuepulse_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid telephony webhook signature",
        )
    body = await request.json()
    call_status = body.get("status")
    if call_status not in {"initiated", "answered", "failed", "unavailable", "completed"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid call status",
        )
    return {
        "accepted": True,
        "status": call_status,
        "real_call_placed": False,
    }

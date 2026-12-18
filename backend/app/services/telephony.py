import hashlib
import hmac
from typing import Protocol

from app.core.config import get_settings


class TelephonyAdapter(Protocol):
    def initiate(self, destination: str, callback_url: str | None = None) -> dict: ...


class MockTelephonyAdapter:
    def initiate(self, destination: str, callback_url: str | None = None) -> dict:
        return {
            "provider_status": "sandbox_initiated",
            "provider_call_id": None,
            "real_call_placed": False,
            "message": "Mock telephony only; no real call was placed.",
        }


def get_telephony_adapter() -> TelephonyAdapter:
    settings = get_settings()
    if settings.telephony_provider.lower() == "mock":
        return MockTelephonyAdapter()
    return MockTelephonyAdapter()


def verify_webhook_signature(payload: bytes, signature: str | None) -> bool:
    settings = get_settings()
    if settings.telephony_webhook_secret is None:
        return False
    secret = settings.telephony_webhook_secret.get_secret_value()
    expected = hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    if signature is None:
        return False
    supplied = signature.removeprefix("sha256=").strip().lower()
    return hmac.compare_digest(expected, supplied)

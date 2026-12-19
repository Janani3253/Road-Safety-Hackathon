import base64
import hashlib
import hmac
from dataclasses import dataclass

import httpx

from app.core.config import Settings, get_settings
from app.models.incident import Incident


@dataclass(frozen=True)
class SmsSubmission:
    accepted: bool
    message_id: str | None
    error_code: str | None = None


class TwilioSmsProvider:
    def __init__(self, settings: Settings):
        self._settings = settings

    def is_configured(self) -> bool:
        return all(
            (
                self._settings.telephony_account_sid,
                self._settings.telephony_api_key,
                self._settings.telephony_from_number,
                self._settings.sms_webhook_base_url,
            )
        )

    def submit(
        self,
        destination: str,
        incident_id: int,
        delivery_id: int,
        *,
        message_body: str | None = None,
    ) -> SmsSubmission:
        if not self.is_configured():
            return SmsSubmission(False, None, "sms_provider_not_configured")

        sid = self._settings.telephony_account_sid.get_secret_value()
        token = self._settings.telephony_api_key.get_secret_value()
        source = self._settings.telephony_from_number.get_secret_value()
        base_url = self._settings.sms_webhook_base_url.rstrip("/")
        callback_url = (
            f"{base_url}/api/v1/sms/webhooks/twilio/{delivery_id}"
        )
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            data={
                "To": destination,
                "From": source,
                "Body": message_body or (
                    "RescuePulse AI recorded a confirmed incident report for "
                    f"your contact (incident {incident_id}). Automatic escalation "
                    "may follow no response; this is not a medical assessment or "
                    "dispatch. Please check on them or contact local emergency services."
                ),
                "StatusCallback": callback_url,
            },
            auth=(sid, token),
            timeout=10,
        )
        if response.status_code < 200 or response.status_code >= 300:
            if response.status_code >= 500:
                return SmsSubmission(
                    False, None, f"sms_provider_http_{response.status_code}"
                )
            return SmsSubmission(
                False, None, f"sms_provider_http_{response.status_code}"
            )
        try:
            message_id = response.json().get("sid")
        except ValueError:
            message_id = None
        if not isinstance(message_id, str) or not message_id:
            return SmsSubmission(False, None, "sms_provider_missing_message_id")
        return SmsSubmission(True, message_id)


def get_sms_provider() -> TwilioSmsProvider | None:
    settings = get_settings()
    if settings.sms_provider.strip().lower() != "twilio":
        return None
    return TwilioSmsProvider(settings)


def incident_notification_body(incident: Incident) -> str:
    details = [
        f"RescuePulse AI: incident #{incident.id} has been confirmed.",
        f"Severity: {incident.severity}.",
    ]
    if incident.location_description:
        location = " ".join(incident.location_description.split())[:140]
        details.append(f"Location: {location}.")
    if incident.latitude is not None and incident.longitude is not None:
        details.append(
            f"GPS: {float(incident.latitude):.5f}, {float(incident.longitude):.5f}."
        )
    details.append(
        "This is not a dispatch or medical assessment. Please check on your "
        "contact or contact local emergency services."
    )
    return " ".join(details)


def verify_twilio_signature(
    *,
    request_url: str,
    form_values: dict[str, list[str]],
    signature: str | None,
    auth_token: str,
) -> bool:
    if not signature:
        return False
    material = request_url
    for key in sorted(form_values):
        material += key + "".join(sorted(form_values[key]))
    digest = hmac.new(
        auth_token.encode("utf-8"),
        material.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected, signature)

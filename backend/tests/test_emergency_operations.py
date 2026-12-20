import os
import unittest
import base64
import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.auth import create_access_token, get_current_user, hash_password
from app.core.config import get_settings
from app.database.session import Base, get_db
from app.main import api_app, app
from app.models.ambulance import Ambulance
from app.models.coordination_event import CoordinationEvent
from app.models.hospital import Hospital
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.sms_delivery import SmsDelivery
from app.models.user import User
from app.services.sms import (
    TwilioSmsProvider,
)
from app.workers.incident_escalation import process_due_escalations
from pydantic import SecretStr
from app.core.config import Settings


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class EmergencyOperationsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_sms_provider = os.environ.get("SMS_PROVIDER")
        os.environ["SMS_PROVIDER"] = "mock"
        get_settings.cache_clear()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)

        def override_get_db():
            with self.session_factory() as db:
                yield db

        api_app.dependency_overrides[get_db] = override_get_db
        api_app.dependency_overrides.pop(get_current_user, None)
        self.client = TestClient(app)
        self.now = datetime.now(UTC)

    def tearDown(self) -> None:
        api_app.dependency_overrides.pop(get_db, None)
        api_app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        if self.previous_sms_provider is None:
            os.environ.pop("SMS_PROVIDER", None)
        else:
            os.environ["SMS_PROVIDER"] = self.previous_sms_provider
        get_settings.cache_clear()

    def create_user(
        self,
        role: str,
        *,
        hospital_id: int | None = None,
        consent: bool = False,
        emergency_phone: str | None = None,
    ) -> User:
        with self.session_factory() as db:
            user = User(
                full_name=f"Test {role.title()}",
                email=f"{role}-{datetime.now(UTC).timestamp()}@example.test",
                password_hash=hash_password("StrongPass1!"),
                role=role,
                hospital_id=hospital_id,
                is_active=True,
                emergency_contact_consent=consent,
                emergency_contact_phone=emergency_phone,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user

    def headers(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user)
        return {"authorization": f"Bearer {token}"}

    def create_hospital(
        self,
        name: str,
        *,
        verified: bool = True,
        latitude: float = 12.9716,
        longitude: float = 77.5946,
    ) -> Hospital:
        with self.session_factory() as db:
            hospital = Hospital(
                name=name,
                status="active",
                is_verified=verified,
                latitude=latitude,
                longitude=longitude,
                emergency_department_status="ready",
                facilities=[],
                operational_data_updated_at=self.now,
            )
            db.add(hospital)
            db.flush()
            db.add(
                User(
                    full_name=f"{name} Responder",
                    email=f"hospital-{hospital.id}@example.test",
                    password_hash="unused",
                    role="hospital",
                    hospital_id=hospital.id,
                    is_active=True,
                )
            )
            db.commit()
            db.refresh(hospital)
            return hospital

    def create_incident(self, reporter: User, *, deadline: datetime | None = None) -> Incident:
        with self.session_factory() as db:
            incident = Incident(
                reported_by_user_id=reporter.id,
                client_request_id=f"request-{datetime.now(UTC).timestamp()}",
                status="verification_pending",
                verification_status="pending",
                severity="high",
                latitude=12.9716,
                longitude=77.5946,
                detection_source="mobile_sensor",
                reported_at=self.now,
                verification_expires_at=deadline or self.now + timedelta(seconds=60),
            )
            db.add(incident)
            db.commit()
            db.refresh(incident)
            return incident

    def test_deadline_worker_escalates_once_and_creates_verified_hospital_requests(self) -> None:
        reporter = self.create_user(
            "operator",
            consent=True,
            emergency_phone="+15555550123",
        )
        verified = self.create_hospital("Verified Nearby")
        self.create_hospital("Unverified Nearby", verified=False)
        incident = self.create_incident(
            reporter,
            deadline=self.now - timedelta(seconds=1),
        )

        with self.session_factory() as db:
            self.assertEqual(process_due_escalations(db, now=self.now), 1)
        with self.session_factory() as db:
            self.assertEqual(process_due_escalations(db, now=self.now), 0)
            stored = db.get(Incident, incident.id)
            self.assertEqual(stored.verification_status, "confirmed")
            self.assertEqual(stored.status, "verified")
            self.assertIsNotNone(stored.auto_escalated_at)
            requests = list(
                db.scalars(
                    select(HospitalRequest).where(
                        HospitalRequest.incident_id == incident.id
                    )
                )
            )
            self.assertEqual([request.hospital_id for request in requests], [verified.id])
            self.assertEqual(requests[0].requested_by_user_id, None)
            delivery = db.scalar(
                select(SmsDelivery).where(SmsDelivery.incident_id == incident.id)
            )
            self.assertEqual(delivery.status, "queued")
            events = list(
                db.scalars(
                    select(CoordinationEvent).where(
                        CoordinationEvent.incident_id == incident.id,
                        CoordinationEvent.event_type == "incident_auto_escalated",
                    )
                )
            )
            self.assertEqual(len(events), 1)

    def test_manual_confirmation_queues_sms_but_mock_provider_never_sends(self) -> None:
        reporter = self.create_user(
            "operator",
            consent=True,
            emergency_phone="+15555550123",
        )
        verified_hospital = self.create_hospital("Manual Match Nearby")
        self.create_hospital("Manual Match Unverified", verified=False)
        incident = self.create_incident(reporter)
        response = self.client.post(
            f"/api/v1/incidents/{incident.id}/confirm",
            headers=self.headers(reporter),
        )
        self.assertEqual(response.status_code, 200, response.text)

        with self.session_factory() as db:
            requests = list(
                db.scalars(
                    select(HospitalRequest).where(
                        HospitalRequest.incident_id == incident.id
                    )
                )
            )
            self.assertEqual(
                [request.hospital_id for request in requests],
                [verified_hospital.id],
            )
            delivery = db.scalar(
                select(SmsDelivery).where(SmsDelivery.incident_id == incident.id)
            )
            self.assertEqual(delivery.status, "queued")
            self.assertEqual(delivery.provider, "mock")
            from app.services.emergency_effects import submit_queued_sms

            self.assertEqual(submit_queued_sms(db, now=self.now), 0)
        with self.session_factory() as db:
            delivery = db.scalar(
                select(SmsDelivery).where(SmsDelivery.incident_id == incident.id)
            )
            self.assertEqual(delivery.status, "not_configured")
            self.assertIsNone(delivery.provider_message_id)
            self.assertIsNone(delivery.delivered_at)
        delivery_status = self.client.get(
            f"/api/v1/sms/incidents/{incident.id}/delivery-status",
            headers=self.headers(reporter),
        )
        self.assertEqual(delivery_status.status_code, 200, delivery_status.text)
        self.assertEqual(delivery_status.json()[0]["provider"], "mock")
        self.assertEqual(delivery_status.json()[0]["status"], "not_configured")
        other_user = self.create_user("operator")
        denied = self.client.get(
            f"/api/v1/sms/incidents/{incident.id}/delivery-status",
            headers=self.headers(other_user),
        )
        self.assertEqual(denied.status_code, 404)

    def test_hospital_matching_failure_rolls_back_manual_confirmation(self) -> None:
        reporter = self.create_user("operator")
        incident = self.create_incident(reporter)
        client = TestClient(app, raise_server_exceptions=False)

        with patch(
            "app.workers.incident_escalation.create_automatic_hospital_requests",
            side_effect=RuntimeError("test matching failure"),
        ):
            response = client.post(
                f"/api/v1/incidents/{incident.id}/confirm",
                headers=self.headers(reporter),
            )

        self.assertEqual(response.status_code, 500)
        with self.session_factory() as db:
            stored = db.get(Incident, incident.id)
            self.assertEqual(stored.verification_status, "pending")
            self.assertEqual(stored.status, "verification_pending")
            self.assertEqual(
                db.scalar(
                    select(HospitalRequest.id).where(
                        HospitalRequest.incident_id == incident.id
                    )
                ),
                None,
            )
            self.assertEqual(
                db.scalar(
                    select(SmsDelivery.id).where(
                        SmsDelivery.incident_id == incident.id
                    )
                ),
                None,
            )

    def test_sms_delivery_provider_defaults_to_mock_and_accepts_explicit_twilio(self) -> None:
        reporter = self.create_user("operator")
        another_contact = self.create_user("operator")
        incident = self.create_incident(reporter)

        with self.session_factory() as db:
            default_delivery = SmsDelivery(
                incident_id=incident.id,
                contact_user_id=reporter.id,
                status="queued",
            )
            twilio_delivery = SmsDelivery(
                incident_id=incident.id,
                contact_user_id=another_contact.id,
                provider="twilio",
                status="queued",
            )
            db.add_all((default_delivery, twilio_delivery))
            db.commit()
            db.refresh(default_delivery)
            db.refresh(twilio_delivery)

            self.assertEqual(default_delivery.provider, "mock")
            self.assertEqual(twilio_delivery.provider, "twilio")

    def test_delivery_queue_records_explicit_twilio_runtime_selection(self) -> None:
        reporter = self.create_user(
            "operator",
            consent=True,
            emergency_phone="+15555550123",
        )
        incident = self.create_incident(reporter)
        with patch.dict(os.environ, {"SMS_PROVIDER": "twilio"}):
            get_settings.cache_clear()
            response = self.client.post(
                f"/api/v1/incidents/{incident.id}/confirm",
                headers=self.headers(reporter),
            )
            self.assertEqual(response.status_code, 200, response.text)

        get_settings.cache_clear()
        with self.session_factory() as db:
            delivery = db.scalar(
                select(SmsDelivery).where(SmsDelivery.incident_id == incident.id)
            )
            self.assertEqual(delivery.provider, "twilio")

    def test_sms_without_explicit_consent_is_suppressed(self) -> None:
        reporter = self.create_user(
            "operator",
            consent=False,
            emergency_phone="+15555550123",
        )
        incident = self.create_incident(reporter)
        response = self.client.post(
            f"/api/v1/incidents/{incident.id}/confirm",
            headers=self.headers(reporter),
        )
        self.assertEqual(response.status_code, 200, response.text)

        with self.session_factory() as db:
            from app.services.emergency_effects import submit_queued_sms

            self.assertEqual(submit_queued_sms(db, now=self.now), 0)
        with self.session_factory() as db:
            delivery = db.scalar(
                select(SmsDelivery).where(SmsDelivery.incident_id == incident.id)
            )
            self.assertEqual(delivery.status, "suppressed_no_consent")
            self.assertIsNone(delivery.provider_message_id)

    def test_hospital_request_acceptance_and_owned_ambulance_assignment(self) -> None:
        reporter = self.create_user("operator")
        hospital = self.create_hospital("Verified Hospital")
        hospital_user = self.create_user("hospital", hospital_id=hospital.id)
        ambulance = Ambulance(
            vehicle_number="RP-AMB-01",
            hospital_id=hospital.id,
            status="available",
            latitude=12.9716,
            longitude=77.5946,
            location_updated_at=datetime.now(UTC),
        )
        with self.session_factory() as db:
            db.add(ambulance)
            db.commit()
            db.refresh(ambulance)
            ambulance_id = ambulance.id
        incident = self.create_incident(reporter)
        confirmed = self.client.post(
            f"/api/v1/incidents/{incident.id}/confirm",
            headers=self.headers(reporter),
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)

        requests = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self.headers(hospital_user),
        )
        self.assertEqual(requests.status_code, 200, requests.text)
        hospital_request = next(
            item for item in requests.json()["requests"] if item["incident_id"] == incident.id
        )
        request_id = hospital_request["id"]
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
                headers=self.headers(hospital_user),
            ).status_code,
            200,
        )
        accepted = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=self.headers(hospital_user),
            json={"decision": "accepted"},
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)

        assigned = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/ambulance",
            headers=self.headers(hospital_user),
            json={"ambulance_id": ambulance_id},
        )
        self.assertEqual(assigned.status_code, 200, assigned.text)
        self.assertEqual(assigned.json()["assigned_ambulance"], "RP-AMB-01")
        self.assertEqual(assigned.json()["assignment_status"], "assigned")
        with self.session_factory() as db:
            self.assertEqual(db.get(Ambulance, ambulance_id).status, "assigned")
            self.assertEqual(db.get(Incident, incident.id).status, "hospital_assigned")

        repeated = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/ambulance",
            headers=self.headers(hospital_user),
            json={"ambulance_id": ambulance_id},
        )
        self.assertEqual(repeated.status_code, 200, repeated.text)

    def test_hospital_cannot_assign_another_hospitals_ambulance_or_request(self) -> None:
        reporter = self.create_user("operator")
        hospital_a = self.create_hospital("Hospital A")
        hospital_b = self.create_hospital("Hospital B")
        user_a = self.create_user("hospital", hospital_id=hospital_a.id)
        user_b = self.create_user("hospital", hospital_id=hospital_b.id)
        ambulance_b = Ambulance(
            vehicle_number="RP-AMB-02",
            hospital_id=hospital_b.id,
            status="available",
        )
        with self.session_factory() as db:
            db.add(ambulance_b)
            db.commit()
            db.refresh(ambulance_b)
            ambulance_b_id = ambulance_b.id
        incident = self.create_incident(reporter)
        self.client.post(
            f"/api/v1/incidents/{incident.id}/confirm",
            headers=self.headers(reporter),
        )
        overview_a = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self.headers(user_a),
        )
        request_a = next(
            item for item in overview_a.json()["requests"]
            if item["hospital_id"] == hospital_a.id
        )
        self.client.post(
            f"/api/v1/hospitals/me/requests/{request_a['id']}/acknowledge",
            headers=self.headers(user_a),
        )
        self.client.post(
            f"/api/v1/hospitals/me/requests/{request_a['id']}/response",
            headers=self.headers(user_a),
            json={"decision": "accepted"},
        )
        forbidden = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_a['id']}/ambulance",
            headers=self.headers(user_a),
            json={"ambulance_id": ambulance_b_id},
        )
        self.assertEqual(forbidden.status_code, 404)
        hidden = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self.headers(user_b),
        )
        self.assertTrue(
            all(item["hospital_id"] == hospital_b.id for item in hidden.json()["requests"])
        )

    def test_only_admin_can_enable_a_hospital_for_matching(self) -> None:
        hospital = self.create_hospital("Unverified Hospital", verified=False)
        operator = self.create_user("operator")
        denied = self.client.patch(
            f"/api/v1/hospitals/{hospital.id}/verification",
            headers=self.headers(operator),
            json={"is_verified": True},
        )
        self.assertEqual(denied.status_code, 403)

        admin = self.create_user("admin")
        allowed = self.client.patch(
            f"/api/v1/hospitals/{hospital.id}/verification",
            headers=self.headers(admin),
            json={"is_verified": True},
        )
        self.assertEqual(allowed.status_code, 200, allowed.text)
        self.assertTrue(allowed.json()["is_verified"])

    def test_sms_provider_http_submission_is_mocked_and_only_marks_submitted(self) -> None:
        settings = Settings(
            sms_provider="twilio",
            telephony_account_sid=SecretStr("AC00000000000000000000000000000000"),
            telephony_api_key=SecretStr("test-auth-token"),
            telephony_from_number=SecretStr("+15555550000"),
            sms_webhook_base_url="https://api.example.test",
        )
        provider = TwilioSmsProvider(settings)
        message = (
            "RescuePulse AI: incident #21 has been confirmed. Severity: critical. "
            "Location: Test junction. GPS: 12.97160, 77.59460. "
            "This is not a dispatch or medical assessment."
        )
        with patch(
            "app.services.sms.httpx.post",
            return_value=type(
                "Response",
                (),
                {
                    "status_code": 201,
                    "json": lambda self: {"sid": "SM00000000000000000000000000000000"},
                },
            )(),
        ) as post:
            result = provider.submit(
                "+15555550123",
                21,
                33,
                message_body=message,
            )
        self.assertTrue(result.accepted)
        self.assertEqual(result.message_id, "SM00000000000000000000000000000000")
        self.assertIn("/Messages.json", post.call_args.args[0])
        self.assertEqual(post.call_args.kwargs["data"]["Body"], message)

    def test_twilio_status_callback_requires_signature_and_records_delivery(self) -> None:
        old_values = {
            key: os.environ.get(key)
            for key in (
                "SMS_PROVIDER",
                "TELEPHONY_ACCOUNT_SID",
                "TELEPHONY_API_KEY",
                "TELEPHONY_FROM_NUMBER",
                "SMS_WEBHOOK_BASE_URL",
            )
        }
        os.environ.update(
            {
                "SMS_PROVIDER": "twilio",
                "TELEPHONY_ACCOUNT_SID": "AC00000000000000000000000000000000",
                "TELEPHONY_API_KEY": "test-auth-token",
                "TELEPHONY_FROM_NUMBER": "+15555550000",
                "SMS_WEBHOOK_BASE_URL": "https://api.example.test",
            }
        )
        get_settings.cache_clear()
        try:
            reporter = self.create_user("operator")
            incident = self.create_incident(reporter)
            with self.session_factory() as db:
                delivery = SmsDelivery(
                    incident_id=incident.id,
                    contact_user_id=reporter.id,
                    provider="twilio",
                    provider_message_id="SM00000000000000000000000000000000",
                    status="submitted",
                    submitted_at=self.now,
                )
                db.add(delivery)
                db.commit()
                db.refresh(delivery)
                delivery_id = delivery.id
            url = (
                "https://api.example.test/api/v1/sms/webhooks/twilio/"
                f"{delivery_id}"
            )
            values = {
                "MessageSid": ["SM00000000000000000000000000000000"],
                "MessageStatus": ["delivered"],
            }
            material = url + "MessageSid" + values["MessageSid"][0]
            material += "MessageStatus" + values["MessageStatus"][0]
            invalid_signature = self.client.post(
                f"/api/v1/sms/webhooks/twilio/{delivery_id}",
                content=urlencode({key: value[0] for key, value in values.items()}),
                headers={
                    "content-type": "application/x-www-form-urlencoded",
                    "X-Twilio-Signature": "invalid-signature",
                },
            )
            self.assertEqual(invalid_signature.status_code, 403)
            signature = base64.b64encode(
                hmac.new(
                    b"test-auth-token",
                    material.encode("utf-8"),
                    hashlib.sha1,
                ).digest()
            ).decode("ascii")
            response = self.client.post(
                f"/api/v1/sms/webhooks/twilio/{delivery_id}",
                content=urlencode({key: value[0] for key, value in values.items()}),
                headers={
                    "content-type": "application/x-www-form-urlencoded",
                    "X-Twilio-Signature": signature,
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            with self.session_factory() as db:
                stored = db.get(SmsDelivery, delivery_id)
                self.assertEqual(stored.status, "delivered")
                self.assertIsNotNone(stored.delivered_at)
        finally:
            for key, value in old_values.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            get_settings.cache_clear()


if __name__ == "__main__":
    unittest.main()

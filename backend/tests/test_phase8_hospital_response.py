import unittest
import os
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.auth import create_access_token, get_current_user, hash_password
from app.core.config import get_settings
from app.database.session import Base, get_db
from app.main import api_app, app
from app.models.ambulance import Ambulance
from app.models.hospital import Hospital
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.user import User
from app.routers.realtime import ConnectionManager


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class Phase8HospitalResponseTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["JWT_SECRET"] = "phase8-test-secret-not-for-production"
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
        get_settings.cache_clear()

    def create_user(
        self,
        role: str,
        *,
        hospital_id: int | None = None,
        email: str | None = None,
    ) -> User:
        with self.session_factory() as db:
            user = User(
                full_name=f"Test {role.title()}",
                email=email or f"{role}-{datetime.now(UTC).timestamp()}@example.test",
                password_hash=hash_password("StrongPass1!"),
                role=role,
                hospital_id=hospital_id,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user

    def token_headers(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user)
        return {"authorization": f"Bearer {token}"}

    def create_hospital(self, name: str) -> Hospital:
        with self.session_factory() as db:
            hospital = Hospital(name=name, status="active")
            db.add(hospital)
            db.commit()
            db.refresh(hospital)
            return hospital

    def create_incident(self, reporter: User | None = None) -> Incident:
        with self.session_factory() as db:
            incident = Incident(
                reported_by_user_id=reporter.id if reporter else None,
                status="verified",
                verification_status="confirmed",
                severity="high",
                victim_count=2,
                detection_source="manual_report",
                location_description="Test location",
                latitude=12.9716,
                longitude=77.5946,
                reported_at=self.now,
            )
            db.add(incident)
            db.commit()
            db.refresh(incident)
            return incident

    def test_only_admin_can_provision_and_hospital_status_gates_login(self) -> None:
        hospital = self.create_hospital("Provisioned Hospital")
        admin = self.create_user("admin")
        created = self.client.post(
            f"/api/v1/hospitals/{hospital.id}/users",
            headers=self.token_headers(admin),
            json={
                "full_name": "Hospital Responder",
                "email": "responder@example.com",
                "password": "StrongPass1!",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["role"], "hospital")
        self.assertEqual(created.json()["hospital_id"], hospital.id)
        self.assertNotIn("password_hash", created.json())

        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "responder@example.com", "password": "StrongPass1!"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        hospital_headers = {
            "authorization": f"Bearer {login.json()['access_token']}"
        }
        self.assertEqual(
            self.client.get("/api/v1/hospitals/me", headers=hospital_headers).status_code,
            200,
        )

        with self.session_factory() as db:
            db.get(Hospital, hospital.id).status = "inactive"
            db.commit()
        self.assertEqual(
            self.client.post(
                "/api/v1/auth/login",
                json={
                    "email": "responder@example.com",
                    "password": "StrongPass1!",
                },
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/api/v1/hospitals/me", headers=hospital_headers).status_code,
            403,
        )

        dispatcher = self.create_user("dispatcher")
        forbidden = self.client.post(
            f"/api/v1/hospitals/{hospital.id}/users",
            headers=self.token_headers(dispatcher),
            json={
                "full_name": "Another Responder",
                "email": "another@example.com",
                "password": "StrongPass1!",
            },
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_request_delivery_response_is_idempotent_and_hospital_scoped(self) -> None:
        hospital_a = self.create_hospital("Hospital A")
        hospital_b = self.create_hospital("Hospital B")
        hospital_user_a = self.create_user("hospital", hospital_id=hospital_a.id)
        hospital_user_b = self.create_user("hospital", hospital_id=hospital_b.id)
        dispatcher = self.create_user("dispatcher")
        owner = self.create_user("operator")
        other_operator = self.create_user("operator")
        incident = self.create_incident(owner)
        dispatch_headers = self.token_headers(dispatcher)

        created = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=dispatch_headers,
            json={"hospital_id": hospital_a.id, "request_notes": "Dispatcher review"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        request_id = created.json()["id"]
        duplicate = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=dispatch_headers,
            json={"hospital_id": hospital_a.id, "request_notes": "Do not duplicate"},
        )
        self.assertEqual(duplicate.status_code, 200, duplicate.text)
        self.assertEqual(duplicate.json()["id"], request_id)

        hospital_a_headers = self.token_headers(hospital_user_a)
        hospital_b_headers = self.token_headers(hospital_user_b)
        incoming_a = self.client.get(
            "/api/v1/hospitals/me/requests", headers=hospital_a_headers
        )
        incoming_b = self.client.get(
            "/api/v1/hospitals/me/requests", headers=hospital_b_headers
        )
        self.assertEqual(incoming_a.status_code, 200, incoming_a.text)
        self.assertEqual(incoming_b.status_code, 200, incoming_b.text)
        self.assertEqual(len(incoming_a.json()["requests"]), 1)
        self.assertEqual(incoming_a.json()["requests"][0]["delivered_at"], None)
        self.assertEqual(incoming_b.json()["requests"], [])
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
                headers=hospital_b_headers,
            ).status_code,
            404,
        )

        premature = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=hospital_a_headers,
            json={"decision": "accepted"},
        )
        self.assertEqual(premature.status_code, 409)

        acknowledged = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
            headers=hospital_a_headers,
        )
        self.assertEqual(acknowledged.status_code, 200, acknowledged.text)
        self.assertIsNotNone(acknowledged.json()["delivered_at"])
        accepted = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=hospital_a_headers,
            json={"decision": "accepted"},
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        self.assertEqual(accepted.json()["status"], "accepted")

        overview = self.client.get(
            f"/api/v1/incidents/{incident.id}/coordination",
            headers=dispatch_headers,
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual(overview.json()["hospital_requests"][0]["status"], "accepted")
        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident.id}/coordination",
                headers=self.token_headers(owner),
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident.id}/coordination",
                headers=self.token_headers(other_operator),
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/incidents/{incident.id}/hospital-requests",
                headers=self.token_headers(owner),
                json={"hospital_id": hospital_b.id},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                f"/api/v1/incidents/{incident.id}/coordination",
                headers=hospital_a_headers,
            ).status_code,
            403,
        )

    def test_hospital_selection_requires_acceptance_and_prevents_reassignment(self) -> None:
        hospital_a = self.create_hospital("Hospital A")
        hospital_b = self.create_hospital("Hospital B")
        hospital_user_a = self.create_user("hospital", hospital_id=hospital_a.id)
        hospital_user_b = self.create_user("hospital", hospital_id=hospital_b.id)
        dispatcher = self.create_user("dispatcher")
        incident = self.create_incident()
        with self.session_factory() as db:
            ambulance = Ambulance(vehicle_number="AMB-PHASE8", status="available")
            db.add(ambulance)
            db.commit()
            db.refresh(ambulance)
            ambulance_id = ambulance.id
        dispatch_headers = self.token_headers(dispatcher)
        request_a = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=dispatch_headers,
            json={"hospital_id": hospital_a.id},
        ).json()
        request_b = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=dispatch_headers,
            json={"hospital_id": hospital_b.id},
        ).json()
        assignment = self.client.post(
            f"/api/v1/incidents/{incident.id}/ambulance-assignments",
            headers=dispatch_headers,
            json={"ambulance_id": ambulance_id, "approved_by_user_id": dispatcher.id},
        )
        self.assertEqual(assignment.status_code, 201, assignment.text)

        selection_payload = {
            "hospital_id": hospital_a.id,
            "approved_by_user_id": dispatcher.id,
        }
        self.assertEqual(
            self.client.post(
                f"/api/v1/incidents/{incident.id}/hospital-selection",
                headers=dispatch_headers,
                json=selection_payload,
            ).status_code,
            409,
        )

        for request, user in (
            (request_a, hospital_user_a),
            (request_b, hospital_user_b),
        ):
            headers = self.token_headers(user)
            self.assertEqual(
                self.client.post(
                    f"/api/v1/hospitals/me/requests/{request['id']}/acknowledge",
                    headers=headers,
                ).status_code,
                200,
            )
            self.assertEqual(
                self.client.post(
                    f"/api/v1/hospitals/me/requests/{request['id']}/response",
                    headers=headers,
                    json={"decision": "accepted"},
                ).status_code,
                200,
            )

        selected = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-selection",
            headers=dispatch_headers,
            json=selection_payload,
        )
        self.assertEqual(selected.status_code, 200, selected.text)
        conflicting = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-selection",
            headers=dispatch_headers,
            json={
                "hospital_id": hospital_b.id,
                "approved_by_user_id": dispatcher.id,
            },
        )
        self.assertEqual(conflicting.status_code, 409)

    def test_closing_incident_cancels_open_hospital_requests(self) -> None:
        hospital = self.create_hospital("Hospital")
        hospital_user = self.create_user("hospital", hospital_id=hospital.id)
        dispatcher = self.create_user("dispatcher")
        incident = self.create_incident()
        dispatch_headers = self.token_headers(dispatcher)
        request = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=dispatch_headers,
            json={"hospital_id": hospital.id},
        )
        self.assertEqual(request.status_code, 201, request.text)

        cancelled = self.client.patch(
            f"/api/v1/incidents/{incident.id}/status",
            headers=dispatch_headers,
            json={"status": "cancelled"},
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        incoming = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self.token_headers(hospital_user),
        )
        self.assertEqual(incoming.status_code, 200, incoming.text)
        self.assertEqual(incoming.json()["requests"][0]["status"], "cancelled")
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request.json()['id']}/acknowledge",
                headers=self.token_headers(hospital_user),
            ).status_code,
            409,
        )

    def test_response_requires_reason_or_question_for_rejection_or_clarification(self) -> None:
        hospital = self.create_hospital("Hospital")
        hospital_user = self.create_user("hospital", hospital_id=hospital.id)
        dispatcher = self.create_user("dispatcher")
        incident = self.create_incident()
        created = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=self.token_headers(dispatcher),
            json={"hospital_id": hospital.id},
        )
        self.assertEqual(created.status_code, 201, created.text)
        request_id = created.json()["id"]
        hospital_headers = self.token_headers(hospital_user)
        acknowledged = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
            headers=hospital_headers,
        )
        self.assertEqual(acknowledged.status_code, 200, acknowledged.text)
        invalid_reject = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=hospital_headers,
            json={"decision": "rejected"},
        )
        self.assertEqual(invalid_reject.status_code, 422)
        invalid_question = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=hospital_headers,
            json={"decision": "information_requested"},
        )
        self.assertEqual(invalid_question.status_code, 422)

    def test_hospital_rejection_and_information_request_are_recorded(self) -> None:
        hospital_reject = self.create_hospital("Rejecting Hospital")
        hospital_question = self.create_hospital("Clarifying Hospital")
        reject_user = self.create_user("hospital", hospital_id=hospital_reject.id)
        question_user = self.create_user("hospital", hospital_id=hospital_question.id)
        dispatcher = self.create_user("dispatcher")
        incident = self.create_incident()
        requests = (
            (
                hospital_reject,
                reject_user,
                {
                    "decision": "rejected",
                    "response_reason": "No verified emergency capacity reported.",
                },
                "rejected",
            ),
            (
                hospital_question,
                question_user,
                {
                    "decision": "information_requested",
                    "information_request": "Please confirm the reported victim count.",
                },
                "information_requested",
            ),
        )

        for hospital, user, payload, expected_status in requests:
            created = self.client.post(
                f"/api/v1/incidents/{incident.id}/hospital-requests",
                headers=self.token_headers(dispatcher),
                json={"hospital_id": hospital.id},
            )
            self.assertEqual(created.status_code, 201, created.text)
            request_id = created.json()["id"]
            headers = self.token_headers(user)
            acknowledged = self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
                headers=headers,
            )
            self.assertEqual(acknowledged.status_code, 200, acknowledged.text)
            response = self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/response",
                headers=headers,
                json=payload,
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["status"], expected_status)
            self.assertIsNotNone(response.json()["responded_at"])

        overview = self.client.get(
            f"/api/v1/incidents/{incident.id}/coordination",
            headers=self.token_headers(dispatcher),
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        response_by_hospital = {
            request["hospital_id"]: request for request in overview.json()["hospital_requests"]
        }
        rejected = response_by_hospital[hospital_reject.id]
        clarification = response_by_hospital[hospital_question.id]
        self.assertEqual(
            rejected["response_reason"],
            "No verified emergency capacity reported.",
        )
        self.assertEqual(
            clarification["information_request"],
            "Please confirm the reported victim count.",
        )


class ConnectionManagerAudienceTests(unittest.IsolatedAsyncioTestCase):
    async def test_hospital_events_are_not_broadcast_to_other_hospitals_or_operators(self):
        class FakeSocket:
            def __init__(self):
                self.messages = []

            async def send_json(self, message):
                self.messages.append(message)

        manager = ConnectionManager()
        dispatcher = FakeSocket()
        target_hospital = FakeSocket()
        other_hospital = FakeSocket()
        operator = FakeSocket()
        manager.active = {
            dispatcher: (1, "dispatcher", None),
            target_hospital: (2, "hospital", 10),
            other_hospital: (3, "hospital", 11),
            operator: (4, "operator", None),
        }
        await manager.broadcast(
            {"type": "hospital.request.created", "hospital_id": 10},
            hospital_id=10,
        )
        self.assertEqual(len(dispatcher.messages), 1)
        self.assertEqual(len(target_hospital.messages), 1)
        self.assertEqual(other_hospital.messages, [])
        self.assertEqual(operator.messages, [])

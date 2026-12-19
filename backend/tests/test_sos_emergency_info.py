import asyncio
import os
import unittest
from datetime import UTC, datetime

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
from app.models.hospital import Hospital
from app.models.hospital_application import HospitalApplication
from app.models.hospital_request import HospitalRequest
from app.models.user import User
from app.routers.realtime import ConnectionManager


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class FakeWebSocket:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def accept(self) -> None:
        return None

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)


class SosEmergencyInfoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_jwt_secret = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = "sos-emergency-info-test-secret-key"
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

    def tearDown(self) -> None:
        api_app.dependency_overrides.pop(get_db, None)
        api_app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        if self.previous_jwt_secret is None:
            os.environ.pop("JWT_SECRET", None)
        else:
            os.environ["JWT_SECRET"] = self.previous_jwt_secret
        get_settings.cache_clear()

    def _headers(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user)
        return {"authorization": f"Bearer {token}"}

    def _create_user(
        self,
        role: str,
        *,
        email: str,
        hospital_id: int | None = None,
    ) -> User:
        with self.session_factory() as db:
            user = User(
                full_name=f"Test {role.title()}",
                email=email,
                password_hash=hash_password("StrongPass1!"),
                role=role,
                hospital_id=hospital_id,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user

    def _create_hospital(self, name: str) -> Hospital:
        with self.session_factory() as db:
            hospital = Hospital(
                name=name,
                status="active",
                is_verified=True,
                latitude=12.9716,
                longitude=77.5946,
                emergency_department_status="ready",
                operational_data_updated_at=datetime.now(UTC),
            )
            db.add(hospital)
            db.commit()
            db.refresh(hospital)
            return hospital

    def test_registration_persists_emergency_contact_relationship(self) -> None:
        response = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Asha Victim",
                "phone_number": "+919876543210",
                "email": "asha@example.com",
                "password": "StrongPassword1!",
                "emergency_contact_name": "Rohan Contact",
                "emergency_contact_relationship": "Brother",
                "emergency_contact_phone": "+919876500001",
                "emergency_contact_consent": True,
            },
        )
        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["emergency_contact_relationship"], "Brother")

        with self.session_factory() as db:
            saved = db.scalar(select(User).where(User.email == "asha@example.com"))
            self.assertIsNotNone(saved)
            self.assertEqual(saved.emergency_contact_relationship, "Brother")

    def test_admin_and_assigned_hospital_receive_victim_and_contact_details(self) -> None:
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Vikram User",
                "phone_number": "+919811122233",
                "email": "vikram@example.com",
                "password": "StrongPassword1!",
                "emergency_contact_name": "Meera Contact",
                "emergency_contact_relationship": "Spouse",
                "emergency_contact_phone": "+919844455566",
                "emergency_contact_consent": True,
            },
        )
        self.assertEqual(reg.status_code, 201)

        with self.session_factory() as db:
            victim = db.scalar(select(User).where(User.email == "vikram@example.com"))
            assert victim is not None

        admin = self._create_user("admin", email="admin-sos@example.test")
        hospital_a = self._create_hospital("City Trauma Center")
        hospital_b = self._create_hospital("Other Unassigned Hospital")
        hosp_a_user = self._create_user(
            "hospital",
            email="hosp-a@example.test",
            hospital_id=hospital_a.id,
        )
        hosp_b_user = self._create_user(
            "hospital",
            email="hosp-b@example.test",
            hospital_id=hospital_b.id,
        )

        created = self.client.post(
            "/api/v1/incidents",
            headers=self._headers(victim),
            json={
                "latitude": 12.9716,
                "longitude": 77.5946,
                "detection_source": "manual_report",
                "notes": "Manual SOS",
            },
        )
        self.assertEqual(created.status_code, 201)
        incident_id = created.json()["id"]
        self.assertEqual(created.json()["detection_source"], "manual_report")
        self.assertIsNone(created.json()["reporter"])

        # Operator cannot see reporter payload even on their own incident detail
        op_detail = self.client.get(
            f"/api/v1/incidents/{incident_id}",
            headers=self._headers(victim),
        )
        self.assertEqual(op_detail.status_code, 200)
        self.assertIsNone(op_detail.json()["reporter"])

        # Admin sees full victim and emergency contact details on list & detail
        admin_list = self.client.get(
            "/api/v1/incidents",
            headers=self._headers(admin),
        )
        self.assertEqual(admin_list.status_code, 200)
        reporter = admin_list.json()["items"][0]["reporter"]
        self.assertEqual(reporter["full_name"], "Vikram User")
        self.assertEqual(reporter["phone_number"], "+919811122233")
        self.assertEqual(reporter["email"], "vikram@example.com")
        self.assertEqual(reporter["emergency_contact_name"], "Meera Contact")
        self.assertEqual(reporter["emergency_contact_relationship"], "Spouse")
        self.assertEqual(reporter["emergency_contact_phone"], "+919844455566")

        # Confirm incident and assign Hospital A explicitly
        confirmed = self.client.post(
            f"/api/v1/incidents/{incident_id}/confirm",
            headers=self._headers(victim),
        )
        self.assertEqual(confirmed.status_code, 200)

        with self.session_factory() as db:
            existing_req = db.scalar(
                select(HospitalRequest).where(
                    HospitalRequest.incident_id == incident_id,
                    HospitalRequest.hospital_id == hospital_a.id,
                )
            )
            if existing_req is None:
                req_res = self.client.post(
                    f"/api/v1/incidents/{incident_id}/hospital-requests",
                    headers=self._headers(admin),
                    json={"hospital_id": hospital_a.id},
                )
                self.assertEqual(req_res.status_code, 201)

        # Assigned hospital A receives full victim & emergency contact info
        hosp_a_ops = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self._headers(hosp_a_user),
        )
        self.assertEqual(hosp_a_ops.status_code, 200)
        requests_a = hosp_a_ops.json()["requests"]
        self.assertEqual(len(requests_a), 1)
        hosp_reporter = requests_a[0]["incident"]["reporter"]
        self.assertEqual(hosp_reporter["full_name"], "Vikram User")
        self.assertEqual(hosp_reporter["phone_number"], "+919811122233")
        self.assertEqual(hosp_reporter["email"], "vikram@example.com")
        self.assertEqual(hosp_reporter["emergency_contact_name"], "Meera Contact")
        self.assertEqual(hosp_reporter["emergency_contact_relationship"], "Spouse")
        self.assertEqual(hosp_reporter["emergency_contact_phone"], "+919844455566")

        # Unassigned hospital B cannot see hospital A's request or acknowledge it
        hosp_b_ops = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self._headers(hosp_b_user),
        )
        self.assertEqual(hosp_b_ops.status_code, 200)
        req_id_a = requests_a[0]["id"]
        self.assertFalse(
            any(item["id"] == req_id_a for item in hosp_b_ops.json()["requests"])
        )
        forbidden_ack = self.client.post(
            f"/api/v1/hospitals/me/requests/{req_id_a}/acknowledge",
            headers=self._headers(hosp_b_user),
        )
        self.assertEqual(forbidden_ack.status_code, 404)

    def test_websocket_broadcast_is_scoped_to_assigned_hospital(self) -> None:
        manager = ConnectionManager()
        ws_admin = FakeWebSocket()
        ws_hosp_a = FakeWebSocket()
        ws_hosp_b = FakeWebSocket()
        ws_operator = FakeWebSocket()

        admin_user = User(
            id=1, full_name="Admin", email="a@t.test", password_hash="x", role="admin"
        )
        hosp_a_user = User(
            id=2,
            full_name="Hosp A",
            email="ha@t.test",
            password_hash="x",
            role="hospital",
            hospital_id=10,
        )
        hosp_b_user = User(
            id=3,
            full_name="Hosp B",
            email="hb@t.test",
            password_hash="x",
            role="hospital",
            hospital_id=20,
        )
        op_user = User(
            id=4, full_name="Op", email="op@t.test", password_hash="x", role="operator"
        )

        async def run_broadcast() -> None:
            await manager.connect(ws_admin, admin_user)
            await manager.connect(ws_hosp_a, hosp_a_user)
            await manager.connect(ws_hosp_b, hosp_b_user)
            await manager.connect(ws_operator, op_user)
            await manager.broadcast(
                {"type": "hospital.request.created", "hospital_id": 10},
                hospital_id=10,
            )

        asyncio.run(run_broadcast())
        self.assertEqual(len(ws_admin.messages), 1)
        self.assertEqual(len(ws_hosp_a.messages), 1)
        self.assertEqual(len(ws_hosp_b.messages), 0)
        self.assertEqual(len(ws_operator.messages), 0)

    def test_hospital_application_reject_and_status_filter_with_audit_logs(self) -> None:
        admin = self._create_user("admin", email="admin-review@example.com")
        operator = self._create_user("operator", email="op-review@example.com")

        submit_res = self.client.post(
            "/api/v1/hospitals/applications",
            json={
                "hospital_name": "Pending General Hospital",
                "registration_license_id": "LIC-9988",
                "address": "100 Main St",
                "city": "Chennai",
                "state": "TN",
                "postal_code": "600001",
                "phone": "+919800000001",
                "emergency_department_phone": "+919800000002",
                "administrator_name": "Dr. Review",
                "email": "pending-hosp@example.com",
                "password": "StrongPassword1!",
            },
        )
        self.assertEqual(submit_res.status_code, 202)
        app_id = submit_res.json()["application_id"]

        # Non-admin cannot reject
        forbidden = self.client.post(
            f"/api/v1/hospitals/applications/{app_id}/reject",
            headers=self._headers(operator),
            json={"review_note": "Insufficient documentation"},
        )
        self.assertEqual(forbidden.status_code, 403)

        # Missing/short rejection reason fails validation
        invalid = self.client.post(
            f"/api/v1/hospitals/applications/{app_id}/reject",
            headers=self._headers(admin),
            json={"review_note": "no"},
        )
        self.assertEqual(invalid.status_code, 422)

        # Admin rejects with reason and audit log is recorded
        with self.assertLogs("app.routers.hospitals", level="INFO") as logs:
            rejected = self.client.post(
                f"/api/v1/hospitals/applications/{app_id}/reject",
                headers=self._headers(admin),
                json={"review_note": "License verification failed"},
            )
        self.assertEqual(rejected.status_code, 200)
        body = rejected.json()
        self.assertEqual(body["status"], "rejected")
        self.assertEqual(body["review_note"], "License verification failed")
        self.assertTrue(
            any("AUDIT hospital_application_rejected" in line for line in logs.output)
        )

        # No hospital or hospital user was created
        with self.session_factory() as db:
            self.assertIsNone(
                db.scalar(select(User).where(User.email == "pending-hosp@example.com"))
            )
            self.assertIsNone(
                db.scalar(
                    select(Hospital).where(Hospital.name == "Pending General Hospital")
                )
            )
            saved_app = db.get(HospitalApplication, app_id)
            self.assertIsNotNone(saved_app)
            self.assertIsNone(saved_app.password_hash)

        # Status filter returns only rejected applications
        rejected_list = self.client.get(
            "/api/v1/hospitals/applications?status=rejected",
            headers=self._headers(admin),
        )
        self.assertEqual(rejected_list.status_code, 200)
        self.assertEqual(len(rejected_list.json()), 1)
        self.assertEqual(rejected_list.json()[0]["id"], app_id)

        pending_list = self.client.get(
            "/api/v1/hospitals/applications?status=pending_verification",
            headers=self._headers(admin),
        )
        self.assertEqual(pending_list.status_code, 200)
        self.assertEqual(pending_list.json(), [])

    def test_manual_hospital_request_when_recommendations_empty(self) -> None:
        victim = self._create_user("operator", email="manual-victim@example.com")
        admin = self._create_user("admin", email="manual-admin@example.com")

        # Verified active hospitals with NO recent operational_data_updated_at -> excluded from auto matching
        with self.session_factory() as db:
            hosp_a = Hospital(
                name="Stale Readiness Hospital A",
                status="active",
                is_verified=True,
                latitude=12.9716,
                longitude=77.5946,
                emergency_department_status=None,
                operational_data_updated_at=None,
            )
            hosp_b = Hospital(
                name="Stale Readiness Hospital B",
                status="active",
                is_verified=True,
                latitude=12.9800,
                longitude=77.6000,
                emergency_department_status=None,
                operational_data_updated_at=None,
            )
            db.add_all([hosp_a, hosp_b])
            db.commit()
            db.refresh(hosp_a)
            db.refresh(hosp_b)

        hosp_a_user = self._create_user(
            "hospital", email="manual-ha@example.com", hospital_id=hosp_a.id
        )
        hosp_b_user = self._create_user(
            "hospital", email="manual-hb@example.com", hospital_id=hosp_b.id
        )

        created = self.client.post(
            "/api/v1/incidents",
            headers=self._headers(victim),
            json={
                "latitude": 12.9716,
                "longitude": 77.5946,
                "detection_source": "manual_report",
            },
        )
        self.assertEqual(created.status_code, 201)
        incident_id = created.json()["id"]

        confirm = self.client.post(
            f"/api/v1/incidents/{incident_id}/confirm",
            headers=self._headers(victim),
        )
        self.assertEqual(confirm.status_code, 200)

        # Automatic recommendations are empty
        rec = self.client.get(
            f"/api/v1/incidents/{incident_id}/rescue-recommendations",
            headers=self._headers(admin),
        )
        self.assertEqual(rec.status_code, 200)
        self.assertEqual(rec.json()["hospital_recommendations"], [])

        # Non-admin/non-dispatcher cannot send manual hospital request
        forbidden = self.client.post(
            f"/api/v1/incidents/{incident_id}/hospital-requests",
            headers=self._headers(hosp_a_user),
            json={"hospital_id": hosp_a.id},
        )
        self.assertEqual(forbidden.status_code, 403)

        # Admin manually sends hospital request to Hospital A
        req_res = self.client.post(
            f"/api/v1/incidents/{incident_id}/hospital-requests",
            headers=self._headers(admin),
            json={"hospital_id": hosp_a.id, "request_notes": "Manual assignment"},
        )
        self.assertEqual(req_res.status_code, 201)
        request_id = req_res.json()["id"]

        # Hospital A sees request, acknowledges, and accepts it
        ops_a = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self._headers(hosp_a_user),
        )
        self.assertEqual(ops_a.status_code, 200)
        self.assertEqual(len(ops_a.json()["requests"]), 1)

        ack = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
            headers=self._headers(hosp_a_user),
        )
        self.assertEqual(ack.status_code, 200)

        accepted = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=self._headers(hosp_a_user),
            json={"decision": "accepted"},
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.json()["status"], "accepted")

        # Hospital B cannot see or respond to Hospital A's request
        ops_b = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=self._headers(hosp_b_user),
        )
        self.assertEqual(ops_b.status_code, 200)
        self.assertEqual(ops_b.json()["requests"], [])
        forbidden_resp = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=self._headers(hosp_b_user),
            json={"decision": "rejected", "response_reason": "Not mine"},
        )
        self.assertEqual(forbidden_resp.status_code, 404)

        # Admin coordination view reflects accepted response and timeline event
        coord = self.client.get(
            f"/api/v1/incidents/{incident_id}/coordination",
            headers=self._headers(admin),
        )
        self.assertEqual(coord.status_code, 200)
        self.assertEqual(coord.json()["hospital_requests"][0]["status"], "accepted")
        self.assertTrue(
            any(
                ev["event_type"] == "hospital_request_responded"
                and ev["status"] == "accepted"
                for ev in coord.json()["timeline"]
            )
        )

import unittest
import os
from datetime import UTC, datetime, timedelta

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
from app.models.hospital import Hospital
from app.models.hospital_application import HospitalApplication
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.rescue_assignment import RescueAssignment
from app.models.user import User
from app.routers.realtime import ConnectionManager


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class Phase8HospitalResponseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_demo_mode = os.environ.get("DEMO_MODE_ENABLED")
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
        if self.previous_demo_mode is None:
            os.environ.pop("DEMO_MODE_ENABLED", None)
        else:
            os.environ["DEMO_MODE_ENABLED"] = self.previous_demo_mode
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

    def create_hospital(
        self,
        name: str,
        *,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> Hospital:
        with self.session_factory() as db:
            hospital = Hospital(
                name=name,
                status="active",
                latitude=latitude,
                longitude=longitude,
            )
            db.add(hospital)
            db.commit()
            db.refresh(hospital)
            return hospital

    def create_incident(
        self,
        reporter: User | None = None,
        *,
        notes: str | None = None,
    ) -> Incident:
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
                notes=notes,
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

    def hospital_application_payload(self, **overrides) -> dict:
        payload = {
            "hospital_name": "Northside Hospital",
            "registration_license_id": "LIC-2026-001",
            "address": "10 Main Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "postal_code": "560001",
            "phone": "+14155552670",
            "emergency_department_phone": "+14155552671",
            "administrator_name": "Hospital Administrator",
            "email": "hospital-application@example.com",
            "password": "StrongPass1!",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "facilities": ["Emergency department", "Imaging"],
            "reported_ambulance_count": 2,
            "emergency_department_status": "ready",
        }
        payload.update(overrides)
        return payload

    def test_hospital_application_requires_admin_review_before_login(self) -> None:
        submitted = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(),
        )
        self.assertEqual(submitted.status_code, 202, submitted.text)
        application_id = submitted.json()["application_id"]
        self.assertEqual(submitted.json()["status"], "pending_verification")

        rejected_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "hospital-application@example.com",
                "password": "StrongPass1!",
            },
        )
        self.assertEqual(rejected_login.status_code, 401)

        operator = self.create_user("operator")
        forbidden = self.client.get(
            "/api/v1/hospitals/applications",
            headers=self.token_headers(operator),
        )
        self.assertEqual(forbidden.status_code, 403)

        admin = self.create_user("admin")
        applications = self.client.get(
            "/api/v1/hospitals/applications",
            headers=self.token_headers(admin),
        )
        self.assertEqual(applications.status_code, 200, applications.text)
        self.assertEqual(len(applications.json()), 1)
        self.assertEqual(applications.json()[0]["id"], application_id)
        self.assertEqual(
            applications.json()[0]["hospital_name"],
            "Northside Hospital",
        )
        self.assertEqual(
            applications.json()[0]["administrator_name"],
            "Hospital Administrator",
        )
        self.assertEqual(
            applications.json()[0]["emergency_department_phone"],
            "+14155552671",
        )
        self.assertNotIn("password_hash", applications.json()[0])

        dispatcher = self.create_user("dispatcher")
        dispatcher_headers = self.token_headers(dispatcher)
        self.assertEqual(
            self.client.get(
                "/api/v1/hospitals/applications",
                headers=dispatcher_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/applications/{application_id}/approve",
                headers=dispatcher_headers,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/applications/{application_id}/reject",
                headers=dispatcher_headers,
                json={"review_note": "License could not be verified."},
            ).status_code,
            403,
        )

        approved = self.client.post(
            f"/api/v1/hospitals/applications/{application_id}/approve",
            headers=self.token_headers(admin),
        )
        self.assertEqual(approved.status_code, 201, approved.text)
        self.assertEqual(approved.json()["role"], "hospital")
        self.assertIsNotNone(approved.json()["hospital_id"])
        self.assertTrue(approved.json()["is_active"])

        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "hospital-application@example.com",
                "password": "StrongPass1!",
            },
        )
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"authorization": f"Bearer {login.json()['access_token']}"}
        profile = self.client.get("/api/v1/hospitals/me", headers=headers)
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json()["registration_license_id"], "LIC-2026-001")
        self.assertEqual(profile.json()["name"], "Northside Hospital")
        self.assertFalse(profile.json()["is_verified"])
        self.assertEqual(
            profile.json()["emergency_department_phone"],
            "+14155552671",
        )

        with self.session_factory() as db:
            application = db.get(HospitalApplication, application_id)
            self.assertEqual(application.status, "approved")
            self.assertIsNone(application.password_hash)
            self.assertEqual(application.reviewed_by_user_id, admin.id)
            hospital = db.get(Hospital, approved.json()["hospital_id"])
            self.assertIsNotNone(hospital)
            self.assertEqual(hospital.status, "active")
            self.assertFalse(hospital.is_verified)
            hospital_user = db.scalar(
                select(User).where(User.email == "hospital-application@example.com")
            )
            self.assertIsNotNone(hospital_user)
            self.assertEqual(hospital_user.role, "hospital")
            self.assertEqual(hospital_user.hospital_id, hospital.id)

    def test_hospital_application_accepts_missing_optional_gps(self) -> None:
        payload = self.hospital_application_payload(
            latitude=None,
            longitude=None,
            facilities=[],
            reported_ambulance_count=0,
            emergency_department_status=None,
        )

        response = self.client.post(
            "/api/v1/hospitals/applications",
            json=payload,
        )

        self.assertEqual(response.status_code, 202, response.text)
        with self.session_factory() as db:
            application = db.get(
                HospitalApplication, response.json()["application_id"]
            )
            self.assertIsNotNone(application)
            self.assertIsNone(application.latitude)
            self.assertIsNone(application.longitude)
            self.assertEqual(application.facilities, [])
            self.assertEqual(application.reported_ambulance_count, 0)
            self.assertIsNone(application.emergency_department_status)

    def test_hospital_application_rejects_out_of_range_ambulance_count(self) -> None:
        response = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(reported_ambulance_count=10001),
        )

        self.assertEqual(response.status_code, 422)

    def test_rejected_application_cannot_be_approved_and_hash_is_cleared(self) -> None:
        submitted = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(),
        )
        application_id = submitted.json()["application_id"]
        admin = self.create_user("admin")
        rejected = self.client.post(
            f"/api/v1/hospitals/applications/{application_id}/reject",
            headers=self.token_headers(admin),
            json={"review_note": "License details could not be verified."},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")
        self.assertNotIn("password_hash", rejected.json())

        approved = self.client.post(
            f"/api/v1/hospitals/applications/{application_id}/approve",
            headers=self.token_headers(admin),
        )
        self.assertEqual(approved.status_code, 409)
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "hospital-application@example.com",
                "password": "StrongPass1!",
            },
        )
        self.assertEqual(login.status_code, 401)
        with self.session_factory() as db:
            self.assertIsNone(
                db.scalar(
                    select(User).where(User.email == "hospital-application@example.com")
                )
            )
            self.assertEqual(
                db.scalar(
                    select(Hospital.id).where(
                        Hospital.name == "Northside Hospital"
                    )
                ),
                None,
            )

    def test_hospital_application_validates_coordinates_and_phone_numbers(self) -> None:
        invalid_coordinates = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(longitude=None),
        )
        self.assertEqual(invalid_coordinates.status_code, 422)

        invalid_phone = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(
                email="different@example.com",
                phone="555-123",
            ),
        )
        self.assertEqual(invalid_phone.status_code, 422)

    def test_hospital_application_email_is_unique_and_public_cannot_review(self) -> None:
        submitted = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(),
        )
        self.assertEqual(submitted.status_code, 202, submitted.text)
        duplicate = self.client.post(
            "/api/v1/hospitals/applications",
            json=self.hospital_application_payload(),
        )
        self.assertEqual(duplicate.status_code, 409)

        application_id = submitted.json()["application_id"]
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/applications/{application_id}/approve"
            ).status_code,
            401,
        )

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

    def test_demo_tracking_is_gated_and_hospital_scoped_end_to_end(self) -> None:
        os.environ["DEMO_MODE_ENABLED"] = "true"
        get_settings.cache_clear()
        hospital = self.create_hospital(
            "DEMO ONLY - Test Hospital",
            latitude=12.98,
            longitude=77.60,
        )
        hospital_user = self.create_user("hospital", hospital_id=hospital.id)
        dispatcher = self.create_user("dispatcher")
        incident = self.create_incident(notes="[DEMO ONLY] deterministic tracking test")
        hospital_headers = self.token_headers(hospital_user)

        created_ambulance = self.client.post(
            "/api/v1/hospitals/me/demo-ambulances",
            headers=hospital_headers,
            json={
                "vehicle_number": "DEMO-TEST-01",
                "latitude": 12.98,
                "longitude": 77.60,
            },
        )
        self.assertEqual(created_ambulance.status_code, 201, created_ambulance.text)
        self.assertTrue(created_ambulance.json()["demo_tracking"])

        created_request = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=self.token_headers(dispatcher),
            json={"hospital_id": hospital.id},
        )
        self.assertEqual(created_request.status_code, 201, created_request.text)
        request_id = created_request.json()["id"]
        self.assertTrue(created_request.json()["request_notes"].startswith("[DEMO ONLY]"))
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
                headers=hospital_headers,
            ).status_code,
            200,
        )
        accepted = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/response",
            headers=hospital_headers,
            json={"decision": "accepted"},
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)

        other_hospital = self.create_hospital("Other Hospital")
        unauthorized_user = self.create_user(
            "hospital", hospital_id=other_hospital.id
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/demo-tracking/step",
                headers=self.token_headers(unauthorized_user),
            ).status_code,
            404,
        )

        assignment = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/ambulance",
            headers=hospital_headers,
            json={"ambulance_id": created_ambulance.json()["id"]},
        )
        self.assertEqual(assignment.status_code, 200, assignment.text)
        self.assertTrue(assignment.json()["demo_tracking"])
        self.assertEqual(assignment.json()["assignment_status"], "assigned")

        step = None
        for _ in range(10):
            step = self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/demo-tracking/step",
                headers=hospital_headers,
            )
            self.assertEqual(step.status_code, 200, step.text)
            if step.json()["assignment_status"] == "arrived":
                break
        self.assertIsNotNone(step)
        self.assertEqual(step.json()["assignment_status"], "arrived")
        self.assertTrue(step.json()["demo_tracking"])
        self.assertEqual(step.json()["distance_to_incident_km"], 0)

        final_latitude = step.json()["assigned_ambulance_latitude"]
        final_longitude = step.json()["assigned_ambulance_longitude"]
        repeated = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/demo-tracking/step",
            headers=hospital_headers,
        )
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["assignment_status"], "arrived")
        self.assertEqual(repeated.json()["assigned_ambulance_latitude"], final_latitude)
        self.assertEqual(repeated.json()["assigned_ambulance_longitude"], final_longitude)

        with self.session_factory() as db:
            persisted_assignment = db.scalar(
                select(RescueAssignment).where(
                    RescueAssignment.incident_id == incident.id,
                    RescueAssignment.hospital_id == hospital.id,
                )
            )
            persisted_ambulance = db.get(Ambulance, created_ambulance.json()["id"])
            self.assertEqual(persisted_assignment.status, "arrived")
            self.assertEqual(persisted_ambulance.status, "assigned")
            self.assertEqual(float(persisted_ambulance.latitude), final_latitude)
            self.assertEqual(float(persisted_ambulance.longitude), final_longitude)

    def test_demo_tracking_cannot_be_enabled_by_hospital_user(self) -> None:
        os.environ["DEMO_MODE_ENABLED"] = "false"
        get_settings.cache_clear()
        hospital = self.create_hospital("DEMO ONLY - Disabled Test Hospital")
        hospital_user = self.create_user("hospital", hospital_id=hospital.id)

        response = self.client.post(
            "/api/v1/hospitals/me/demo-ambulances",
            headers=self.token_headers(hospital_user),
            json={
                "vehicle_number": "DEMO-TEST-02",
                "latitude": 12.98,
                "longitude": 77.60,
            },
        )

        self.assertEqual(response.status_code, 409, response.text)
        with self.session_factory() as db:
            self.assertIsNone(
                db.scalar(
                    select(Ambulance.id).where(
                        Ambulance.vehicle_number == "DEMO-TEST-02"
                    )
                )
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

    def test_hospital_cannot_assign_ambulance_with_stale_location(self) -> None:
        hospital = self.create_hospital("Freshness Test Hospital")
        hospital_user = self.create_user("hospital", hospital_id=hospital.id)
        dispatcher = self.create_user("dispatcher")
        incident = self.create_incident()
        with self.session_factory() as db:
            ambulance = Ambulance(
                vehicle_number="AMB-STALE-01",
                hospital_id=hospital.id,
                status="available",
                latitude=12.9716,
                longitude=77.5946,
                location_updated_at=datetime.now(UTC) - timedelta(hours=1),
            )
            db.add(ambulance)
            db.commit()
            db.refresh(ambulance)
            ambulance_id = ambulance.id

        request = self.client.post(
            f"/api/v1/incidents/{incident.id}/hospital-requests",
            headers=self.token_headers(dispatcher),
            json={"hospital_id": hospital.id},
        )
        self.assertEqual(request.status_code, 201, request.text)
        request_id = request.json()["id"]
        hospital_headers = self.token_headers(hospital_user)
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/acknowledge",
                headers=hospital_headers,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/v1/hospitals/me/requests/{request_id}/response",
                headers=hospital_headers,
                json={"decision": "accepted"},
            ).status_code,
            200,
        )
        overview = self.client.get(
            "/api/v1/hospitals/me/requests",
            headers=hospital_headers,
        )
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual(overview.json()["available_ambulances"], [])
        assignment = self.client.post(
            f"/api/v1/hospitals/me/requests/{request_id}/ambulance",
            headers=hospital_headers,
            json={"ambulance_id": ambulance_id},
        )
        self.assertEqual(assignment.status_code, 409, assignment.text)
        with self.session_factory() as db:
            self.assertIsNone(
                db.scalar(
                    select(RescueAssignment).where(
                        RescueAssignment.incident_id == incident.id
                    )
                )
            )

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

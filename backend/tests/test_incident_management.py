import unittest
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.session import Base, get_db
from app.main import api_app, app
from app.models.incident import Incident
from app.core.auth import get_current_user
from app.models.user import User


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class IncidentManagementTests(unittest.TestCase):
    def setUp(self) -> None:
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
        api_app.dependency_overrides[get_current_user] = lambda: User(
            id=1,
            full_name="Test Admin",
            email="admin@example.test",
            password_hash="unused",
            role="admin",
            is_active=True,
        )
        with self.session_factory() as db:
            db.add(
                User(
                    id=1,
                    full_name="Test Admin",
                    email="admin@example.test",
                    password_hash="unused",
                    role="admin",
                    is_active=True,
                )
            )
            db.commit()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        api_app.dependency_overrides.pop(get_db, None)
        api_app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def create_incident(self, **overrides):
        payload = {
            "latitude": 12.9716,
            "longitude": 77.5946,
            "location_description": "MG Road, Bengaluru",
            "accident_type": "vehicle_collision",
            "victim_count": 3,
            "detection_source": "manual_report",
            "severity": "high",
            "notes": "Caller report",
        }
        payload.update(overrides)
        return self.client.post("/api/v1/incidents", json=payload)

    def test_create_list_get_and_update_incident(self) -> None:
        created = self.create_incident()
        self.assertEqual(created.status_code, 201, created.text)
        incident = created.json()
        self.assertEqual(incident["status"], "verification_pending")
        self.assertEqual(incident["verification_status"], "pending")
        self.assertEqual(incident["detection_source"], "manual_report")

        listed = self.client.get(
            "/api/v1/incidents?severity=high&limit=1&offset=0"
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json()["total"], 1)
        self.assertEqual(listed.json()["items"][0]["id"], incident["id"])

        fetched = self.client.get(f"/api/v1/incidents/{incident['id']}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.json()["accident_type"], "vehicle_collision")

        updated = self.client.patch(
            f"/api/v1/incidents/{incident['id']}",
            json={"location_description": "Updated location", "severity": "critical"},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["location_description"], "Updated location")
        self.assertEqual(updated.json()["severity"], "critical")

    def test_incident_coordinates_are_numeric_in_create_get_and_confirm_responses(
        self,
    ) -> None:
        created = self.create_incident(
            latitude=12.41455,
            longitude=78.27971,
        )
        self.assertEqual(created.status_code, 201, created.text)
        incident_id = created.json()["id"]

        responses = [
            (created, 201),
            (self.client.get(f"/api/v1/incidents/{incident_id}"), 200),
            (self.client.post(f"/api/v1/incidents/{incident_id}/confirm"), 200),
        ]
        for response, expected_status in responses:
            self.assertEqual(response.status_code, expected_status, response.text)
            payload = response.json()
            self.assertIsInstance(payload["latitude"], float)
            self.assertIsInstance(payload["longitude"], float)
            self.assertAlmostEqual(payload["latitude"], 12.41455)
            self.assertAlmostEqual(payload["longitude"], 78.27971)

        cleared = self.client.patch(
            f"/api/v1/incidents/{incident_id}",
            json={"latitude": None, "longitude": None},
        )
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertIsNone(cleared.json()["latitude"])
        self.assertIsNone(cleared.json()["longitude"])

    def test_mobile_incident_retry_with_same_request_id_is_idempotent(self) -> None:
        first = self.create_incident(client_request_id="event-172419")
        repeated = self.create_incident(client_request_id="event-172419")

        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(repeated.status_code, 201, repeated.text)
        self.assertEqual(repeated.json()["id"], first.json()["id"])
        listed = self.client.get("/api/v1/incidents")
        self.assertEqual(listed.json()["total"], 1)
        self.assertNotIn("client_request_id", repeated.json())

    def test_invalid_mobile_client_request_id_is_rejected(self) -> None:
        response = self.create_incident(client_request_id="invalid request id")

        self.assertEqual(response.status_code, 422)

    def test_confirm_incident(self) -> None:
        created = self.create_incident()
        incident_id = created.json()["id"]

        confirmed = self.client.post(f"/api/v1/incidents/{incident_id}/confirm")

        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.json()["verification_status"], "confirmed")
        self.assertEqual(confirmed.json()["status"], "verified")
        self.assertIsNotNone(confirmed.json()["verified_at"])

    def test_cancel_false_alarm(self) -> None:
        created = self.create_incident()
        incident_id = created.json()["id"]

        cancelled = self.client.post(f"/api/v1/incidents/{incident_id}/cancel")

        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["verification_status"], "cancelled")
        self.assertEqual(cancelled.json()["status"], "cancelled")
        self.assertIsNotNone(cancelled.json()["cancelled_at"])

    def test_server_deadline_auto_escalates_instead_of_expiring(self) -> None:
        incident_id = self.create_incident().json()["id"]
        early = self.client.post(f"/api/v1/incidents/{incident_id}/expire")
        self.assertEqual(early.status_code, 409)

        with self.session_factory() as db:
            incident = db.get(Incident, incident_id)
            incident.verification_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()

        escalated = self.client.post(f"/api/v1/incidents/{incident_id}/expire")
        self.assertEqual(escalated.status_code, 200)
        self.assertEqual(escalated.json()["verification_status"], "confirmed")
        self.assertEqual(escalated.json()["status"], "verified")
        self.assertIsNotNone(escalated.json()["auto_escalated_at"])
        self.assertIsNone(escalated.json()["verification_expired_at"])

    def test_record_and_retrieve_victim_assessment(self) -> None:
        incident_id = self.create_incident().json()["id"]
        self.assertEqual(
            self.client.post(f"/api/v1/incidents/{incident_id}/confirm").status_code,
            200,
        )
        payload = {
            "total_victim_count": 4,
            "conscious_victim_count": 2,
            "unconscious_victim_count": 1,
            "accident_type": " vehicle_collision ",
            "visible_injuries": "Visible injuries reported",
            "observations": "One victim not yet assessed",
            "priority": "high",
        }

        created = self.client.post(
            f"/api/v1/incidents/{incident_id}/assessments", json=payload
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["total_victim_count"], 4)
        self.assertEqual(created.json()["status"], "completed")

        fetched = self.client.get(
            f"/api/v1/incidents/{incident_id}/assessments"
        )
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(len(fetched.json()), 1)
        incident = self.client.get(f"/api/v1/incidents/{incident_id}").json()
        self.assertEqual(incident["victim_count"], 4)
        self.assertEqual(incident["status"], "assessment_completed")
        self.assertEqual(incident["accident_type"], "vehicle_collision")

    def test_invalid_ids_and_status_transitions_are_rejected(self) -> None:
        self.assertEqual(self.client.get("/api/v1/incidents/0").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/incidents/999999").status_code, 404)

        incident_id = self.create_incident().json()["id"]
        transition = self.client.patch(
            f"/api/v1/incidents/{incident_id}/status",
            json={"status": "rescue_in_progress"},
        )
        self.assertEqual(transition.status_code, 409)

        invalid_status = self.client.patch(
            f"/api/v1/incidents/{incident_id}/status",
            json={"status": "unrecognized"},
        )
        self.assertEqual(invalid_status.status_code, 422)

        confirmed_id = self.create_incident().json()["id"]
        self.client.post(f"/api/v1/incidents/{confirmed_id}/confirm")
        skipped_steps = self.client.patch(
            f"/api/v1/incidents/{confirmed_id}/status",
            json={"status": "rescue_in_progress"},
        )
        self.assertEqual(skipped_steps.status_code, 409)

    def test_invalid_coordinates_and_victim_counts_are_rejected(self) -> None:
        self.assertEqual(self.create_incident(latitude=91).status_code, 422)
        self.assertEqual(self.create_incident(victim_count=-1).status_code, 422)

        incident_id = self.create_incident().json()["id"]
        self.client.post(f"/api/v1/incidents/{incident_id}/confirm")
        invalid_assessment = self.client.post(
            f"/api/v1/incidents/{incident_id}/assessments",
            json={
                "total_victim_count": 2,
                "conscious_victim_count": 2,
                "unconscious_victim_count": 1,
            },
        )
        self.assertEqual(invalid_assessment.status_code, 422)

    def test_assessment_is_not_allowed_before_verification(self) -> None:
        incident_id = self.create_incident().json()["id"]
        response = self.client.post(
            f"/api/v1/incidents/{incident_id}/assessments",
            json={"total_victim_count": 1},
        )
        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()

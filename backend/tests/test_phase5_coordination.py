import unittest
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.session import Base, get_db
from app.main import api_app, app
from app.models.ambulance import Ambulance
from app.models.hospital import Hospital
from app.models.hospital_request import HospitalRequest
from app.models.incident import Incident
from app.models.user import User
from app.core.auth import get_current_user


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class Phase5CoordinationTests(unittest.TestCase):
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
        self.client = TestClient(app)
        self.now = datetime.now(UTC)

        with self.session_factory() as db:
            user = User(
                full_name="Test Dispatcher",
                email="dispatcher@example.test",
                password_hash="not-a-real-password",
                role="dispatcher",
                is_active=True,
            )
            ambulance = Ambulance(
                vehicle_number="AMB-TEST",
                status="available",
                latitude=12.9716,
                longitude=77.5946,
                location_updated_at=self.now,
            )
            hospital = Hospital(
                name="Test Hospital",
                phone="+15550000000",
                latitude=12.9716,
                longitude=77.5946,
                status="active",
                emergency_department_status="ready",
                operational_data_updated_at=self.now,
                facilities=["emergency_department"],
            )
            incident = Incident(
                status="verified",
                verification_status="confirmed",
                latitude=12.9716,
                longitude=77.5946,
                victim_count=1,
                severity="high",
                detection_source="manual_report",
                reported_at=self.now,
            )
            db.add_all([user, ambulance, hospital, incident])
            db.commit()
            self.user_id = user.id
            self.ambulance_id = ambulance.id
            self.hospital_id = hospital.id
            self.incident_id = incident.id

    def tearDown(self) -> None:
        api_app.dependency_overrides.pop(get_db, None)
        api_app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_assign_ambulance_select_hospital_and_update_progress(self) -> None:
        assigned = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/ambulance-assignments",
            json={
                "ambulance_id": self.ambulance_id,
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(assigned.status_code, 201, assigned.text)
        with self.session_factory() as db:
            db.add(
                HospitalRequest(
                    incident_id=self.incident_id,
                    hospital_id=self.hospital_id,
                    status="accepted",
                )
            )
            db.commit()

        selected = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/hospital-selection",
            json={
                "hospital_id": self.hospital_id,
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(selected.status_code, 200, selected.text)

        progress = self.client.patch(
            f"/api/v1/incidents/{self.incident_id}/rescue-progress/{assigned.json()['id']}",
            json={
                "status": "en_route",
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(progress.status_code, 200, progress.text)

        overview = self.client.get(
            f"/api/v1/incidents/{self.incident_id}/coordination"
        )
        self.assertEqual(overview.status_code, 200)
        timeline_types = {event["event_type"] for event in overview.json()["timeline"]}
        self.assertIn("ambulance_assigned", timeline_types)
        self.assertIn("hospital_selected", timeline_types)
        self.assertIn("rescue_status_updated", timeline_types)

    def test_mock_hospital_call_never_requires_real_phone_action(self) -> None:
        call = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/hospital-calls",
            json={
                "hospital_id": self.hospital_id,
                "approved_by_user_id": self.user_id,
                "notes": "Prototype test",
            },
        )
        self.assertEqual(call.status_code, 201, call.text)
        self.assertEqual(call.json()["status"], "initiated")
        self.assertIn("No real call", call.json()["response_notes"])

    def test_incident_cannot_receive_multiple_active_ambulance_assignments(self) -> None:
        with self.session_factory() as db:
            second_ambulance = Ambulance(
                vehicle_number="AMB-SECOND",
                status="available",
                latitude=12.9716,
                longitude=77.5946,
                location_updated_at=self.now,
            )
            db.add(second_ambulance)
            db.commit()
            second_ambulance_id = second_ambulance.id

        first = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/ambulance-assignments",
            json={
                "ambulance_id": self.ambulance_id,
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(first.status_code, 201, first.text)

        second = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/ambulance-assignments",
            json={
                "ambulance_id": second_ambulance_id,
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(second.status_code, 409)

    def test_hospital_call_status_timeline_records_authenticated_actor(self) -> None:
        call = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/hospital-calls",
            json={
                "hospital_id": self.hospital_id,
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(call.status_code, 201, call.text)

        updated = self.client.patch(
            f"/api/v1/incidents/{self.incident_id}/hospital-calls/{call.json()['id']}",
            json={"status": "answered", "response_notes": "Mock response"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)

        overview = self.client.get(
            f"/api/v1/incidents/{self.incident_id}/coordination"
        )
        latest_status_event = next(
            event
            for event in overview.json()["timeline"]
            if event["event_type"] == "hospital_call_status_updated"
        )
        self.assertEqual(latest_status_event["actor_user_id"], self.user_id)

    def test_unconfirmed_incident_cannot_be_coordinated(self) -> None:
        with self.session_factory() as db:
            incident = db.get(Incident, self.incident_id)
            incident.verification_status = "pending"
            incident.status = "verification_pending"
            db.commit()

        response = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/ambulance-assignments",
            json={
                "ambulance_id": self.ambulance_id,
                "approved_by_user_id": self.user_id,
            },
        )
        self.assertEqual(response.status_code, 409)

    def test_client_cannot_attribute_action_to_another_authorized_user(self) -> None:
        with self.session_factory() as db:
            user = User(
                full_name="Other Dispatcher",
                email="other-dispatcher@example.test",
                password_hash="not-a-real-password",
                role="dispatcher",
                is_active=True,
            )
            db.add(user)
            db.commit()
            other_dispatcher_id = user.id

        response = self.client.post(
            f"/api/v1/incidents/{self.incident_id}/ambulance-assignments",
            json={
                "ambulance_id": self.ambulance_id,
                "approved_by_user_id": other_dispatcher_id,
            },
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()

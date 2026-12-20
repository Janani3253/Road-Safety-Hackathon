import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database.session import Base, get_db
from app.main import api_app, app
from app.models.ambulance import Ambulance
from app.models.hospital import Hospital
from app.models.incident import Incident
from app.models.victim_assessment import VictimAssessment
from app.core.auth import get_current_user
from app.core.config import get_settings
from app.models.user import User


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return "INTEGER"


class MatchingApiTests(unittest.TestCase):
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

    def tearDown(self) -> None:
        api_app.dependency_overrides.pop(get_db, None)
        api_app.dependency_overrides.pop(get_current_user, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def add_incident(
        self,
        *,
        status: str = "verified",
        verification_status: str = "confirmed",
        latitude: float | None = 12.9716,
        longitude: float | None = 77.5946,
        notes: str | None = None,
    ) -> int:
        with self.session_factory() as db:
            incident = Incident(
                status=status,
                verification_status=verification_status,
                notes=notes,
                latitude=latitude,
                longitude=longitude,
                victim_count=2,
                severity="high",
                detection_source="manual_report",
                reported_at=self.now,
            )
            db.add(incident)
            db.commit()
            return incident.id

    def add_ambulance(
        self,
        vehicle_number: str,
        *,
        status: str = "available",
        latitude: float | None = 12.9716,
        longitude: float | None = 77.5946,
        location_updated_at: datetime | None = None,
    ) -> int:
        with self.session_factory() as db:
            ambulance = Ambulance(
                vehicle_number=vehicle_number,
                status=status,
                latitude=latitude,
                longitude=longitude,
                location_updated_at=location_updated_at or self.now,
            )
            db.add(ambulance)
            db.commit()
            return ambulance.id

    def add_hospital(
        self,
        name: str,
        *,
        status: str = "active",
        verified: bool = True,
        readiness: str | None = "ready",
        latitude: float | None = 12.9716,
        longitude: float | None = 77.5946,
        facilities: list[str] | None = None,
        operational_data_updated_at: datetime | None = None,
    ) -> int:
        with self.session_factory() as db:
            hospital = Hospital(
                name=name,
                status=status,
                is_verified=verified,
                emergency_department_status=readiness,
                latitude=latitude,
                longitude=longitude,
                facilities=facilities,
                operational_data_updated_at=(
                    self.now
                    if operational_data_updated_at is None
                    else operational_data_updated_at
                ),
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
            return hospital.id

    def add_assessment(self, incident_id: int, facilities: list[str] | None) -> int:
        with self.session_factory() as db:
            assessment = VictimAssessment(
                incident_id=incident_id,
                total_victim_count=2,
                conscious_victim_count=1,
                unconscious_victim_count=1,
                priority="high",
                status="completed",
                assessed_at=self.now,
                required_facilities=facilities,
            )
            db.add(assessment)
            db.commit()
            return assessment.id

    def test_available_ambulances_rank_and_unavailable_are_excluded(self) -> None:
        incident_id = self.add_incident()
        nearest_id = self.add_ambulance("NEAR", location_updated_at=self.now)
        farther_id = self.add_ambulance(
            "FAR",
            latitude=13.05,
            longitude=77.65,
            location_updated_at=self.now - timedelta(minutes=5),
        )
        self.add_ambulance("BUSY", status="busy", location_updated_at=self.now)

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/ambulance-recommendations"
        )

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(
            [item["id"] for item in payload["recommendations"]],
            [nearest_id, farther_id],
        )
        self.assertEqual(len(payload["excluded_candidates"]), 1)
        self.assertEqual(payload["excluded_candidates"][0]["name"], "BUSY")
        self.assertIn("available", payload["excluded_candidates"][0]["reasons"][0])
        self.assertEqual(payload["recommendations"][0]["distance_km"], 0)
        self.assertTrue(payload["recommendations"][0]["reasons"])

    def test_valid_road_travel_time_orders_ambulance_recommendations(self) -> None:
        incident_id = self.add_incident()
        nearer_id = self.add_ambulance("NEARER")
        farther_id = self.add_ambulance(
            "FASTER-ROAD",
            latitude=13.05,
            longitude=77.65,
        )
        with patch(
            "app.services.matching.estimate_route",
            side_effect=[
                {"distance_meters": 1000, "duration_seconds": 600},
                {"distance_meters": 12000, "duration_seconds": 240},
            ],
        ):
            response = self.client.get(
                f"/api/v1/incidents/{incident_id}/ambulance-recommendations"
            )

        self.assertEqual(response.status_code, 200, response.text)
        recommendations = response.json()["recommendations"]
        self.assertEqual(
            [item["id"] for item in recommendations],
            [farther_id, nearer_id],
        )
        self.assertEqual(recommendations[0]["estimated_travel_minutes"], 4)
        self.assertTrue(recommendations[0]["estimated_route_data"])
        self.assertIn("not live ETA", recommendations[0]["reasons"][-1])

    def test_missing_and_stale_ambulance_gps_are_excluded(self) -> None:
        incident_id = self.add_incident()
        missing_id = self.add_ambulance(
            "NO-GPS",
            latitude=None,
            longitude=None,
            location_updated_at=None,
        )
        stale_id = self.add_ambulance(
            "STALE",
            location_updated_at=self.now - timedelta(minutes=30),
        )

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/ambulance-recommendations"
        )

        excluded = response.json()["excluded_candidates"]
        self.assertEqual(response.status_code, 200)
        self.assertEqual({item["id"] for item in excluded}, {missing_id, stale_id})
        self.assertEqual(response.json()["recommendations"], [])

    def test_missing_incident_gps_excludes_matching_candidates(self) -> None:
        incident_id = self.add_incident(latitude=None, longitude=None)
        self.add_ambulance("AMB-1", location_updated_at=self.now)
        self.add_hospital("Hospital 1")

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/rescue-recommendations"
        )

        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["ambulance_recommendations"], [])
        self.assertEqual(result["hospital_recommendations"], [])
        self.assertTrue(result["excluded_ambulances"])
        self.assertTrue(result["excluded_hospitals"])

    def test_hospital_facilities_are_matched_to_latest_assessment(self) -> None:
        incident_id = self.add_incident()
        self.add_assessment(incident_id, ["trauma_center"])
        matching_id = self.add_hospital(
            "Trauma Ready",
            facilities=["emergency_department", "trauma_center"],
        )
        nonmatching_id = self.add_hospital(
            "General Ready",
            facilities=["emergency_department"],
        )

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/hospital-recommendations"
        )

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(
            [item["id"] for item in result["recommendations"]], [matching_id]
        )
        self.assertEqual(result["excluded_candidates"][0]["id"], nonmatching_id)
        self.assertIn(
            "trauma_center",
            result["excluded_candidates"][0]["reasons"][0],
        )
        self.assertIsNotNone(result["assessment_id"])

    def test_assessment_api_accepts_optional_facility_requirements(self) -> None:
        incident_id = self.add_incident()

        response = self.client.post(
            f"/api/v1/incidents/{incident_id}/assessments",
            json={
                "total_victim_count": 2,
                "conscious_victim_count": 1,
                "unconscious_victim_count": 1,
                "required_facilities": [" Trauma_Center "],
            },
        )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["required_facilities"], ["trauma_center"])

    def test_distance_ranks_hospitals_and_limited_status_has_lower_score(self) -> None:
        incident_id = self.add_incident()
        nearby_id = self.add_hospital("Nearby", facilities=[])
        distant_id = self.add_hospital(
            "Distant",
            readiness="limited",
            latitude=13.05,
            longitude=77.65,
            facilities=[],
        )

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/hospital-recommendations"
        )

        recommendations = response.json()["recommendations"]
        self.assertEqual(
            [item["id"] for item in recommendations], [nearby_id, distant_id]
        )
        self.assertGreater(recommendations[0]["score"], recommendations[1]["score"])
        self.assertEqual(recommendations[1]["emergency_department_status"], "limited")

    def test_unverified_hospital_is_excluded_from_automatic_recommendations(self) -> None:
        incident_id = self.add_incident()
        verified_id = self.add_hospital("Verified", verified=True)
        unverified_id = self.add_hospital("Unverified", verified=False)

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/hospital-recommendations"
        )

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(
            [hospital["id"] for hospital in payload["recommendations"]],
            [verified_id],
        )
        excluded = next(
            candidate
            for candidate in payload["excluded_candidates"]
            if candidate["id"] == unverified_id
        )
        self.assertTrue(
            any("not been explicitly verified" in reason for reason in excluded["reasons"])
        )

    def test_missing_assessment_and_unknown_hospital_information_are_explicit(self) -> None:
        incident_id = self.add_incident()
        self.add_hospital("Unknown Readiness", readiness=None)

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/hospital-recommendations"
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIsNone(payload["assessment_id"])
        self.assertEqual(payload["recommendations"], [])
        self.assertTrue(any("No victim assessment" in item for item in payload["warnings"]))
        self.assertIn(
            "unknown",
            payload["excluded_candidates"][0]["reasons"][0].lower(),
        )

    def test_inactive_hospital_and_hospital_missing_gps_are_excluded(self) -> None:
        incident_id = self.add_incident()
        inactive_id = self.add_hospital("Inactive", status="inactive")
        no_gps_id = self.add_hospital(
            "No GPS", latitude=None, longitude=None, facilities=[]
        )

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/hospital-recommendations"
        )

        self.assertEqual(response.status_code, 200)
        excluded = response.json()["excluded_candidates"]
        self.assertEqual({item["id"] for item in excluded}, {inactive_id, no_gps_id})

    def test_stale_hospital_readiness_is_not_recommended(self) -> None:
        incident_id = self.add_incident()
        hospital_id = self.add_hospital(
            "Stale Data",
            operational_data_updated_at=self.now - timedelta(hours=2),
        )

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/hospital-recommendations"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["recommendations"], [])
        self.assertIn(
            "stale",
            response.json()["excluded_candidates"][0]["reasons"][0].lower(),
        )
        self.assertEqual(
            response.json()["excluded_candidates"][0]["id"], hospital_id
        )

    def test_cancelled_and_expired_incidents_are_rejected(self) -> None:
        for status_value, verification_value in (
            ("cancelled", "cancelled"),
            ("cancelled", "expired"),
        ):
            incident_id = self.add_incident(
                status=status_value,
                verification_status=verification_value,
            )
            response = self.client.get(
                f"/api/v1/incidents/{incident_id}/rescue-recommendations"
            )
            self.assertEqual(response.status_code, 409)

    def test_incident_not_found_and_invalid_id_use_standard_errors(self) -> None:
        self.assertEqual(
            self.client.get(
                "/api/v1/incidents/999999/ambulance-recommendations"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                "/api/v1/incidents/0/hospital-recommendations"
            ).status_code,
            422,
        )

    def test_database_errors_use_safe_global_api_handler(self) -> None:
        incident_id = self.add_incident()
        with patch(
            "app.routers.matching.get_ambulance_recommendations",
            side_effect=OperationalError("SELECT", {}, Exception("db detail")),
        ):
            response = self.client.get(
                f"/api/v1/incidents/{incident_id}/ambulance-recommendations"
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database operation unavailable."})

    def test_combined_recommendations_return_both_candidate_types(self) -> None:
        incident_id = self.add_incident()
        self.add_ambulance("AMB-1", location_updated_at=self.now)
        self.add_hospital("Hospital 1", facilities=["emergency_department"])

        response = self.client.get(
            f"/api/v1/incidents/{incident_id}/rescue-recommendations"
        )

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(len(payload["ambulance_recommendations"]), 1)
        self.assertEqual(len(payload["hospital_recommendations"]), 1)
        self.assertIn("does not dispatch", payload["disclaimer"])

    def test_demo_candidates_are_isolated_to_enabled_demo_incidents(self) -> None:
        incident_id = self.add_incident(notes="[DEMO ONLY] matching isolation")
        ambulance_id = self.add_ambulance(
            "DEMO-AMB-ISOLATION",
            location_updated_at=self.now,
        )
        hospital_id = self.add_hospital(
            "DEMO ONLY - Matching Test Hospital",
            facilities=["emergency_department"],
        )
        safe_settings = get_settings().model_copy(update={"demo_mode_enabled": False})
        demo_settings = get_settings().model_copy(update={"demo_mode_enabled": True})

        with patch("app.services.matching.get_settings", return_value=safe_settings):
            disabled = self.client.get(
                f"/api/v1/incidents/{incident_id}/rescue-recommendations"
            )
        self.assertEqual(disabled.status_code, 200, disabled.text)
        self.assertEqual(disabled.json()["ambulance_recommendations"], [])
        self.assertEqual(disabled.json()["hospital_recommendations"], [])
        self.assertTrue(
            any(
                "DEMO ambulances are excluded" in item["reasons"][0]
                for item in disabled.json()["excluded_ambulances"]
                if item["id"] == ambulance_id
            )
        )
        self.assertTrue(
            any(
                "DEMO hospitals are excluded" in item["reasons"][0]
                for item in disabled.json()["excluded_hospitals"]
                if item["id"] == hospital_id
            )
        )

        with patch("app.services.matching.get_settings", return_value=demo_settings):
            enabled = self.client.get(
                f"/api/v1/incidents/{incident_id}/rescue-recommendations"
            )
        self.assertEqual(enabled.status_code, 200, enabled.text)
        self.assertEqual(
            [item["id"] for item in enabled.json()["ambulance_recommendations"]],
            [ambulance_id],
        )
        self.assertEqual(
            [item["id"] for item in enabled.json()["hospital_recommendations"]],
            [hospital_id],
        )


if __name__ == "__main__":
    unittest.main()

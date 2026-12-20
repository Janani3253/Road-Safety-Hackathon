import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import SecretStr

from app.services.google_services import estimate_route, search_nearby_hospitals


class GoogleServiceTests(unittest.TestCase):
    @patch("app.services.google_services.httpx.post")
    @patch("app.services.google_services.get_settings")
    def test_valid_routes_result_is_normalized_as_an_estimate(
        self, get_settings_mock, post_mock
    ) -> None:
        get_settings_mock.return_value = SimpleNamespace(
            google_routes_api_key=SecretStr("test-placeholder"),
            google_maps_api_key=None,
        )
        post_mock.return_value.json.return_value = {
            "routes": [{"distanceMeters": 1500, "duration": "240s"}]
        }

        result = estimate_route(12.0, 77.0, 12.1, 77.1)

        self.assertEqual(result["distance_meters"], 1500)
        self.assertEqual(result["duration_seconds"], 240)
        self.assertTrue(result["estimated"])
        self.assertFalse(result["actual_live_eta"])

    @patch("app.services.google_services.httpx.post")
    @patch("app.services.google_services.get_settings")
    def test_malformed_routes_response_falls_back_without_claiming_eta(
        self, get_settings_mock, post_mock
    ) -> None:
        get_settings_mock.return_value = SimpleNamespace(
            google_routes_api_key=SecretStr("test-placeholder"),
            google_maps_api_key=None,
        )
        post_mock.return_value.json.return_value = {
            "routes": [{"distanceMeters": float("nan"), "duration": "invalid"}]
        }

        self.assertIsNone(estimate_route(12.0, 77.0, 12.1, 77.1))

    @patch("app.services.google_services.httpx.get")
    @patch("app.services.google_services.get_settings")
    def test_places_results_are_discovery_only_and_validate_coordinates(
        self, get_settings_mock, get_mock
    ) -> None:
        get_settings_mock.return_value = SimpleNamespace(
            google_places_api_key=SecretStr("test-placeholder")
        )
        get_mock.return_value.json.return_value = {
            "status": "OK",
            "results": [
                {
                    "name": "Example Hospital",
                    "vicinity": "Example address",
                    "place_id": "test-place",
                    "geometry": {"location": {"lat": -12.0, "lng": 77.0}},
                },
                {
                    "name": "Malformed",
                    "geometry": {"location": {"lat": None, "lng": "unknown"}},
                },
            ],
        }

        results = search_nearby_hospitals(-12.0, 77.0)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["latitude"], -12.0)
        self.assertIsNone(results[0]["phone"])
        self.assertEqual(results[0]["operational_readiness"], "unknown")
        self.assertEqual(results[0]["source"], "google_places_discovery")


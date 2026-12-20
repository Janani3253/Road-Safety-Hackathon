import math
from decimal import Decimal

import httpx

from app.core.config import get_settings


class GoogleServiceUnavailable(Exception):
    pass


def _finite_nonnegative_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    if not math.isfinite(result) or result < 0:
        return None
    return result


def search_nearby_hospitals(
    latitude: Decimal | float,
    longitude: Decimal | float,
) -> list[dict]:
    settings = get_settings()
    key = (
        settings.google_places_api_key.get_secret_value()
        if settings.google_places_api_key is not None
        else None
    )
    if not key:
        raise GoogleServiceUnavailable("Google Places API key is not configured")
    try:
        response = httpx.get(
            "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
            params={
                "key": key,
                "location": f"{latitude},{longitude}",
                "radius": 15000,
                "type": "hospital",
            },
            timeout=8,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleServiceUnavailable("Google Places is unavailable") from exc
    if not isinstance(payload, dict) or payload.get("status") not in {
        "OK",
        "ZERO_RESULTS",
    }:
        raise GoogleServiceUnavailable(
            "Google Places returned an unavailable service status"
        )
    places = payload.get("results", [])
    if not isinstance(places, list):
        raise GoogleServiceUnavailable("Google Places returned invalid results")
    results = []
    for item in places[:20]:
        if not isinstance(item, dict):
            continue
        geometry = item.get("geometry")
        location = geometry.get("location") if isinstance(geometry, dict) else None
        if not isinstance(location, dict):
            continue
        latitude_value = location.get("lat")
        longitude_value = location.get("lng")
        if (
            isinstance(latitude_value, bool)
            or isinstance(longitude_value, bool)
            or not isinstance(latitude_value, (int, float))
            or not isinstance(longitude_value, (int, float))
        ):
            continue
        latitude = float(latitude_value)
        longitude = float(longitude_value)
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            continue
        results.append(
            {
                "name": item.get("name"),
                "address": item.get("vicinity"),
                "latitude": latitude,
                "longitude": longitude,
                "place_id": item.get("place_id"),
                "phone": None,
                "source": "google_places_discovery",
                "operational_readiness": "unknown",
            }
        )
    return results


def estimate_route(
    origin_latitude: Decimal | float,
    origin_longitude: Decimal | float,
    destination_latitude: Decimal | float,
    destination_longitude: Decimal | float,
) -> dict | None:
    settings = get_settings()
    key = (
        settings.google_routes_api_key.get_secret_value()
        if settings.google_routes_api_key is not None
        else (
            settings.google_maps_api_key.get_secret_value()
            if settings.google_maps_api_key is not None
            else None
        )
    )
    if not key:
        return None
    try:
        response = httpx.post(
            "https://routes.googleapis.com/directions/v2:computeRoutes",
            headers={
                "X-Goog-Api-Key": key,
                "X-Goog-FieldMask": "routes.duration,routes.distanceMeters",
                "Content-Type": "application/json",
            },
            json={
                "origin": {
                    "location": {
                        "latLng": {
                            "latitude": float(origin_latitude),
                            "longitude": float(origin_longitude),
                        }
                    }
                },
                "destination": {
                    "location": {
                        "latLng": {
                            "latitude": float(destination_latitude),
                            "longitude": float(destination_longitude),
                        }
                    }
                },
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_AWARE",
            },
            timeout=8,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    routes = payload.get("routes", [])
    if not isinstance(routes, list) or not routes or not isinstance(routes[0], dict):
        return None
    route = routes[0]
    duration = route.get("duration")
    if isinstance(duration, str) and duration.endswith("s"):
        try:
            seconds = float(duration[:-1])
            if not math.isfinite(seconds) or seconds < 0:
                seconds = None
        except ValueError:
            seconds = None
    else:
        seconds = None
    distance_meters = _finite_nonnegative_number(route.get("distanceMeters"))
    if distance_meters is None or seconds is None:
        return None
    return {
        "distance_meters": distance_meters,
        "duration_seconds": seconds,
        "estimated": True,
        "actual_live_eta": False,
    }

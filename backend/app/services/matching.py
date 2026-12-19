import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Protocol, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.demo import (
    DEMO_AMBULANCE_PREFIX,
    DEMO_HOSPITAL_PREFIX,
    DEMO_INCIDENT_MARKER,
)
from app.core.config import get_settings
from app.models.ambulance import Ambulance
from app.models.hospital import Hospital
from app.models.incident import Incident
from app.models.victim_assessment import VictimAssessment
from app.models.user import User
from app.schemas.matching import (
    AmbulanceMatchingResponse,
    AmbulanceRecommendation,
    ExcludedCandidate,
    HospitalMatchingResponse,
    HospitalRecommendation,
    RescueMatchingResponse,
)
from app.services.google_services import estimate_route

DISCLAIMER = (
    "Prototype rule-based recommendations only. Verify current availability "
    "and suitability with an authorized emergency dispatcher; this system "
    "does not dispatch, contact, or book services."
)
MATCHABLE_INCIDENT_STATUSES = {
    "verified",
    "assessment_completed",
    "ambulance_assigned",
    "hospital_assigned",
    "rescue_in_progress",
}


class IncidentNotFound(Exception):
    pass


class IncidentNotEligible(Exception):
    pass


class _RouteAwareCandidate(Protocol):
    estimated_route_data: bool
    estimated_travel_minutes: float | None
    score: float
    distance_km: float
    id: int


_CandidateT = TypeVar("_CandidateT", bound=_RouteAwareCandidate)


def _is_demo_incident(incident: Incident) -> bool:
    return (incident.notes or "").startswith(DEMO_INCIDENT_MARKER)


def _get_match_context(
    db: Session, incident_id: int
) -> tuple[Incident, VictimAssessment | None]:
    incident = db.scalar(select(Incident).where(Incident.id == incident_id))
    if incident is None:
        raise IncidentNotFound
    if (
        incident.verification_status != "confirmed"
        or incident.status not in MATCHABLE_INCIDENT_STATUSES
    ):
        raise IncidentNotEligible(
            "Recommendations require a confirmed, active incident"
        )
    assessment = db.scalar(
        select(VictimAssessment)
        .where(VictimAssessment.incident_id == incident_id)
        .order_by(VictimAssessment.assessed_at.desc(), VictimAssessment.id.desc())
        .limit(1)
    )
    return incident, assessment


def _coordinate(value: Decimal | float | None) -> float | None:
    if value is None:
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _distance_km(
    origin_latitude: float,
    origin_longitude: float,
    destination_latitude: float,
    destination_longitude: float,
) -> float:
    earth_radius_km = 6371.0088
    lat1 = math.radians(origin_latitude)
    lat2 = math.radians(destination_latitude)
    delta_lat = lat2 - lat1
    delta_lon = math.radians(destination_longitude - origin_longitude)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return earth_radius_km * 2 * math.asin(min(1.0, math.sqrt(haversine)))


def _route_metrics(route: object) -> tuple[float, float] | None:
    if not isinstance(route, dict):
        return None
    distance_meters = route.get("distance_meters")
    duration_seconds = route.get("duration_seconds")
    if (
        isinstance(distance_meters, bool)
        or isinstance(duration_seconds, bool)
        or not isinstance(distance_meters, (int, float))
        or not isinstance(duration_seconds, (int, float))
    ):
        return None
    distance_meters = float(distance_meters)
    duration_seconds = float(duration_seconds)
    if (
        not math.isfinite(distance_meters)
        or not math.isfinite(duration_seconds)
        or distance_meters < 0
        or duration_seconds < 0
    ):
        return None
    return distance_meters, duration_seconds


def _recommendation_sort_key(
    item: _RouteAwareCandidate,
) -> tuple[float, float, float, int]:
    return (
        -item.score,
        item.estimated_travel_minutes
        if item.estimated_travel_minutes is not None
        else math.inf,
        item.distance_km,
        item.id,
    )


def _route_time_sort_key(
    item: _RouteAwareCandidate,
) -> tuple[float, float, float, int]:
    return (
        item.estimated_travel_minutes
        if item.estimated_travel_minutes is not None
        else math.inf,
        -item.score,
        item.distance_km,
        item.id,
    )


def _sort_recommendations(
    recommendations: list[_CandidateT],
) -> None:
    all_have_route_time = bool(recommendations) and all(
        item.estimated_route_data and item.estimated_travel_minutes is not None
        for item in recommendations
    )
    if all_have_route_time:
        recommendations.sort(key=_route_time_sort_key)
    else:
        recommendations.sort(key=_recommendation_sort_key)


def _assessment_warning(assessment: VictimAssessment | None) -> str | None:
    if assessment is None:
        return (
            "No victim assessment is recorded; matching uses incident data only "
            "and does not infer clinical needs."
        )
    if not assessment.required_facilities:
        return (
            "The latest victim assessment contains no explicitly reported "
            "facility requirements."
        )
    return None


def _incident_coordinates(incident: Incident) -> tuple[float, float] | None:
    latitude = _coordinate(incident.latitude)
    longitude = _coordinate(incident.longitude)
    if latitude is None or longitude is None:
        return None
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        return None
    return latitude, longitude


def _excluded(
    candidate_id: int, name: str, status: str | None, reasons: list[str]
) -> ExcludedCandidate:
    return ExcludedCandidate(
        id=candidate_id, name=name, status=status, reasons=reasons
    )


def _reported_facilities(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {
        facility.strip().lower()
        for facility in value
        if isinstance(facility, str) and facility.strip()
    }


def _ambulance_candidates(
    db: Session,
    incident: Incident,
    assessment: VictimAssessment | None,
    *,
    limit: int,
    now: datetime,
) -> tuple[list[AmbulanceRecommendation], list[ExcludedCandidate], list[str]]:
    settings = get_settings()
    origin = _incident_coordinates(incident)
    warnings: list[str] = []
    assessment_warning = _assessment_warning(assessment)
    if assessment_warning:
        warnings.append(assessment_warning)
    warnings.append(
        "Ambulance crew, equipment, and patient capacity are not available in "
        "the current data. Any route time is an estimate, not live ambulance ETA."
    )

    recommendations: list[AmbulanceRecommendation] = []
    excluded: list[ExcludedCandidate] = []
    ambulances = db.scalars(select(Ambulance).order_by(Ambulance.id)).all()
    for ambulance in ambulances:
        reasons: list[str] = []
        if ambulance.vehicle_number.startswith(DEMO_AMBULANCE_PREFIX) and not (
            settings.demo_mode_enabled and _is_demo_incident(incident)
        ):
            reasons.append(
                "DEMO ambulances are excluded unless demo mode and a DEMO ONLY "
                "incident are explicitly enabled."
            )
        if ambulance.status != "available":
            reasons.append(
                "Ambulance status is not explicitly 'available'; "
                "unknown statuses are not treated as available."
            )
        if origin is None:
            reasons.append("Incident GPS coordinates are missing or invalid.")

        latitude = _coordinate(ambulance.latitude)
        longitude = _coordinate(ambulance.longitude)
        if latitude is None or longitude is None:
            reasons.append("Ambulance GPS coordinates are missing or invalid.")

        updated_at = ambulance.location_updated_at
        age_minutes: float | None = None
        if updated_at is None:
            reasons.append("Ambulance GPS update time is unknown.")
        else:
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=UTC)
            age = now - updated_at.astimezone(UTC)
            age_minutes = age.total_seconds() / 60
            if age < timedelta(minutes=-2):
                reasons.append("Ambulance GPS timestamp is in the future.")
            elif age > timedelta(
                minutes=settings.ambulance_max_location_age_minutes
            ):
                reasons.append(
                    "Ambulance GPS data is stale "
                    f"(older than {settings.ambulance_max_location_age_minutes} minutes)."
                )
        if reasons:
            excluded.append(
                _excluded(
                    ambulance.id,
                    ambulance.vehicle_number,
                    ambulance.status,
                    reasons,
                )
            )
            continue

        assert origin is not None
        assert latitude is not None and longitude is not None
        assert updated_at is not None and age_minutes is not None
        distance = _distance_km(*origin, latitude, longitude)
        if distance > settings.ambulance_max_distance_km:
            excluded.append(
                _excluded(
                    ambulance.id,
                    ambulance.vehicle_number,
                    ambulance.status,
                    [
                        f"Straight-line distance {distance:.1f} km exceeds the "
                        f"configured {settings.ambulance_max_distance_km:.0f} km range."
                    ],
                )
            )
            continue

        route = estimate_route(*origin, latitude, longitude)
        route_metrics = _route_metrics(route)
        road_distance_km = (
            round(route_metrics[0] / 1000, 2)
            if route_metrics is not None
            else None
        )
        estimated_travel_minutes = (
            round(route_metrics[1] / 60, 1)
            if route_metrics is not None
            else None
        )
        distance_for_score = (
            road_distance_km if road_distance_km is not None else distance
        )
        distance_score = max(
            0.0,
            1 - distance_for_score / settings.ambulance_max_distance_km,
        )
        freshness_score = max(
            0.0,
            min(
                1.0,
                1
                - max(0.0, age_minutes)
                / settings.ambulance_max_location_age_minutes,
            ),
        )
        score = (
            settings.ambulance_availability_weight
            + settings.ambulance_distance_weight * distance_score
            + settings.ambulance_freshness_weight * freshness_score
        )
        recommendations.append(
            AmbulanceRecommendation(
                id=ambulance.id,
                vehicle_number=ambulance.vehicle_number,
                hospital_id=ambulance.hospital_id,
                status=ambulance.status,
                score=round(score, 2),
                distance_km=round(distance, 2),
                location_updated_at=updated_at,
                road_distance_km=road_distance_km,
                estimated_travel_minutes=estimated_travel_minutes,
                estimated_route_data=route_metrics is not None,
                reasons=[
                    "Database status explicitly reports available.",
                    f"Straight-line distance is {distance:.2f} km "
                    f"(configured maximum {settings.ambulance_max_distance_km:.0f} km).",
                    f"Location age is {max(0, age_minutes):.1f} minutes.",
                    *(
                        [
                            f"Estimated road travel time is {estimated_travel_minutes:.1f} minutes; it is not live ETA."
                        ]
                        if estimated_travel_minutes is not None
                        else []
                    ),
                ],
                warnings=(
                    []
                    if route_metrics is not None
                    else [
                        "Road route estimate is unavailable; Haversine distance is used as fallback."
                    ]
                ),
            )
        )

    _sort_recommendations(recommendations)
    return recommendations[:limit], excluded, warnings


def _hospital_candidates(
    db: Session,
    incident: Incident,
    assessment: VictimAssessment | None,
    *,
    limit: int,
    now: datetime,
    use_route_estimates: bool = True,
) -> tuple[list[HospitalRecommendation], list[ExcludedCandidate], list[str]]:
    settings = get_settings()
    origin = _incident_coordinates(incident)
    warnings: list[str] = []
    assessment_warning = _assessment_warning(assessment)
    if assessment_warning:
        warnings.append(assessment_warning)
    warnings.append(
        "Bed capacity, specialist staffing, and live emergency-department "
        "occupancy are not available and were not assumed."
    )
    requirements = (
        _reported_facilities(assessment.required_facilities) if assessment else set()
    )
    recommendations: list[HospitalRecommendation] = []
    excluded: list[ExcludedCandidate] = []
    hospitals = db.scalars(select(Hospital).order_by(Hospital.id)).all()

    for hospital in hospitals:
        reasons: list[str] = []
        if hospital.name.startswith(DEMO_HOSPITAL_PREFIX) and not (
            settings.demo_mode_enabled and _is_demo_incident(incident)
        ):
            reasons.append(
                "DEMO hospitals are excluded unless demo mode and a DEMO ONLY "
                "incident are explicitly enabled."
            )
        if not hospital.is_verified:
            reasons.append("Hospital has not been explicitly verified by an administrator.")
        if db.scalar(
            select(User.id).where(
                User.hospital_id == hospital.id,
                User.role == "hospital",
                User.is_active.is_(True),
            ).limit(1)
        ) is None:
            reasons.append("Hospital has no active hospital operations account.")
        if hospital.status != "active":
            reasons.append("Hospital record is not explicitly active.")
        readiness = hospital.emergency_department_status
        if readiness == "unavailable":
            reasons.append("Emergency department is explicitly marked unavailable.")
        elif readiness not in {"ready", "limited"}:
            reasons.append(
                "Emergency-department readiness is unavailable or not explicitly "
                "ready/limited; unknown is not treated as available."
            )
        operational_updated_at = hospital.operational_data_updated_at
        operational_age_minutes: float | None = None
        if operational_updated_at is None:
            reasons.append("Hospital operational-data update time is unknown.")
        else:
            if operational_updated_at.tzinfo is None:
                operational_updated_at = operational_updated_at.replace(tzinfo=UTC)
            operational_age = now - operational_updated_at.astimezone(UTC)
            operational_age_minutes = operational_age.total_seconds() / 60
            if operational_age < timedelta(minutes=-2):
                reasons.append("Hospital operational-data timestamp is in the future.")
            elif operational_age > timedelta(
                minutes=settings.hospital_data_max_age_minutes
            ):
                reasons.append(
                    "Hospital readiness/facility data is stale "
                    f"(older than {settings.hospital_data_max_age_minutes} minutes)."
                )
        if origin is None:
            reasons.append("Incident GPS coordinates are missing or invalid.")

        latitude = _coordinate(hospital.latitude)
        longitude = _coordinate(hospital.longitude)
        if latitude is None or longitude is None:
            reasons.append("Hospital coordinates are missing or invalid.")

        available_facilities = hospital.facilities
        normalized_facilities = _reported_facilities(available_facilities)
        if available_facilities is not None and not isinstance(
            available_facilities, list
        ):
            available_facilities = None
        if requirements and available_facilities is None:
            reasons.append(
                "Required facility information is unknown for this hospital."
            )
        elif requirements and not requirements.issubset(normalized_facilities):
            missing = sorted(requirements - normalized_facilities)
            reasons.append(
                "Reported facility requirements not listed at this hospital: "
                + ", ".join(missing)
            )

        if reasons:
            excluded.append(
                _excluded(hospital.id, hospital.name, hospital.status, reasons)
            )
            continue

        assert origin is not None
        assert latitude is not None and longitude is not None
        assert readiness is not None
        assert operational_updated_at is not None
        assert operational_age_minutes is not None
        distance = _distance_km(*origin, latitude, longitude)
        if distance > settings.hospital_max_distance_km:
            excluded.append(
                _excluded(
                    hospital.id,
                    hospital.name,
                    hospital.status,
                    [
                        f"Straight-line distance {distance:.1f} km exceeds the "
                        f"configured {settings.hospital_max_distance_km:.0f} km range."
                    ],
                )
            )
            continue

        route = (
            estimate_route(*origin, latitude, longitude)
            if use_route_estimates
            else None
        )
        route_metrics = _route_metrics(route)
        road_distance_km = (
            round(route_metrics[0] / 1000, 2)
            if route_metrics is not None
            else None
        )
        estimated_travel_minutes = (
            round(route_metrics[1] / 60, 1)
            if route_metrics is not None
            else None
        )
        distance_for_score = (
            road_distance_km if road_distance_km is not None else distance
        )
        distance_score = max(
            0.0,
            1 - distance_for_score / settings.hospital_max_distance_km,
        )
        readiness_factor = (1.0 if readiness == "ready" else 0.5) * max(
            0.0,
            min(
                1.0,
                1
                - max(0.0, operational_age_minutes)
                / settings.hospital_data_max_age_minutes,
            ),
        )
        candidate_warnings: list[str] = []
        if route_metrics is None:
            candidate_warnings.append(
                "Road route estimate is unavailable; Haversine distance is used as fallback."
            )
        facility_factor = 0.0
        if available_facilities is None:
            candidate_warnings.append("Hospital facility list is unknown.")
        elif requirements:
            facility_factor = 1.0
            reasons.append(
                "All assessor-reported facility requirements are listed."
            )
        else:
            candidate_warnings.append(
                "No facility requirements were reported; facility suitability "
                "was not scored."
            )
            reasons.append(
                "No explicit facility requirement was reported, so facility "
                "suitability did not affect the score."
            )
        if readiness == "limited":
            candidate_warnings.append(
                "Emergency department is marked limited; verify readiness directly."
            )

        score = (
            settings.hospital_distance_weight * distance_score
            + settings.hospital_readiness_weight * readiness_factor
            + settings.hospital_facility_weight * facility_factor
        )
        recommendations.append(
            HospitalRecommendation(
                id=hospital.id,
                name=hospital.name,
                address=hospital.address,
                status=hospital.status,
                emergency_department_status=readiness,
                operational_data_updated_at=operational_updated_at,
                road_distance_km=road_distance_km,
                estimated_travel_minutes=estimated_travel_minutes,
                estimated_route_data=route_metrics is not None,
                facilities=available_facilities,
                score=round(score, 2),
                distance_km=round(distance, 2),
                reasons=[
                    f"Emergency department is explicitly marked {readiness}.",
                    f"Straight-line distance is {distance:.2f} km "
                    f"(configured maximum {settings.hospital_max_distance_km:.0f} km).",
                    *(
                        [
                            f"Estimated road travel time is {estimated_travel_minutes:.1f} minutes; it is not live ETA."
                        ]
                        if estimated_travel_minutes is not None
                        else []
                    ),
                    *reasons,
                ],
                warnings=candidate_warnings,
            )
        )

    _sort_recommendations(recommendations)
    return recommendations[:limit], excluded, warnings


def get_ambulance_recommendations(
    db: Session, incident_id: int, *, limit: int = 10
) -> AmbulanceMatchingResponse:
    incident, assessment = _get_match_context(db, incident_id)
    recommendations, excluded, warnings = _ambulance_candidates(
        db, incident, assessment, limit=limit, now=datetime.now(UTC)
    )
    return AmbulanceMatchingResponse(
        incident_id=incident.id,
        incident_status=incident.status,
        assessment_id=assessment.id if assessment else None,
        recommendations=recommendations,
        excluded_candidates=excluded,
        warnings=warnings,
        disclaimer=DISCLAIMER,
        generated_at=datetime.now(UTC),
    )


def get_hospital_recommendations(
    db: Session,
    incident_id: int,
    *,
    limit: int = 10,
    use_route_estimates: bool = True,
) -> HospitalMatchingResponse:
    incident, assessment = _get_match_context(db, incident_id)
    recommendations, excluded, warnings = _hospital_candidates(
        db,
        incident,
        assessment,
        limit=limit,
        now=datetime.now(UTC),
        use_route_estimates=use_route_estimates,
    )
    return HospitalMatchingResponse(
        incident_id=incident.id,
        incident_status=incident.status,
        assessment_id=assessment.id if assessment else None,
        recommendations=recommendations,
        excluded_candidates=excluded,
        warnings=warnings,
        disclaimer=DISCLAIMER,
        generated_at=datetime.now(UTC),
    )


def get_rescue_recommendations(
    db: Session, incident_id: int, *, limit: int = 10
) -> RescueMatchingResponse:
    incident, assessment = _get_match_context(db, incident_id)
    now = datetime.now(UTC)
    ambulances, excluded_ambulances, ambulance_warnings = _ambulance_candidates(
        db, incident, assessment, limit=limit, now=now
    )
    hospitals, excluded_hospitals, hospital_warnings = _hospital_candidates(
        db, incident, assessment, limit=limit, now=now
    )
    return RescueMatchingResponse(
        incident_id=incident.id,
        incident_status=incident.status,
        assessment_id=assessment.id if assessment else None,
        ambulance_recommendations=ambulances,
        hospital_recommendations=hospitals,
        excluded_ambulances=excluded_ambulances,
        excluded_hospitals=excluded_hospitals,
        warnings=list(dict.fromkeys([*ambulance_warnings, *hospital_warnings])),
        disclaimer=DISCLAIMER,
        generated_at=datetime.now(UTC),
    )

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import require_roles
from app.models.user import User
from app.services.google_services import (
    GoogleServiceUnavailable,
    search_nearby_hospitals,
)


router = APIRouter(prefix="/maps", tags=["maps"])


@router.get("/nearby-hospitals")
def nearby_hospitals(
    latitude: Decimal = Query(ge=-90, le=90),
    longitude: Decimal = Query(ge=-180, le=180),
    _: User = Depends(require_roles("operator", "dispatcher", "admin")),
) -> dict:
    try:
        hospitals = search_nearby_hospitals(latitude, longitude)
        return {
            "hospitals": hospitals,
            "discovery_only": True,
            "operational_readiness_verified": False,
        }
    except GoogleServiceUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

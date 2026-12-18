import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database.session import get_engine
from app.schemas.status import StatusResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["status"])


@router.get("/status", response_model=StatusResponse, summary="Check API and database")
def get_status() -> StatusResponse:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (ModuleNotFoundError, RuntimeError, SQLAlchemyError) as exc:
        logger.error("Database readiness check failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable. Check the PostgreSQL configuration and service.",
        ) from exc

    return StatusResponse(status="ok", database="connected")


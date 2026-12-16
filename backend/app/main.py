from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.core.config import get_settings


settings = get_settings()

app = FastAPI(
    title="LifeLink AI API",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"detail": "Database service unavailable"},
    )


@app.get("/api/v1/health")
def health():
    return {"status": "healthy"}


app.include_router(auth_router, prefix="/api/v1")

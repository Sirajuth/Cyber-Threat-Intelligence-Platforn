"""Health check and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    version: str


class ReadinessResponse(BaseModel):
    status: str
    database: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness probe - application is running."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.environment,
        version="0.1.0",
    )


@router.get("/ready", response_model=ReadinessResponse)
async def ready(db: AsyncSession = Depends(get_db)) -> ReadinessResponse:
    """Readiness probe - database connectivity is verified."""
    try:
        await db.execute(text("SELECT 1"))
        db_status = "ok"
        overall = "ok"
    except Exception:
        db_status = "unavailable"
        overall = "degraded"

    return ReadinessResponse(status=overall, database=db_status)

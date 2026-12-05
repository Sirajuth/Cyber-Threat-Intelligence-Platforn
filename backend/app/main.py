"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api import (
    articles,
    advisories,
    ai_providers,
    collection_runs,
    health,
    intelligence,
    intelligence_review,
    jobs,
    reports,
    research,
    sources,
)
from app.config import get_settings
from app.db.session import close_db, get_session_factory
from app.logging import configure_logging, get_logger
from app.security.url_validator import URLValidationError

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: configure logging, log startup/shutdown."""
    configure_logging()
    settings = get_settings()
    logger.info(
        "application_startup",
        app_name=settings.app_name,
        environment=settings.environment,
    )
    await _seed_intelligence()
    yield
    logger.info("application_shutdown")
    await close_db()


async def _seed_intelligence() -> None:
    """Seed taxonomy/rules/aliases idempotently (Milestone 3 §28).

    Runs on both backend and worker startup. Tolerates startup races (unique
    constraints + merge-if-absent) and a not-yet-migrated DB, never blocking
    application startup.
    """
    from sqlalchemy.exc import IntegrityError, ProgrammingError
    from app.services.intelligence.seeds import seed_intelligence

    try:
        factory = get_session_factory()
        async with factory() as session:
            result = await seed_intelligence(session)
        logger.info("intelligence_seed_complete", **result)
    except (IntegrityError, ProgrammingError) as exc:
        logger.warning("intelligence_seed_skipped", reason=str(exc)[:200])
    except Exception as exc:  # noqa: BLE001
        logger.warning("intelligence_seed_error", reason=str(exc)[:200])


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        description=(
            "Automated Cyber Threat Intelligence Research & Reporting Platform API. "
            "Collects, classifies, and researches cybersecurity intelligence and "
            "generates professional reports."
        ),
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(health.router)
    app.include_router(sources.router, prefix="/api/v1")
    app.include_router(collection_runs.router, prefix="/api/v1")
    app.include_router(intelligence.router, prefix="/api/v1")
    app.include_router(intelligence_review.router, prefix="/api/v1")
    app.include_router(articles.router, prefix="/api/v1")
    app.include_router(research.router, prefix="/api/v1")
    app.include_router(reports_router_prefix(), prefix="/api/v1")
    app.include_router(jobs.router, prefix="/api/v1")
    app.include_router(advisories_prefix(), prefix="/api/v1")
    app.include_router(ai_providers.router, prefix="/api/v1")

    # Error handlers
    _register_error_handlers(app)

    return app


def reports_router_prefix():
    """Return reports router including both templates and reports sub-routers."""
    from fastapi import APIRouter

    parent = APIRouter()
    parent.include_router(reports.templates_router)
    parent.include_router(reports.reports_router)
    return parent


def advisories_prefix():
    """Return advisory API routers (vulnerabilities, advisories, sync) for Milestone 4."""
    from fastapi import APIRouter

    parent = APIRouter()
    parent.include_router(advisories.vuln_router)
    parent.include_router(advisories.router)
    parent.include_router(advisories.sync_router)
    return parent

def _register_error_handlers(app: FastAPI) -> None:
    """Register global exception handlers with secure error responses."""

    @app.exception_handler(URLValidationError)
    async def url_validation_handler(_: Request, exc: URLValidationError):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": str(exc)},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_handler(_: Request, exc: IntegrityError):
        logger.warning("integrity_constraint_violation", error=str(exc.orig))
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "Resource already exists or violates a constraint."},
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception):
        logger.error(
            "unhandled_exception",
            method=request.method,
            path=request.url.path,
            error=str(exc),
            exc_info=True,
        )
        # Do not leak internal details in production.
        detail = "Internal server error"
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": detail},
        )


app = create_app()

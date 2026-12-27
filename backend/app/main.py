"""RailMind FastAPI Application Entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import (
    agents,
    analytics,
    disruptions,
    health,
    infrastructure,
    network,
    research,
    scenarios,
    simulations,
    stations,
    trains,
)
from app.config import get_settings
from app.core.logging import configure_logging
from app.core.security import RequestContextAndSecurityMiddleware
from app.core.versioning import SafetyInvariantError, StaleStateError
from app.database import session as db_session
from app.services.railmind_service import railmind_service

logger = logging.getLogger("railmind.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    db_session.init_db()
    db = db_session.SessionLocal()
    try:
        railmind_service.ensure_default_simulation(db)
        logger.info("RailMind default corridor simulation initialized.")
    except Exception as exc:
        logger.warning("Deferred simulation seed during startup: %s", exc)
    finally:
        db.close()
    yield
    logger.info("RailMind API shutting down cleanly.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="RailMind API",
        version=__version__,
        description=(
            "Research-Grade Autonomous Railway Intelligence & Digital Twin Platform "
            "(Bhopal-Itarsi-Jabalpur corridor, synthetic research simulation)."
        ),
        lifespan=lifespan,
    )

    # Strict CORS allowlist (never wildcard '*' with credentials)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RequestContextAndSecurityMiddleware,
        rate_limit_per_min=settings.rate_limit_per_min,
    )

    # Structured centralized error envelopes
    @app.exception_handler(HTTPException)
    async def http_exc_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": str(exc.detail),
                    "request_id": getattr(request.state, "request_id", None),
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request payload or query parameters.",
                    "request_id": getattr(request.state, "request_id", None),
                    "details": {"errors": exc.errors()},
                }
            },
        )

    @app.exception_handler(StaleStateError)
    async def stale_exc_handler(request: Request, exc: StaleStateError):
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": "STALE_STATE_VERSION",
                    "message": str(exc),
                    "request_id": getattr(request.state, "request_id", None),
                }
            },
        )

    @app.exception_handler(SafetyInvariantError)
    async def safety_exc_handler(request: Request, exc: SafetyInvariantError):
        return JSONResponse(
            status_code=409,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "request_id": getattr(request.state, "request_id", None),
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exc_handler(request: Request, exc: Exception):
        req_id = getattr(request.state, "request_id", None)
        logger.exception("Unhandled server error [%s]", req_id, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected internal error occurred.",
                    "request_id": req_id,
                }
            },
        )

    prefix = settings.api_prefix
    for r in (
        health.router,
        network.router,
        stations.router,
        trains.router,
        infrastructure.router,
        disruptions.router,
        simulations.router,
        agents.router,
        scenarios.router,
        research.router,
        analytics.router,
    ):
        app.include_router(r, prefix=prefix)

    @app.get("/")
    def root():
        return {
            "service": "RailMind API",
            "version": __version__,
            "docs": "/docs",
            "health": f"{prefix}/health",
            "disclaimer": "Synthetic research simulator — not a live railway control system.",
        }

    return app


app = create_app()

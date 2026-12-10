"""FastAPI application factory and core health/metadata endpoints."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.database import init_db
from app.core.exceptions import register_exception_handlers
from app.core.logging import RequestContextMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database schema on startup in development/test environments."""
    settings = get_settings()
    if settings.app_env in {"development", "test"}:
        await init_db()
    yield


def create_app() -> FastAPI:
    """Create and configure the RetailOS FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="RetailOS Enterprise Retail Management & Business Intelligence Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    @app.get("/health", tags=["system"])
    async def health() -> dict:
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": __version__,
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @app.get("/ready", tags=["system"])
    async def ready() -> dict:
        return {"status": "ready", "environment": settings.app_env}

    @app.get(f"{settings.api_v1_prefix}/system/info", tags=["system"])
    async def system_info() -> dict:
        return {
            "name": settings.app_name,
            "version": __version__,
            "environment": settings.app_env,
            "api_prefix": settings.api_v1_prefix,
        }

    return app


app = create_app()

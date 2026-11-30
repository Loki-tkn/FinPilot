"""FastAPI entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import settings, validate_production_settings
from app.core.errors import register_error_handlers
from app.db.seed import ensure_seed_data
from app.db.session import SessionLocal

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("finpilot")


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_production_settings(settings)
    if settings.seed_on_startup:
        try:
            with SessionLocal() as db:
                ensure_seed_data(db)
            logger.info("Reference and demo data ready.")
        except Exception as exc:  # noqa: BLE001 - keep the API reachable for diagnostics
            logger.warning(
                "Could not seed database (%s). Run 'alembic upgrade head' and check DATABASE_URL.",
                exc,
            )
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="FinPilot – AI personal finance & smart purchasing assistant API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_error_handlers(app)
app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "finpilot-api", "environment": settings.environment}


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {"service": "FinPilot API", "docs": "/docs", "health": "/health"}

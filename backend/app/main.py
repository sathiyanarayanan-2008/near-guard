"""NearGuard AI FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api import analyses, intelligence, system, vision
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models.entities import User

limiter = Limiter(key_func=get_remote_address, default_limits=["180/minute"])


def _ensure_default_reviewer() -> None:
    """Create a default local reviewer account if no users exist yet."""
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            db.add(
                User(
                    username="reviewer",
                    full_name="Road Safety Reviewer",
                    role="reviewer",
                    password_hash=hash_password("nearguard-demo-2027"),
                    is_active=True,
                )
            )
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    _ensure_default_reviewer()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="NearGuard AI API",
        description=(
            "Proactive Near-Miss Detection and Road Safety Intelligence — "
            "IIT Madras Road Safety Hackathon 2027 (Team Hackers). "
            "Advisory road safety research prototype."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(Exception)
    async def safe_unhandled_exception(_: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {type(exc).__name__}"},
        )

    app.include_router(system.router)
    app.include_router(vision.router)
    app.include_router(analyses.router)
    app.include_router(intelligence.router)
    return app


app = create_app()

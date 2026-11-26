from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from psycopg import OperationalError

from app.config import Settings, load_settings
from app.db import create_pool, ensure_schema_and_seed
from app.routes import auth, slots


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Application factory creating a configured FastAPI instance."""
    settings = settings_override or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        pool = create_pool(settings)
        app.state.pool = pool
        if settings.auto_migrate:
            ensure_schema_and_seed(pool)
        try:
            yield
        finally:
            pool.close()

    app = FastAPI(
        title="Mini Smart Parking Management System API",
        version="1.0.0",
        description="REST API for user authentication and concurrency-safe parking slot reservations.",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["Health"])
    def healthcheck(request: Request) -> dict[str, str]:
        try:
            with request.app.state.pool.connection() as conn:
                conn.execute("SELECT 1").fetchone()
        except OperationalError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable",
            ) from exc
        return {"status": "ok", "database": "connected", "env": settings.app_env}

    app.include_router(auth.router)
    app.include_router(slots.router)
    return app


app = create_app()

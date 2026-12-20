"""Backend entry point — FastAPI app factory."""
from .core.config import settings
from .api import register_routes

def create_app():
    """Create and configure the FastAPI application."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    # Create all database tables on startup so Render works without Alembic
    # (backend/alembic has no env.py, so migrations cannot be used).
    from app.core.database import Base, engine
    import os
    if os.environ.get("AUTO_CREATE_TABLES", "true").lower() != "false":
        Base.metadata.create_all(engine)

    app = FastAPI(
        title="Merge Empire API",
        version="0.1.0",
        description="Backend for Merge Empire Idle Tycoon + Merge + Multiplayer",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    # CORS — restrict in prod, permissive in dev
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Global exception handler (must be before routes)
    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc):
        from fastapi.responses import JSONResponse
        import traceback
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_server_error",
                "message": "An unexpected error occurred. Please try again later.",
                "correlation_id": getattr(request.state, "correlation_id", None),
            },
        )

    # Health endpoint (before static files mount)
    @app.get("/health", tags=["monitoring"], summary="Health check")
    async def health():
        return {"status": "ok", "service": "merge-empire-backend"}

    # Register all API routes under /api
    register_routes(app)

    # Serve static files from the frontend directory (catch-all for SPA)
    from fastapi.staticfiles import StaticFiles
    import os
    frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
    if os.path.exists(frontend_dir):
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

    return app

"""API routes — all endpoints are defined here."""
from fastapi import APIRouter
from .auth import router as auth_router
from .game_state import router as game_state_router
from .building import router as building_router
from .upgrade import router as upgrade_router
from .achievement import router as achievement_router
from .mission import router as mission_router
from .friend import router as friend_router
from .leaderboard import router as leaderboard_router

def register_routes(app):
    """Register all API routers with the FastAPI app under /api prefix."""
    api_router = APIRouter(prefix="/api")

    api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
    api_router.include_router(game_state_router, prefix="/game_state", tags=["game"])
    api_router.include_router(building_router, prefix="/building", tags=["building"])
    api_router.include_router(upgrade_router, prefix="/upgrade", tags=["upgrade"])
    api_router.include_router(achievement_router, prefix="/achievement", tags=["achievement"])
    api_router.include_router(mission_router, prefix="/mission", tags=["mission"])
    api_router.include_router(friend_router, prefix="/friend", tags=["friend"])
    api_router.include_router(leaderboard_router, prefix="/leaderboard", tags=["leaderboard"])

    app.include_router(api_router)

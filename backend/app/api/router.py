from fastapi import APIRouter

from app.api.routes import arena, health

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(arena.router)

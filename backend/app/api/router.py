from fastapi import APIRouter

from app.api.routes import arena, cases, health, lab

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(arena.router)
api_router.include_router(cases.router)
api_router.include_router(lab.router)

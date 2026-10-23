from fastapi import APIRouter

from app.api.routes import account, arena, auth, cases, health, lab, progress

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(account.router)
api_router.include_router(progress.router)
api_router.include_router(arena.router)
api_router.include_router(cases.router)
api_router.include_router(lab.router)

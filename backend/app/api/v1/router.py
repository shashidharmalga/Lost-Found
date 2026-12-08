from fastapi import APIRouter

from app.api.v1 import (
    admin_ai,
    auth,
    claims,
    dashboard,
    health,
    matches,
    media,
    notifications,
    organizations,
    public,
    recoveries,
    reports,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(public.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(reports.router)
api_router.include_router(media.router)
api_router.include_router(matches.router)
api_router.include_router(claims.router)
api_router.include_router(recoveries.router)
api_router.include_router(notifications.router)
api_router.include_router(dashboard.router)
api_router.include_router(admin_ai.router)

import redis
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.ai.runtime import model_registry, resolve_torch_device
from app.core.config import get_settings
from app.db.session import check_database_health

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
def health_overview():
    return {"status": "ok", "service": get_settings().APP_NAME}


@router.get("/database")
def health_database():
    ok = check_database_health()
    if not ok:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"status": "unhealthy", "database": "unreachable"})
    return {"status": "ok", "database": "connected"}


@router.get("/redis")
def health_redis():
    settings = get_settings()
    try:
        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        client.ping()
        return {"status": "ok", "redis": "connected"}
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unhealthy", "redis": str(exc)},
        )


@router.get("/ai")
def health_ai():
    settings = get_settings()
    device, device_info = resolve_torch_device(settings.AI_DEVICE)
    registry_status = model_registry.get_status()
    return {
        "status": "ok",
        "detected_device": device,
        "device_info": device_info,
        "registry": registry_status,
    }

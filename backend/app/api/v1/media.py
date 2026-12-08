import mimetypes

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.core.security import verify_storage_signature
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/media", tags=["Media"])


@router.get("/signed")
def serve_signed_local_media(
    key: str = Query(...),
    exp: int = Query(...),
    sig: str = Query(...),
):
    if not verify_storage_signature(key, exp, sig):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Signed media URL is invalid or expired")

    storage = get_storage_service()
    data = storage.read_bytes(key)
    mime_type, _ = mimetypes.guess_type(key)
    return Response(
        content=data,
        media_type=mime_type or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=300"},
    )

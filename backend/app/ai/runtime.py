import logging
import os
import threading
from typing import Any

import torch

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def resolve_torch_device(preferred: str = "auto") -> tuple[str, dict[str, Any]]:
    """Verify actual PyTorch CUDA availability before selecting GPU; fall back safely to CPU."""
    info: dict[str, Any] = {
        "preferred": preferred,
        "cuda_available": False,
        "device": "cpu",
        "device_name": "CPU",
        "torch_version": torch.__version__,
    }
    if preferred == "cpu":
        return "cpu", info

    try:
        if torch.cuda.is_available():
            # Verify actual CUDA kernel execution on device 0
            _ = torch.zeros(1, device="cuda")
            name = torch.cuda.get_device_name(0)
            vram_mb = round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024))
            info.update(
                {
                    "cuda_available": True,
                    "device": "cuda",
                    "device_name": name,
                    "vram_mb": vram_mb,
                }
            )
            return "cuda", info
    except Exception as exc:
        logger.warning(
            "CUDA reported available or requested but failed runtime verification; falling back to CPU",
            extra={"extra_data": {"error": str(exc)}},
        )
        info["cuda_error"] = str(exc)

    if preferred == "cuda":
        logger.warning("AI_DEVICE=cuda requested but CUDA is unavailable; using CPU fallback")
    return "cpu", info


class ModelRegistry:
    """Thread-safe singleton holding pretrained AI models loaded once per worker process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._initialized = False
        self.device: str = "cpu"
        self.device_info: dict[str, Any] = {}
        self.clip_service: Any = None
        self.yolo_service: Any = None
        self.text_service: Any = None
        self.caption_service: Any = None
        self.load_errors: dict[str, str] = {}

    def initialize(self, *, fail_fast: bool = False) -> None:
        with self._lock:
            if self._initialized:
                return
            settings = get_settings()
            os.makedirs(settings.MODEL_CACHE_DIR, exist_ok=True)
            os.environ.setdefault("HF_HOME", settings.MODEL_CACHE_DIR)
            os.environ.setdefault("TORCH_HOME", settings.MODEL_CACHE_DIR)

            self.device, self.device_info = resolve_torch_device(settings.AI_DEVICE)
            logger.info("Initializing AI ModelRegistry", extra={"extra_data": self.device_info})

            from app.ai.text.embedding_service import TextEmbeddingService
            from app.ai.vision.clip_service import CLIPService
            from app.ai.vision.yolo_service import YOLOService

            try:
                self.clip_service = CLIPService(
                    model_name=settings.CLIP_MODEL,
                    model_version=settings.CLIP_MODEL_VERSION,
                    device=self.device,
                    cache_dir=settings.MODEL_CACHE_DIR,
                )
            except Exception as exc:
                self.load_errors["clip"] = str(exc)
                logger.exception("Failed to initialize CLIP model")
                if fail_fast:
                    raise

            try:
                self.text_service = TextEmbeddingService(
                    model_name=settings.TEXT_EMBEDDING_MODEL,
                    model_version=settings.TEXT_EMBEDDING_MODEL_VERSION,
                    device=self.device,
                    cache_dir=settings.MODEL_CACHE_DIR,
                )
            except Exception as exc:
                self.load_errors["text"] = str(exc)
                logger.exception("Failed to initialize SentenceTransformer model")
                if fail_fast:
                    raise

            try:
                self.yolo_service = YOLOService(
                    model_name=settings.YOLO_MODEL,
                    confidence_threshold=settings.YOLO_CONFIDENCE_THRESHOLD,
                    device=self.device,
                    cache_dir=settings.MODEL_CACHE_DIR,
                )
            except Exception as exc:
                self.load_errors["yolo"] = str(exc)
                logger.warning("YOLO model failed to initialize; CLIP + text matching remain active", extra={"extra_data": {"error": str(exc)}})

            if settings.ENABLE_IMAGE_CAPTIONING:
                try:
                    from app.ai.vision.caption_service import CaptionService

                    self.caption_service = CaptionService(
                        model_name=settings.CAPTION_MODEL,
                        device=self.device,
                        cache_dir=settings.MODEL_CACHE_DIR,
                    )
                except Exception as exc:
                    self.load_errors["caption"] = str(exc)
                    logger.warning("Optional captioning model unavailable", extra={"extra_data": {"error": str(exc)}})

            self._initialized = True

    def get_status(self) -> dict[str, Any]:
        settings = get_settings()
        return {
            "initialized": self._initialized,
            "device": self.device,
            "device_info": self.device_info,
            "models": {
                "clip": {
                    "model_name": settings.CLIP_MODEL,
                    "version": settings.CLIP_MODEL_VERSION,
                    "loaded": self.clip_service is not None,
                    "error": self.load_errors.get("clip"),
                },
                "text_embedding": {
                    "model_name": settings.TEXT_EMBEDDING_MODEL,
                    "version": settings.TEXT_EMBEDDING_MODEL_VERSION,
                    "loaded": self.text_service is not None,
                    "error": self.load_errors.get("text"),
                },
                "yolo": {
                    "model_name": settings.YOLO_MODEL,
                    "loaded": self.yolo_service is not None,
                    "error": self.load_errors.get("yolo"),
                },
                "caption": {
                    "enabled": settings.ENABLE_IMAGE_CAPTIONING,
                    "model_name": settings.CAPTION_MODEL,
                    "loaded": self.caption_service is not None,
                    "error": self.load_errors.get("caption"),
                },
            },
        }


model_registry = ModelRegistry()

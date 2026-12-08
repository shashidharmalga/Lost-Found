import io
import logging
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from ultralytics import YOLO

logger = logging.getLogger(__name__)


class YOLOService:
    """Pretrained Ultralytics YOLO object detector for broad object metadata."""

    def __init__(self, *, model_name: str, confidence_threshold: float, device: str, cache_dir: str) -> None:
        self.model_name = model_name
        self.confidence_threshold = confidence_threshold
        self.device = device
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        model_ref = model_name if Path(model_name).is_absolute() else str(cache_path / model_name)
        self.model = YOLO(model_ref)
        logger.info("Loaded YOLO model", extra={"extra_data": {"model": model_name, "device": device}})

    def detect_objects(self, raw_bytes: bytes) -> dict[str, Any]:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            rgb_img = ImageOps.exif_transpose(img).convert("RGB")
            results = self.model.predict(
                source=rgb_img,
                conf=self.confidence_threshold,
                device=0 if self.device == "cuda" else "cpu",
                verbose=False,
            )

        detections: list[dict[str, Any]] = []
        detected_classes: list[str] = []
        seen_classes: set[str] = set()

        if results:
            res = results[0]
            names = res.names or {}
            boxes = res.boxes
            if boxes is not None:
                for box in boxes:
                    cls_idx = int(box.cls[0].item())
                    conf = round(float(box.conf[0].item()), 4)
                    label = str(names.get(cls_idx, f"class_{cls_idx}"))
                    xyxy = [round(float(v), 1) for v in box.xyxy[0].tolist()]
                    detections.append({"label": label, "confidence": conf, "bbox": xyxy})
                    if label not in seen_classes:
                        seen_classes.add(label)
                        detected_classes.append(label)

        return {
            "model": self.model_name,
            "has_detections": len(detections) > 0,
            "detected_classes": detected_classes,
            "detections": detections[:15],
        }

import io
import logging

import torch
from PIL import Image, ImageOps
from transformers import BlipForConditionalGeneration, BlipProcessor

logger = logging.getLogger(__name__)


class CaptionService:
    """Optional Hugging Face BLIP captioning service (disabled by default for 4GB VRAM)."""

    def __init__(self, *, model_name: str, device: str, cache_dir: str) -> None:
        self.model_name = model_name
        self.device = device
        self.processor = BlipProcessor.from_pretrained(model_name, cache_dir=cache_dir)
        dtype = torch.float16 if device == "cuda" else torch.float32
        self.model = BlipForConditionalGeneration.from_pretrained(
            model_name, torch_dtype=dtype, cache_dir=cache_dir
        ).to(device)
        self.model.eval()
        logger.info("Loaded optional captioning model", extra={"extra_data": {"model": model_name}})

    def generate_caption(self, raw_bytes: bytes) -> str | None:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                rgb = ImageOps.exif_transpose(img).convert("RGB")
            inputs = self.processor(images=rgb, return_tensors="pt").to(self.device)
            with torch.no_grad():
                out = self.model.generate(**inputs, max_new_tokens=30)
            return self.processor.decode(out[0], skip_special_tokens=True).strip() or None
        except Exception as exc:
            logger.warning("Optional caption generation failed", extra={"extra_data": {"error": str(exc)}})
            return None

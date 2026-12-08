import io
import logging

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageOps
from transformers import CLIPModel, CLIPProcessor

logger = logging.getLogger(__name__)


class InvalidVisualContentError(ValueError):
    """Raised when an image is unreadable or contains no usable visual signal."""


class CLIPService:
    """Visual embedding extraction using pretrained CLIP."""

    def __init__(self, *, model_name: str, model_version: str, device: str, cache_dir: str) -> None:
        self.model_name = model_name
        self.model_version = model_version
        self.device = device
        self.processor = CLIPProcessor.from_pretrained(model_name, cache_dir=cache_dir)
        self.model = CLIPModel.from_pretrained(model_name, cache_dir=cache_dir).to(device)
        self.model.eval()
        logger.info("Loaded CLIP model", extra={"extra_data": {"model": model_name, "device": device}})

    @staticmethod
    def _load_and_validate_image(raw_bytes: bytes) -> Image.Image:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            width, height = img.size
            if width < 16 or height < 16:
                raise InvalidVisualContentError("Image resolution is too small for visual feature extraction")
            arr = np.asarray(img, dtype=np.float32)
            if float(arr.std()) < 1.5:
                raise InvalidVisualContentError("Image is blank or uniform with no usable visual content")
            return img.copy()

    def embed_image_bytes(self, raw_bytes: bytes) -> list[float]:
        image = self._load_and_validate_image(raw_bytes)
        inputs = self.processor(images=image, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with torch.no_grad():
            features = self.model.get_image_features(**inputs)
            if not isinstance(features, torch.Tensor):
                # transformers >= 5.x returns BaseModelOutputWithPooling with pooler_output [batch, 512]
                if getattr(features, "pooler_output", None) is not None:
                    features = features.pooler_output
                elif getattr(features, "image_embeds", None) is not None:
                    features = features.image_embeds
                else:
                    features = features[0]
            normalized = F.normalize(features, p=2, dim=-1)
        vector = normalized[0].detach().cpu().numpy().astype(np.float32).tolist()
        return [float(x) for x in vector]

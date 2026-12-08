import logging
import re

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class TextEmbeddingService:
    """Semantic text embeddings using pretrained Sentence Transformers."""

    WHITESPACE_RE = re.compile(r"\s+")

    def __init__(self, *, model_name: str, model_version: str, device: str, cache_dir: str) -> None:
        self.model_name = model_name
        self.model_version = model_version
        self.device = device
        self.model = SentenceTransformer(model_name, device=device, cache_folder=cache_dir)
        logger.info("Loaded SentenceTransformer model", extra={"extra_data": {"model": model_name, "device": device}})

    @classmethod
    def build_public_text(
        cls,
        *,
        item_name: str,
        category: str,
        description: str,
        brand: str | None = None,
        color: str | None = None,
    ) -> str:
        """Build public-safe semantic input text (strictly excluding private verification attributes)."""
        parts = [f"Item: {item_name}", f"Category: {category}"]
        if brand:
            parts.append(f"Brand: {brand}")
        if color:
            parts.append(f"Color: {color}")
        if description:
            parts.append(f"Description: {description}")
        return cls.WHITESPACE_RE.sub(" ", " | ".join(parts)).strip()

    def embed_text(self, text: str) -> list[float]:
        cleaned = self.WHITESPACE_RE.sub(" ", text).strip()
        if not cleaned:
            raise ValueError("Cannot generate text embedding from empty input")
        vec = self.model.encode(cleaned, normalize_embeddings=True, convert_to_numpy=True)
        return [float(x) for x in np.asarray(vec, dtype=np.float32).tolist()]

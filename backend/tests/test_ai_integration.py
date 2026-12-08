import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.ai.matching.similarity import cosine_similarity
from app.ai.runtime import model_registry, resolve_torch_device
from app.ai.text.embedding_service import TextEmbeddingService
from app.ai.vision.clip_service import InvalidVisualContentError


def _make_sample_wallet_image(color: tuple[int, int, int], badge_color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (224, 224), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 60, 184, 164], fill=color, outline=(20, 20, 20), width=3)
    draw.ellipse([98, 98, 126, 126], fill=badge_color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.ai_integration
def test_real_models_initialization_and_inference():
    device, info = resolve_torch_device("auto")
    assert device in ("cuda", "cpu")
    assert "torch_version" in info

    model_registry.initialize(fail_fast=True)
    status = model_registry.get_status()
    assert status["initialized"] is True
    assert status["models"]["clip"]["loaded"] is True
    assert status["models"]["text_embedding"]["loaded"] is True
    assert status["models"]["yolo"]["loaded"] is True

    # 1. CLIP real embedding extraction
    wallet_img = _make_sample_wallet_image((25, 25, 28), (195, 200, 210))
    vec_a = model_registry.clip_service.embed_image_bytes(wallet_img)
    assert len(vec_a) == 512
    assert abs(float(np.linalg.norm(vec_a)) - 1.0) < 1e-3

    # Similar dark wallet vs distinct bright red backpack
    similar_wallet = _make_sample_wallet_image((30, 30, 35), (200, 205, 215))
    vec_b = model_registry.clip_service.embed_image_bytes(similar_wallet)
    sim_same = cosine_similarity(vec_a, vec_b)
    assert sim_same > 0.85

    # 2. Blank image rejected cleanly
    blank = io.BytesIO()
    Image.new("RGB", (128, 128), (255, 255, 255)).save(blank, format="PNG")
    with pytest.raises(InvalidVisualContentError):
        model_registry.clip_service.embed_image_bytes(blank.getvalue())

    # 3. YOLO executes cleanly even when synthetic shape yields 0 COCO detections
    yolo_out = model_registry.yolo_service.detect_objects(wallet_img)
    assert "detected_classes" in yolo_out
    assert isinstance(yolo_out["has_detections"], bool)

    # 4. Sentence-Transformer semantic similarity (prompt example!)
    lost_text = TextEmbeddingService.build_public_text(
        item_name="Black leather wallet",
        category="Wallet",
        description="Black leather wallet with a small silver logo.",
    )
    found_text = TextEmbeddingService.build_public_text(
        item_name="Dark leather purse",
        category="Purse",
        description="Dark black leather purse containing cards and a metallic logo.",
    )
    unrelated_text = TextEmbeddingService.build_public_text(
        item_name="Red mountain bicycle",
        category="Other",
        description="Large red aluminum mountain bicycle with scratched handlebars.",
    )

    emb_lost = model_registry.text_service.embed_text(lost_text)
    emb_found = model_registry.text_service.embed_text(found_text)
    emb_unrelated = model_registry.text_service.embed_text(unrelated_text)

    assert len(emb_lost) == 384
    assert cosine_similarity(emb_lost, emb_found) > cosine_similarity(emb_lost, emb_unrelated)
    assert cosine_similarity(emb_lost, emb_found) > 0.65

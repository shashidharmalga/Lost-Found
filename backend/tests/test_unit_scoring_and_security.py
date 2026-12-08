import io

import numpy as np
from PIL import Image

from app.ai.matching.scoring import compute_weighted_match_score, score_category, score_dates
from app.ai.matching.similarity import cosine_similarity, max_pairwise_image_similarity_score
from app.ai.runtime import resolve_torch_device
from app.core.exceptions import AppError
from app.services.location_service import DefaultLocationProvider
from app.services.storage_service import LocalStorageAdapter, validate_and_sanitize_image


def test_weighted_match_score_calculation():
    from datetime import UTC, datetime

    now = datetime.now(UTC)
    result = compute_weighted_match_score(
        image_score=90.0,
        text_score=80.0,
        location_score=100.0,
        location_reason="Nearby reported location",
        lost_category="Wallet",
        found_category="Wallet",
        lost_dt=now,
        found_dt=now,
    )
    # 0.40*90 + 0.25*80 + 0.15*100 + 0.10*100 + 0.10*100 = 36 + 20 + 15 + 10 + 10 = 91.0
    assert result.final_score == 91.0
    assert result.confidence_tier.value == "STRONG"
    assert "Similar visual appearance" in result.reasons
    assert "Same item category" in result.reasons


def test_category_group_compatibility():
    score, reason = score_category("Wallet", "Purse")
    assert score == 60.0
    assert reason == "Compatible item category"


def test_date_chronology_guard():
    from datetime import UTC, datetime, timedelta

    t0 = datetime.now(UTC)
    score, _ = score_dates(t0, t0 - timedelta(days=5), 90)
    assert score == 0.0


def test_cosine_and_pairwise_image_similarity():
    v1 = [1.0, 0.0, 0.0]
    v2 = [0.0, 1.0, 0.0]
    assert cosine_similarity(v1, v1) > 0.99
    assert abs(cosine_similarity(v1, v2)) < 1e-6
    assert max_pairwise_image_similarity_score([v1], [v2, v1]) == 100.0


def test_zone_and_location_scoring():
    provider = DefaultLocationProvider()
    predefined = [
        {"name": "Main Library - Ground Floor", "zone": "Library"},
        {"name": "Main Library - 2nd Floor Study Area", "zone": "Library"},
        {"name": "Sports & Recreation Center", "zone": "Athletics"},
    ]
    score, reason = provider.score_compatibility(
        loc_a="Main Library - Ground Floor",
        loc_b="Main Library - 2nd Floor Study Area",
        predefined_locations=predefined,
    )
    assert score == 85.0
    assert reason == "Same venue zone (Library)"

    near_same, _ = provider.is_nearest_location(
        user_location="Main Library - Ground Floor",
        report_location="Main Library - 2nd Floor Study Area",
        predefined_locations=predefined,
    )
    near_far, _ = provider.is_nearest_location(
        user_location="Main Library - Ground Floor",
        report_location="Sports & Recreation Center",
        predefined_locations=predefined,
    )
    assert near_same is True
    assert near_far is False


def test_storage_path_traversal_and_magic_bytes(tmp_path):
    adapter = LocalStorageAdapter(str(tmp_path), "/api/v1")
    try:
        adapter.put_bytes("../../etc/passwd", b"evil", "text/plain")
        assert False, "Expected path traversal error"
    except AppError as exc:
        assert exc.code in ("invalid_storage_key", "path_traversal")

    try:
        validate_and_sanitize_image(b"not-an-image-payload", "fake.jpg", 5 * 1024 * 1024)
        assert False, "Expected invalid_image_type"
    except AppError as exc:
        assert exc.code == "invalid_image_type"

    # Valid JPEG re-encoded cleanly
    arr = np.random.randint(0, 255, (64, 64, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG")
    sanitized, mime, ext = validate_and_sanitize_image(buf.getvalue(), "photo.jpg", 5 * 1024 * 1024)
    assert mime == "image/jpeg"
    assert ext == "jpg"
    assert len(sanitized) > 100


def test_cpu_fallback_device_selection():
    device, info = resolve_torch_device("cpu")
    assert device == "cpu"
    assert info["device"] == "cpu"


def test_map_reverse_geocoding_and_public_endpoint(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services import location_service

    class FakeMapProvider:
        def reverse_geocode(self, lat: float, lon: float):
            return {
                "location_name": "Indiranagar, Bengaluru",
                "display_name": "Indiranagar, Bengaluru, Karnataka, India",
                "city": "Bengaluru",
                "osm_url": f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}",
            }

        def search_places(self, query: str, limit: int = 5):
            return [{"location_name": "Indiranagar, Bengaluru", "display_name": "Indiranagar, Bengaluru"}]

    monkeypatch.setattr(location_service, "get_map_geocoding_provider", lambda: FakeMapProvider())
    import app.api.v1.public as public_api

    monkeypatch.setattr(public_api, "get_map_geocoding_provider", lambda: FakeMapProvider())

    with TestClient(app) as tc:
        rev = tc.get("/api/v1/public/location/reverse?lat=12.9716&lon=77.5946")
        assert rev.status_code == 200
        assert rev.json()["location_name"] == "Indiranagar, Bengaluru"

        srch = tc.get("/api/v1/public/location/search?q=Indiranagar")
        assert srch.status_code == 200
        assert len(srch.json()["results"]) == 1

    # Also test token containment scoring for map-detected area names
    loc_prov = DefaultLocationProvider()
    near, score = loc_prov.is_nearest_location(
        user_location="Indiranagar, Bengaluru",
        report_location="Indiranagar 100 Feet Road, Bengaluru",
    )
    assert near is True
    assert score >= 70.0

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.config import get_settings
from app.models.enums import ConfidenceTier

CATEGORY_GROUPS: dict[str, str] = {
    "wallet": "personal_carry",
    "purse": "personal_carry",
    "cardholder": "personal_carry",
    "bag": "bags",
    "backpack": "bags",
    "handbag": "bags",
    "luggage": "bags",
    "suitcase": "bags",
    "phone": "electronics",
    "smartphone": "electronics",
    "mobile": "electronics",
    "laptop": "electronics",
    "tablet": "electronics",
    "headphones": "audio",
    "earbuds": "audio",
    "airpods": "audio",
    "keys": "keys_access",
    "keychain": "keys_access",
    "id card": "documents",
    "passport": "documents",
    "badge": "documents",
    "glasses": "eyewear",
    "sunglasses": "eyewear",
    "watch": "jewelry_watch",
    "smartwatch": "jewelry_watch",
    "jewelry": "jewelry_watch",
}


@dataclass(frozen=True)
class MatchScoreResult:
    image_score: float
    text_score: float
    location_score: float
    category_score: float
    date_score: float
    final_score: float
    confidence_tier: ConfidenceTier
    reasons: list[str]
    has_image_comparison: bool


def score_category(cat_a: str, cat_b: str) -> tuple[float, str | None]:
    na = cat_a.strip().lower()
    nb = cat_b.strip().lower()
    if na == nb:
        return 100.0, "Same item category"
    ga = CATEGORY_GROUPS.get(na)
    gb = CATEGORY_GROUPS.get(nb)
    if ga and gb and ga == gb:
        return 60.0, "Compatible item category"
    return 0.0, None


def score_dates(lost_dt: datetime, found_dt: datetime, max_window_days: int) -> tuple[float, str | None]:
    # Allow 24h tolerance for approximate user-reported timestamps
    if found_dt < lost_dt - timedelta(hours=24):
        return 0.0, None
    delta_days = abs((found_dt - lost_dt).total_seconds()) / 86400.0
    if delta_days <= 1.0:
        return 100.0, "Compatible report dates (within 24 hours)"
    if delta_days <= 7.0:
        return round(90.0 - (delta_days - 1.0) * 3.0, 2), "Compatible report dates (within 1 week)"
    if delta_days <= max_window_days:
        ratio = max(0.0, 1.0 - (delta_days / max(1, max_window_days)))
        return round(20.0 + ratio * 52.0, 2), "Compatible report dates"
    return 0.0, None


def compute_weighted_match_score(
    *,
    image_score: float | None,
    text_score: float,
    location_score: float,
    location_reason: str | None,
    lost_category: str,
    found_category: str,
    lost_dt: datetime,
    found_dt: datetime,
) -> MatchScoreResult:
    settings = get_settings()
    cat_score, cat_reason = score_category(lost_category, found_category)
    date_score, date_reason = score_dates(lost_dt, found_dt, settings.CANDIDATE_TIME_WINDOW_DAYS)

    effective_image = image_score if image_score is not None else 0.0
    if image_score is not None:
        final = (
            effective_image * settings.WEIGHT_IMAGE_SIMILARITY
            + text_score * settings.WEIGHT_TEXT_SIMILARITY
            + location_score * settings.WEIGHT_LOCATION_COMPATIBILITY
            + cat_score * settings.WEIGHT_CATEGORY_COMPATIBILITY
            + date_score * settings.WEIGHT_DATE_COMPATIBILITY
        )
    else:
        # When either report lacks valid photographs, re-normalize remaining weights proportionally
        non_image_weight = 1.0 - settings.WEIGHT_IMAGE_SIMILARITY
        final = (
            (
                text_score * settings.WEIGHT_TEXT_SIMILARITY
                + location_score * settings.WEIGHT_LOCATION_COMPATIBILITY
                + cat_score * settings.WEIGHT_CATEGORY_COMPATIBILITY
                + date_score * settings.WEIGHT_DATE_COMPATIBILITY
            )
            / non_image_weight
            if non_image_weight > 0
            else 0.0
        )

    final_score = round(max(0.0, min(100.0, final)), 2)
    if final_score >= settings.THRESHOLD_STRONG_MATCH:
        tier = ConfidenceTier.STRONG
    elif final_score >= settings.THRESHOLD_POSSIBLE_MATCH:
        tier = ConfidenceTier.POSSIBLE
    else:
        tier = ConfidenceTier.WEAK

    reasons: list[str] = []
    if image_score is not None and image_score >= 65.0:
        reasons.append("Similar visual appearance")
    elif image_score is None:
        reasons.append("Matched using text and metadata (one or both reports lack processed photos)")
    if text_score >= 60.0:
        reasons.append("Similar item descriptions")
    if cat_reason:
        reasons.append(cat_reason)
    if location_reason:
        reasons.append(location_reason)
    if date_reason:
        reasons.append(date_reason)

    return MatchScoreResult(
        image_score=round(effective_image, 2),
        text_score=round(text_score, 2),
        location_score=round(location_score, 2),
        category_score=round(cat_score, 2),
        date_score=round(date_score, 2),
        final_score=final_score,
        confidence_tier=tier,
        reasons=reasons,
        has_image_comparison=image_score is not None,
    )

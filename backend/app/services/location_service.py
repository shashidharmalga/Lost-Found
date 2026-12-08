import logging
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class LocationProvider(ABC):
    """Configurable location compatibility provider interface."""

    @abstractmethod
    def score_compatibility(
        self,
        *,
        loc_a: str,
        loc_b: str,
        predefined_locations: list[dict[str, Any]] | None = None,
    ) -> tuple[float, str | None]:
        ...


class DefaultLocationProvider(LocationProvider):
    """Deterministic location compatibility using venue zones and normalized token overlap."""

    TOKEN_RE = re.compile(r"[a-z0-9]+")
    STOP_TOKENS = {"the", "and", "of", "in", "at", "near", "floor", "area", "road", "street", "block"}

    @staticmethod
    def _find_zone(location: str, predefined_locations: list[dict[str, Any]] | None) -> str | None:
        if not predefined_locations:
            return None
        loc_norm = location.strip().lower()
        for entry in predefined_locations:
            name = str(entry.get("name", "")).strip().lower()
            zone = entry.get("zone")
            if name and zone and (name == loc_norm or name in loc_norm or loc_norm in name):
                return str(zone).strip().lower()
        return None

    def score_compatibility(
        self,
        *,
        loc_a: str,
        loc_b: str,
        predefined_locations: list[dict[str, Any]] | None = None,
    ) -> tuple[float, str | None]:
        na = loc_a.strip().lower()
        nb = loc_b.strip().lower()
        if not na or not nb:
            return 30.0, None
        if na == nb:
            return 100.0, "Same reported location"

        zone_a = self._find_zone(na, predefined_locations)
        zone_b = self._find_zone(nb, predefined_locations)
        if zone_a and zone_b and zone_a == zone_b:
            return 85.0, f"Same venue zone ({zone_a.title()})"

        tokens_a = {t for t in self.TOKEN_RE.findall(na) if t not in self.STOP_TOKENS}
        tokens_b = {t for t in self.TOKEN_RE.findall(nb) if t not in self.STOP_TOKENS}
        if not tokens_a or not tokens_b:
            tokens_a = set(self.TOKEN_RE.findall(na))
            tokens_b = set(self.TOKEN_RE.findall(nb))

        overlap = len(tokens_a & tokens_b)
        union = len(tokens_a | tokens_b)
        min_len = min(len(tokens_a), len(tokens_b))
        containment = overlap / min_len if min_len else 0.0
        jaccard = overlap / union if union else 0.0

        if overlap > 0:
            # High score when one location shares core area/neighborhood tokens with the other
            combined = max(jaccard, containment * 0.85)
            score = round(min(95.0, 40.0 + combined * 55.0), 2)
            return score, "Nearby or overlapping reported location"
        return 20.0, None

    def is_nearest_location(
        self,
        *,
        user_location: str,
        report_location: str,
        predefined_locations: list[dict[str, Any]] | None = None,
    ) -> tuple[bool, float]:
        score, _ = self.score_compatibility(
            loc_a=user_location,
            loc_b=report_location,
            predefined_locations=predefined_locations,
        )
        return score >= 55.0, score


class MapGeocodingProvider(ABC):
    @abstractmethod
    def reverse_geocode(self, lat: float, lon: float) -> dict[str, Any]:
        ...

    @abstractmethod
    def search_places(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        ...


class NominatimMapProvider(MapGeocodingProvider):
    """Free OpenStreetMap Nominatim geocoding adapter behind a configurable provider."""

    def __init__(self, base_url: str, user_agent: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"User-Agent": user_agent, "Accept": "application/json"}

    @staticmethod
    def _format_short_location(addr: dict[str, Any], display_name: str) -> str:
        primary = (
            addr.get("amenity")
            or addr.get("building")
            or addr.get("neighbourhood")
            or addr.get("suburb")
            or addr.get("quarter")
            or addr.get("road")
        )
        city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state_district")
        parts = [p for p in (primary, city) if p]
        if parts:
            return ", ".join(dict.fromkeys(parts))
        return ", ".join([s.strip() for s in display_name.split(",")[:2] if s.strip()]) or "Detected Location"

    def reverse_geocode(self, lat: float, lon: float) -> dict[str, Any]:
        with httpx.Client(timeout=8.0, headers=self.headers) as client:
            resp = client.get(
                f"{self.base_url}/reverse",
                params={"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 16, "addressdetails": 1},
            )
            resp.raise_for_status()
            data = resp.json()

        display_name = str(data.get("display_name", ""))
        addr = data.get("address") or {}
        short_name = self._format_short_location(addr, display_name)
        city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state")
        return {
            "location_name": short_name,
            "display_name": display_name or short_name,
            "city": city,
            "osm_url": f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}",
        }

    def search_places(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        with httpx.Client(timeout=8.0, headers=self.headers) as client:
            resp = client.get(
                f"{self.base_url}/search",
                params={"format": "jsonv2", "q": query, "limit": limit, "addressdetails": 1},
            )
            resp.raise_for_status()
            rows = resp.json()

        results: list[dict[str, Any]] = []
        for row in rows:
            display = str(row.get("display_name", ""))
            addr = row.get("address") or {}
            short_name = self._format_short_location(addr, display)
            results.append(
                {
                    "location_name": short_name,
                    "display_name": display,
                }
            )
        return results


def get_location_provider() -> DefaultLocationProvider:
    return DefaultLocationProvider()


def get_map_geocoding_provider() -> MapGeocodingProvider:
    settings = get_settings()
    return NominatimMapProvider(settings.MAP_GEOCODER_URL, settings.MAP_GEOCODER_USER_AGENT)

"""OpenStreetMap Overpass API client and Hong Kong commercial POI normalizer."""

from __future__ import annotations

import json
import urllib.parse
from collections import Counter
from datetime import date
from typing import Any

from hk_spatial_scraper.models import HttpClient

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
HONG_KONG_AREA_ID = 3600913110

OSM_KINDS: dict[str, str] = {
    "leisure=fitness_centre": "Gym",
    "amenity=pharmacy": "Pharmacy and health/beauty retail",
    **{
        f"shop={v}": "Pharmacy and health/beauty retail"
        for v in ("chemist", "cosmetics", "perfumery", "herbalist", "nutrition_supplements", "health_food", "medical_supply")
    },
    **{f"shop={v}": "Beauty and personal care" for v in ("beauty", "hairdresser", "massage")},
    "amenity=spa": "Beauty and personal care",
    "leisure=spa": "Beauty and personal care",
    **{
        f"shop={v}": "Lifestyle, snack and convenience"
        for v in ("convenience", "variety_store", "confectionery", "gift", "houseware")
    },
    "shop=supermarket": "Supermarket",
    "amenity=cafe": "Beverage shop",
    **{f"shop={v}": "Beverage shop" for v in ("beverages", "coffee", "tea", "bubble_tea")},
    **{f"amenity={v}": "Restaurant" for v in ("restaurant", "fast_food", "food_court")},
    "amenity=bar": "Bar",
    "amenity=pub": "Bar",
}

OSM_COLS = [
    "osm_id", "category", "kind", "name", "name_en", "name_zh", "brand", "branches",
    "house_number", "street", "building", "unit", "level", "lat", "lon", "phone",
    "website", "opening_hours", "cuisine", "openrice_id", "edited", "collected",
]


def build_overpass_query(area_id: int = HONG_KONG_AREA_ID, timeout: int = 180) -> str:
    """Build an Overpass QL query covering all commercial categories inside Hong Kong."""
    by_key: dict[str, list[str]] = {}
    for kind in OSM_KINDS:
        k, v = kind.split("=", 1)
        by_key.setdefault(k, []).append(v)
    wanted = "\n".join(f'  nwr(area.hk)["{k}"~"^({"|".join(vs)})$"];' for k, vs in by_key.items())
    return f"[out:json][timeout:{timeout}];\narea({area_id})->.hk;\n(\n{wanted}\n);\nout center meta;"


def kind_of(tags: dict[str, str]) -> str | None:
    """Return the first matching OSM tag key=value from `OSM_KINDS`, or None."""
    return next((k for k in OSM_KINDS if tags.get(k.split("=")[0]) == k.split("=")[1]), None)


def parse_overpass_elements(
    elements: list[dict[str, Any]],
    collected: str | None = None,
    strip_contributor_meta: bool = True,
) -> list[dict[str, Any]]:
    """Normalize Overpass elements into flat POI dicts with chain branch counts."""
    today = collected or date.today().isoformat()
    rows: list[dict[str, Any]] = []
    for elem in elements:
        if strip_contributor_meta:
            for meta_key in ("user", "uid", "changeset"):
                elem.pop(meta_key, None)
        tags = elem.get("tags") or {}
        kind = kind_of(tags)
        if not kind:
            continue
        where = elem if "lat" in elem else elem.get("center", {})
        rows.append({
            "osm_id": f"{elem['type']}/{elem['id']}",
            "category": OSM_KINDS[kind],
            "kind": kind,
            "name": tags.get("name", ""),
            "name_en": tags.get("name:en", ""),
            "name_zh": tags.get("name:zh") or tags.get("name:zh-Hant", ""),
            "brand": tags.get("brand", ""),
            "house_number": tags.get("addr:housenumber", ""),
            "street": tags.get("addr:street", ""),
            "building": tags.get("addr:housename", ""),
            "unit": tags.get("addr:unit", ""),
            "level": tags.get("level:ref") or tags.get("level", ""),
            "lat": where.get("lat", ""),
            "lon": where.get("lon", ""),
            "phone": tags.get("phone") or tags.get("contact:phone", ""),
            "website": tags.get("website") or tags.get("contact:website", ""),
            "opening_hours": tags.get("opening_hours", ""),
            "cuisine": tags.get("cuisine", ""),
            "openrice_id": tags.get("ref:openrice", ""),
            "edited": (elem.get("timestamp") or "")[:10],
            "collected": today,
        })

    chain_counts = Counter((r["brand"] or r["name"]) for r in rows if (r["brand"] or r["name"]))
    for r in rows:
        r["branches"] = chain_counts.get(r["brand"] or r["name"], "")
    rows.sort(key=lambda r: (r["category"], r["brand"] or r["name"], r["osm_id"]))
    return rows


class OverpassClient:
    """Client for querying OpenStreetMap Overpass for Hong Kong POIs."""

    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient()

    def fetch_elements(self, area_id: int = HONG_KONG_AREA_ID) -> list[dict[str, Any]]:
        body = urllib.parse.urlencode({"data": build_overpass_query(area_id)}).encode("utf-8")
        raw = self.http.request(OVERPASS_URL, data=body)
        return json.loads(raw)["elements"]

    def fetch_rows(self, area_id: int = HONG_KONG_AREA_ID, collected: str | None = None) -> list[dict[str, Any]]:
        return parse_overpass_elements(self.fetch_elements(area_id), collected=collected)

"""Hong Kong CSDI (Common Spatial Data Infrastructure) portal GeoJSON client and parser."""

from __future__ import annotations

import json
import urllib.parse
from datetime import date
from typing import Any

from hk_spatial_scraper.models import HttpClient

CSDI_API = "https://portal.csdi.gov.hk/csdi-webpage/file-api"

CSDI_LISTS: dict[str, tuple[str, str]] = {
    "restaurant_licences": ("fehd_rcd_1630036390312_58893", "FEHD_RL"),
    "food_licences": ("fehd_rcd_1630036111498_75446", "FEHD_FL"),
    "liquor_licences": ("fehd_rcd_1695972959083_79626", "FEHD_LL"),
    "trade_licences": ("fehd_rcd_1630036520303_61763", "FEHD_TL"),
    "hawker_licences": ("fehd_rcd_1629967776542_52851", "FEHD_HLI"),
    "public_markets": ("fehd_rcd_1629965523312_76550", "PMRK"),
    "pharmacies": ("dh_rcd_1670482195182_20237", "RP"),
    "medicine_sellers": ("dh_rcd_1670483109491_24038", "RMS"),
    "fitness_rooms": ("lcsd_rcd_1629267205215_5008", "FITNESS"),
    "sports_centres": ("lcsd_rcd_1629267205215_31341", "SC"),
    "hotels_guesthouses": ("had_rcd_1639475170528_37262", "LLHG"),
    "clubs": ("had_rcd_1639474881869_90085", "CLUB"),
    "karaoke": ("had_rcd_1639475380286_24022", "KAR"),
    "cinemas": ("cstb_rcd_1639635441187_63023", "geotagging"),
    "ha_shopping_centres": ("housingauthority_rcd_1765182630229_74012", "Commercial_Properties"),
    "schools": ("edb_rcd_1633336116013_47102", "SchoolBasicInfo"),
    "hospitals": ("fhb_rcd_1637028364270_14638", "HOSPITAL"),
}


def parse_csdi_geojson(
    body: bytes | str | dict[str, Any],
    collected: str | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse a CSDI GeoJSON payload into (column_names, normalized_row_dicts)."""
    today = collected or date.today().isoformat()
    payload = json.loads(body) if isinstance(body, (bytes, str)) else body
    features = payload.get("features", [])
    prop_cols = list(dict.fromkeys(k for f in features for k in (f.get("properties") or {})))
    rows: list[dict[str, Any]] = []
    for feature in features:
        coords = (feature.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = coords[:2]
        props = feature.get("properties") or {}
        row = {c: props.get(c, "") for c in prop_cols}
        row["lat"] = lat
        row["lon"] = lon
        row["collected"] = today
        rows.append(row)
    return prop_cols + ["lat", "lon", "collected"], rows


class CSDIClient:
    """Client for fetching and normalizing Hong Kong CSDI open geospatial datasets."""

    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient()

    def build_url(self, name: str) -> str:
        if name not in CSDI_LISTS:
            raise ValueError(f"Unknown CSDI dataset: {name}")
        dataset_id, layer_name = CSDI_LISTS[name]
        qs = urllib.parse.urlencode({
            "dataset_id": dataset_id,
            "format": "geojson",
            "layer_name": layer_name,
        })
        return f"{CSDI_API}?{qs}"

    def fetch_raw(self, name: str) -> bytes:
        return self.http.request(self.build_url(name))

    def fetch_rows(self, name: str, collected: str | None = None) -> tuple[list[str], list[dict[str, Any]]]:
        return parse_csdi_geojson(self.fetch_raw(name), collected=collected)

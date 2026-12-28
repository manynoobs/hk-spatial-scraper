"""Shared HTTP transport and GeoJSON/CSV serialization utilities."""

from __future__ import annotations

import csv
import json
import random
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any


class HttpClient:
    """Retry-capable urllib wrapper with optional injected fetcher for offline tests."""

    def __init__(
        self,
        user_agent: str = "hk-spatial-scraper/0.1",
        fetcher: Callable[[str, bytes | None], bytes] | None = None,
        timeout: int = 180,
    ):
        self.user_agent = user_agent
        self._fetcher = fetcher
        self.timeout = timeout

    def request(
        self,
        url: str,
        data: bytes | None = None,
        tries: int = 5,
        context: ssl.SSLContext | None = None,
        base_backoff: float = 5.0,
    ) -> bytes:
        if self._fetcher is not None:
            return self._fetcher(url, data)
        for attempt in range(tries):
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": self.user_agent})
                with urllib.request.urlopen(req, timeout=self.timeout, context=context) as resp:
                    return resp.read()
            except urllib.error.HTTPError as e:
                if e.code not in (429, 502, 503, 504):
                    raise RuntimeError(f"HTTP {e.code} from {url}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                pass
            time.sleep(base_backoff * (2 ** attempt) + random.random())
        raise RuntimeError(f"No answer after {tries} tries: {url}")


def rows_to_geojson(
    rows: Iterable[dict[str, Any]],
    lat_key: str = "lat",
    lon_key: str = "lon",
    drop_coord_props: bool = True,
) -> dict[str, Any]:
    """Convert normalized row dicts with lat/lon into a RFC 7946 GeoJSON FeatureCollection."""
    features: list[dict[str, Any]] = []
    for r in rows:
        lat_raw, lon_raw = r.get(lat_key), r.get(lon_key)
        if lat_raw in (None, "") or lon_raw in (None, ""):
            continue
        lat, lon = float(lat_raw), float(lon_raw)
        props = {
            k: v
            for k, v in r.items()
            if not (drop_coord_props and k in (lat_key, lon_key))
        }
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": props,
        })
    return {"type": "FeatureCollection", "features": features}


def write_geojson(path: str | Path, geojson: dict[str, Any]) -> Path:
    """Write a GeoJSON FeatureCollection to disk as UTF-8."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def write_csv(path: str | Path, cols: list[str], rows: Iterable[dict[str, Any]]) -> Path:
    """Write rows to a UTF-8-SIG CSV file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return out

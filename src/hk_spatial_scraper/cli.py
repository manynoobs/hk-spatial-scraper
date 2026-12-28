"""CLI for hk-spatial-scraper."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from hk_spatial_scraper.csdi import CSDI_LISTS, CSDIClient, parse_csdi_geojson
from hk_spatial_scraper.health import DRUGOFFICE_COLS, DrugOfficeClient
from hk_spatial_scraper.igeocom import IGEOCOM_COLS, IGeoComClient, parse_igeocom_zip
from hk_spatial_scraper.models import rows_to_geojson, write_csv, write_geojson
from hk_spatial_scraper.osm import OSM_COLS, OverpassClient, parse_overpass_elements


def _emit(rows: list[dict], cols: list[str] | None, out: str | None, fmt: str) -> None:
    if fmt == "geojson":
        gj = rows_to_geojson(rows)
        if out:
            write_geojson(out, gj)
        else:
            print(json.dumps(gj, ensure_ascii=False, indent=2))
    elif fmt == "csv":
        if not out:
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        else:
            use_cols = cols or (list(rows[0].keys()) if rows else [])
            write_csv(out, use_cols, rows)
    else:
        text = json.dumps(rows, ensure_ascii=False, indent=2)
        if out:
            Path(out).write_text(text, encoding="utf-8")
        else:
            print(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="hk-spatial",
        description="Query and normalize Hong Kong public geospatial open data (CSDI, iGeoCom, OSM Overpass, DH).",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-datasets", help="List available CSDI dataset names")

    p_norm = sub.add_parser("normalize", help="Normalize a saved CSDI GeoJSON, iGeoCom ZIP, or Overpass JSON file")
    p_norm.add_argument("--source", required=True, choices=["csdi", "igeocom", "osm"])
    p_norm.add_argument("--input", required=True, help="Path to local input file")
    p_norm.add_argument("--format", choices=["geojson", "json", "csv"], default="geojson")
    p_norm.add_argument("--out", help="Optional output file path")

    p_fetch = sub.add_parser("fetch", help="Fetch live geospatial data from a public Hong Kong endpoint")
    p_fetch.add_argument("--source", required=True, choices=["csdi", "igeocom", "osm", "drugoffice"])
    p_fetch.add_argument("--dataset", default="restaurant_licences", help="CSDI dataset name (when --source csdi)")
    p_fetch.add_argument("--format", choices=["geojson", "json", "csv"], default="geojson")
    p_fetch.add_argument("--out", help="Optional output file path")

    args = ap.parse_args(argv)

    if args.cmd == "list-datasets":
        for name, (dataset_id, layer) in CSDI_LISTS.items():
            print(f"{name:22s} {dataset_id} ({layer})")
        return 0

    if args.cmd == "normalize":
        data = Path(args.input).read_bytes()
        if args.source == "csdi":
            cols, rows = parse_csdi_geojson(data)
            _emit(rows, cols, args.out, args.format)
        elif args.source == "igeocom":
            rows = parse_igeocom_zip(data)
            _emit(rows, IGEOCOM_COLS, args.out, args.format)
        else:
            payload = json.loads(data)
            elements = payload["elements"] if isinstance(payload, dict) else payload
            rows = parse_overpass_elements(elements)
            _emit(rows, OSM_COLS, args.out, args.format)
        return 0

    if args.cmd == "fetch":
        if args.source == "csdi":
            cols, rows = CSDIClient().fetch_rows(args.dataset)
            _emit(rows, cols, args.out, args.format)
        elif args.source == "igeocom":
            rows = IGeoComClient().fetch_rows()
            _emit(rows, IGEOCOM_COLS, args.out, args.format)
        elif args.source == "osm":
            rows = OverpassClient().fetch_rows()
            _emit(rows, OSM_COLS, args.out, args.format)
        else:
            rows = DrugOfficeClient().fetch_rows()
            _emit(rows, DRUGOFFICE_COLS, args.out, args.format)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

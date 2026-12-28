# hk-spatial-scraper

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/manynoobs/hk-spatial-scraper/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)

Modular Python client and CLI for querying Hong Kong public geospatial open data (CSDI, Lands Department iGeoCom, OpenStreetMap Overpass, Department of Health PHF/Drug Office registers) and normalizing outputs to RFC 7946 GeoJSON or CSV. Zero runtime dependencies outside the Python standard library.

## Problem Statement

Hong Kong geospatial data is split across incompatible portals and formats:

- CSDI publishes 17 separate licensing and facility layers via GeoJSON file endpoints.
- Lands Department iGeoCom bundles 18 facility classes and 142 POI types inside a ZIP archive using custom type codes and an HTTPS host that omits its intermediate TLS certificate.
- OpenStreetMap Overpass mixes nodes, ways, and relations with volunteer metadata (`user`, `uid`, `changeset`) that should be stripped before redistribution.
- Department of Health registers split licence numbers, Chinese names, and coordinates across separate HTML, XML, and CSDI GeoJSON feeds.

`hk-spatial-scraper` provides a unified parser, dictionary mapper, and GeoJSON/CSV serializer with injectable HTTP transport for deterministic offline testing.

## Architecture

```mermaid
flowchart LR
    A["CSDI Portal GeoJSON"] --> E["Normalized Row Dicts"]
    B["Lands Dept iGeoCom ZIP"] --> E
    C["OSM Overpass API JSON"] --> E
    D["DH ORPHF / Drug Office"] --> E
    E --> F["rows_to_geojson() -> RFC 7946 GeoJSON"]
    E --> G["write_csv() -> UTF-8-SIG CSV"]
```

## Installation

```bash
pip install -e .
```

For development and tests:

```bash
pip install -e ".[dev]"
```

## Quick Start

### Python API

```python
from hk_spatial_scraper import CSDIClient, OverpassClient, rows_to_geojson

csdi = CSDIClient()
cols, pharmacies = csdi.fetch_rows("pharmacies")
geojson = rows_to_geojson(pharmacies)

osm = OverpassClient()
cafes_and_shops = osm.fetch_rows()
```

### CLI

```bash
# List all 17 CSDI datasets
hk-spatial list-datasets

# Normalize a local iGeoCom ZIP archive to GeoJSON
hk-spatial normalize --source igeocom --input igeocom.zip --format geojson --out igeocom.geojson

# Fetch live CSDI pharmacies dataset to CSV
hk-spatial fetch --source csdi --dataset pharmacies --format csv --out pharmacies.csv
```

## Testing

```bash
PYTHONPATH=src python3 -m pytest -v
```

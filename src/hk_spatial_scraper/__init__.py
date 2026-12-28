"""Modular Python client and normalizer for Hong Kong public geospatial open data."""

from hk_spatial_scraper.csdi import CSDI_API, CSDI_LISTS, CSDIClient, parse_csdi_geojson
from hk_spatial_scraper.health import (
    DRUGOFFICE_COLS,
    DRUGOFFICE_TYPES,
    ORPHF_COLS,
    ORPHF_TYPES,
    DrugOfficeClient,
    ORPHFClient,
    join_drugoffice_sources,
    merge_orphf_pages,
    parse_drugoffice_html,
)
from hk_spatial_scraper.igeocom import (
    CATEGORY,
    CLASSES,
    IGEOCOM_COLS,
    SOURCES,
    SUBCATS,
    TYPES,
    IGeoComClient,
    parse_igeocom_feature,
    parse_igeocom_zip,
)
from hk_spatial_scraper.models import HttpClient, rows_to_geojson, write_csv, write_geojson
from hk_spatial_scraper.osm import (
    HONG_KONG_AREA_ID,
    OSM_COLS,
    OSM_KINDS,
    OVERPASS_URL,
    OverpassClient,
    build_overpass_query,
    kind_of,
    parse_overpass_elements,
)

__all__ = [
    "CATEGORY",
    "CLASSES",
    "CSDI_API",
    "CSDI_LISTS",
    "CSDIClient",
    "DRUGOFFICE_COLS",
    "DRUGOFFICE_TYPES",
    "DrugOfficeClient",
    "HONG_KONG_AREA_ID",
    "HttpClient",
    "IGEOCOM_COLS",
    "IGeoComClient",
    "ORPHFClient",
    "ORPHF_COLS",
    "ORPHF_TYPES",
    "OSM_COLS",
    "OSM_KINDS",
    "OVERPASS_URL",
    "OverpassClient",
    "SOURCES",
    "SUBCATS",
    "TYPES",
    "build_overpass_query",
    "join_drugoffice_sources",
    "kind_of",
    "merge_orphf_pages",
    "parse_csdi_geojson",
    "parse_drugoffice_html",
    "parse_igeocom_feature",
    "parse_igeocom_zip",
    "parse_overpass_elements",
    "rows_to_geojson",
    "write_csv",
    "write_geojson",
]

__version__ = "0.1.0"

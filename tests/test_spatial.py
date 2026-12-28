"""Offline unit tests for hk_spatial_scraper."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from hk_spatial_scraper import (
    CSDI_LISTS,
    CSDIClient,
    DrugOfficeClient,
    HttpClient,
    IGeoComClient,
    OverpassClient,
    build_overpass_query,
    cli,
    join_drugoffice_sources,
    kind_of,
    merge_orphf_pages,
    parse_csdi_geojson,
    parse_drugoffice_html,
    parse_igeocom_zip,
    parse_overpass_elements,
    rows_to_geojson,
)


def _sample_csdi_geojson() -> bytes:
    return json.dumps({
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [114.1701, 22.3125]},
                "properties": {"SEARCH01_EN": "EIGHT SISTERS", "SEARCH02_EN": "2261810691"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [114.1588, 22.2819]},
                "properties": {"SEARCH01_EN": "CENTRAL CAFE", "SEARCH02_EN": "2218000123"},
            },
        ],
    }).encode("utf-8")


def _sample_igeocom_zip() -> bytes:
    gj = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [114.1722, 22.2995]},
                "properties": {
                    "GEONAMEID": "1001",
                    "CLASS": "CMF",
                    "TYPE": "CVS",
                    "SUBCAT": "",
                    "ENGLISHNAME": "7-ELEVEN",
                    "CHINESENAME": "7-11便利店",
                    "E_FLOOR": "G/F",
                    "C_FLOOR": "地下",
                    "E_SITENAME": "HAU FOOK MANSION",
                    "C_SITENAME": "厚福大廈",
                    "E_AREA": "TSIM SHA TSUI",
                    "C_AREA": "尖沙咀",
                    "E_DISTRICT": "YAU TSIM MONG",
                    "C_DISTRICT": "油尖旺",
                    "E_REGION": "KOWLOON",
                    "C_REGION": "九龍",
                    "E_ADDRESS": "11A HAU FOOK STREET",
                    "C_ADDRESS": "厚福街11A號",
                    "EASTING": 835700,
                    "NORTHING": 817800,
                    "TEL_NO": "21234567",
                    "WEB_SITE": "",
                    "SOURCE": 27,
                    "REV_DATE": "05/03/2026",
                },
            }
        ],
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        zi = zipfile.ZipInfo("igeocom.geojson", date_time=(2026, 3, 10, 0, 0, 0))
        z.writestr(zi, json.dumps(gj).encode("utf-8"))
    return buf.getvalue()


def test_csdi_catalog_and_parser():
    assert "restaurant_licences" in CSDI_LISTS
    assert len(CSDI_LISTS) == 17

    cols, rows = parse_csdi_geojson(_sample_csdi_geojson(), collected="2026-03-15")
    assert cols == ["SEARCH01_EN", "SEARCH02_EN", "lat", "lon", "collected"]
    assert len(rows) == 2
    assert rows[0]["lat"] == 22.3125
    assert rows[0]["lon"] == 114.1701

    client = CSDIClient(http=HttpClient(fetcher=lambda url, _: _sample_csdi_geojson()))
    assert "dataset_id=dh_rcd_1670482195182_20237" in client.build_url("pharmacies")
    _, fetched = client.fetch_rows("pharmacies", collected="2026-03-15")
    assert len(fetched) == 2


def test_igeocom_zip_parsing_and_client():
    rows = parse_igeocom_zip(_sample_igeocom_zip(), collected="2026-03-15")
    assert len(rows) == 1
    r = rows[0]
    assert r["category"] == "Lifestyle, snack and convenience"
    assert r["class_name"] == "Commercial Facility"
    assert r["type_name"] == "Convenience Store"
    assert r["revised"] == "2026-03-05"
    assert r["data_date"] == "2026-03-10"
    assert r["source"] == "Information from private sector"

    client = IGeoComClient(http=HttpClient(fetcher=lambda url, _: _sample_igeocom_zip()))
    assert len(client.fetch_rows(collected="2026-03-15")) == 1


def test_overpass_query_and_element_normalization():
    q = build_overpass_query()
    assert "area(3600913110)->.hk;" in q
    assert "fitness_centre" in q
    assert "bubble_tea" in q

    elements = [
        {
            "type": "node",
            "id": 101,
            "lat": 22.319,
            "lon": 114.169,
            "user": "redacted",
            "uid": 999,
            "changeset": 888,
            "timestamp": "2026-02-14T10:00:00Z",
            "tags": {"amenity": "cafe", "name": "Starbucks", "brand": "Starbucks", "name:zh": "星巴克"},
        },
        {
            "type": "way",
            "id": 202,
            "center": {"lat": 22.281, "lon": 114.155},
            "tags": {"amenity": "cafe", "name": "Starbucks", "brand": "Starbucks", "addr:street": "Queen's Road Central"},
        },
        {
            "type": "node",
            "id": 303,
            "lat": 22.280,
            "lon": 114.150,
            "tags": {"amenity": "bench"},  # unrelated tag -> skipped
        },
    ]
    rows = parse_overpass_elements(elements, collected="2026-03-15")
    assert len(rows) == 2
    assert all(r["category"] == "Beverage shop" for r in rows)
    assert all(r["branches"] == 2 for r in rows)
    assert "user" not in elements[0]
    assert kind_of({"shop": "supermarket"}) == "shop=supermarket"

    client = OverpassClient(http=HttpClient(fetcher=lambda u, d: json.dumps({"elements": elements}).encode()))
    assert len(client.fetch_rows(collected="2026-03-15")) == 2


def test_orphf_bilingual_merge_strips_email():
    en_pages = [
        (
            "DPC",
            {
                "recordsTotal": 1,
                "data": [
                    {
                        "PHFNo": "DP0001",
                        "PHFName": "CENTRAL DAY SURGERY",
                        "Email": "secret@example.hk",
                        "Address": [{"Address": "ROOM 1001, CENTRAL BUILDING, CENTRAL & WESTERN DISTRICT, HONG KONG"}],
                        "PhoneNo": "25251234",
                        "PhoneNo2": "",
                    }
                ],
            },
        )
    ]
    tc_pages = [
        (
            "DPC",
            {
                "recordsTotal": 1,
                "data": [
                    {
                        "PHFNo": "DP0001",
                        "PHFName": "中環日間手術中心",
                        "Email": "secret@example.hk",
                        "Address": [{"Address": "香港中環中建大廈1001室"}],
                    }
                ],
            },
        )
    ]
    rows = merge_orphf_pages(en_pages, tc_pages, collected="2026-03-15")
    assert len(rows) == 1
    assert rows[0]["type"] == "Day Procedure Centre"
    assert rows[0]["district"] == "Central & Western"
    assert rows[0]["name_tc"] == "中環日間手術中心"
    assert "Email" not in rows[0]


def test_drugoffice_html_xml_and_geojson_join():
    html_4a = """
    <div>Last Updated: 12-03-2026</div>
    <table>
      <tr>
        <td height="30">1</td>
        <td>4A00123</td>
        <td><span class="busName">MANNINGS O/B THE DAIRY FARM CO LTD</span></td>
        <td>2026-03-12</td><td>SHOP 10, G/F, DRAGON CENTRE, SHAM SHUI PO</td>
      </tr>
    </table>
    """
    dealers_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <Dealers>
      <Dealer>
        <licenceType>Retailer(Authorized Seller of Poisons)</licenceType>
        <companyName>MANNINGS ( \xe8\x90\xac\xe5\xaf\xa7 )</companyName>
        <companyAddress>SHOP 10, G/F, DRAGON CENTRE, SHAM SHUI PO</companyAddress>
        <district>SHAM SHUI PO</district>
        <telNo>23861111</telNo>
      </Dealer>
    </Dealers>
    """
    points_4a = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [114.1597, 22.3312]},
                "properties": {"AddressEN": "SHOP 10, G/F, DRAGON CTR, SHAM SHUI PO"},
            }
        ],
    }
    parsed = parse_drugoffice_html("4A", html_4a, collected="2026-03-15")
    assert parsed[0]["name_en"] == "MANNINGS"
    assert parsed[0]["operator"] == "THE DAIRY FARM CO LTD"

    joined = join_drugoffice_sources(parsed, dealers_xml, {"4A": points_4a})
    assert joined[0]["name_tc"] == "萬寧"
    assert joined[0]["district"] == "SHAM SHUI PO"
    assert joined[0]["lat"] == 22.3312
    assert joined[0]["lon"] == 114.1597


def test_rows_to_geojson_and_cli_normalize(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    raw_path = tmp_path / "csdi.geojson"
    raw_path.write_bytes(_sample_csdi_geojson())

    assert cli.main(["list-datasets"]) == 0
    assert "restaurant_licences" in capsys.readouterr().out

    out_path = tmp_path / "normalized.geojson"
    assert cli.main(["normalize", "--source", "csdi", "--input", str(raw_path), "--out", str(out_path)]) == 0
    gj = json.loads(out_path.read_text(encoding="utf-8"))
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) == 2
    assert gj["features"][0]["geometry"]["coordinates"] == [114.1701, 22.3125]

    # Verify rows_to_geojson skips missing coordinates
    filtered = rows_to_geojson([{"name": "A", "lat": 22.3, "lon": 114.1}, {"name": "B", "lat": "", "lon": ""}])
    assert len(filtered["features"]) == 1


def test_cli_normalize_igeocom_and_osm_csv(tmp_path: Path):
    zip_path = tmp_path / "igeocom.zip"
    zip_path.write_bytes(_sample_igeocom_zip())
    csv_out = tmp_path / "igeocom.csv"
    assert cli.main(["normalize", "--source", "igeocom", "--input", str(zip_path), "--format", "csv", "--out", str(csv_out)]) == 0
    assert "7-ELEVEN" in csv_out.read_text(encoding="utf-8-sig")

    osm_path = tmp_path / "osm.json"
    osm_path.write_text(json.dumps({
        "elements": [
            {"type": "node", "id": 1, "lat": 22.3, "lon": 114.17, "tags": {"shop": "supermarket", "name": "Wellcome"}}
        ]
    }), encoding="utf-8")
    gj_out = tmp_path / "osm.geojson"
    assert cli.main(["normalize", "--source", "osm", "--input", str(osm_path), "--out", str(gj_out)]) == 0
    assert json.loads(gj_out.read_text(encoding="utf-8"))["features"][0]["properties"]["category"] == "Supermarket"


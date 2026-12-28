"""Hong Kong Department of Health parsers for Private Healthcare Facilities (ORPHF) and Drug Office registers."""

from __future__ import annotations

import difflib
import html
import http.cookiejar
import json
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any

from hk_spatial_scraper.models import HttpClient

ORPHF_REGISTER = "https://www.directory.orphf.gov.hk/Directory"
ORPHF_TYPES: dict[str, str] = {
    "PH": "Private Hospital",
    "DPC": "Day Procedure Centre",
    "C": "Clinic",
    "SPC": "Small Practice Clinic",
    "NH": "Scheduled Nursing Home",
}
ORPHF_SEARCH_FIELDS = ("HighlightKeyword", "Name", "PHFType", "District", "PracticeType", "SpecialService")
ORPHF_COLS = ["phf_no", "type", "name_en", "name_tc", "address_en", "address_tc", "district", "phone", "collected"]

DRUGOFFICE_SITE = "https://www.drugoffice.gov.hk/eps"
DRUGOFFICE_POINTS = "https://portal.csdi.gov.hk/csdi-webpage/file-api"
DRUGOFFICE_TYPES: dict[str, tuple[str, str]] = {
    "4A": ("Authorized Seller of Poisons", "Retailer(Authorized Seller of Poisons)"),
    "3A": ("Listed Seller of Poisons", "Retailer(Listed Seller of Poisons)"),
}
DRUGOFFICE_POINT_LISTS: dict[str, tuple[str, str]] = {
    "4A": ("dh_rcd_1670482195182_20237", "RP"),
    "3A": ("dh_rcd_1670483109491_24038", "RMS"),
}
DRUGOFFICE_ROW_RE = re.compile(
    r'<td height="30"[^>]*>(\d+)</td>\s*<td[^>]*>([^<]*)</td>.*?'
    r'<span class="busName">(.*?)</span>.*?</td>\s*<td>.*?</td><td[^>]*>(.*?)</td>',
    re.S,
)
DRUGOFFICE_UPDATED_RE = re.compile(r"Last Updated:(?:&nbsp;|\s)*(\d\d)-(\d\d)-(\d{4})")
NO_CHINESE_NAME = "未有登記中文名稱"
DRUGOFFICE_COLS = [
    "licence_no", "licence_type", "name_en", "name_tc", "operator", "address_en",
    "district", "phone", "lat", "lon", "list_date", "collected",
]


def merge_orphf_pages(
    en_pages: list[tuple[str, dict[str, Any]]],
    tc_pages: list[tuple[str, dict[str, Any]]],
    collected: str | None = None,
) -> list[dict[str, Any]]:
    """Join bilingual ORPHF DesktopResult JSON pages by PHFNo, stripping Email fields."""
    today = collected or date.today().isoformat()
    tc_map: dict[str, dict[str, Any]] = {}
    for _, answer in tc_pages:
        for facility in answer.get("data", []):
            facility.pop("Email", None)
            tc_map[facility["PHFNo"]] = facility

    rows: dict[str, dict[str, Any]] = {}
    for kind, answer in en_pages:
        for f in answer.get("data", []):
            f.pop("Email", None)
            t = tc_map.get(f["PHFNo"], {})
            address = f["Address"][0]["Address"] if f.get("Address") else ""
            parts = [p.strip() for p in address.split(",")]
            district = parts[-2].removesuffix(" DISTRICT").title() if len(parts) > 1 else ""
            rows[f["PHFNo"]] = {
                "phf_no": f["PHFNo"],
                "type": ORPHF_TYPES.get(kind, kind),
                "name_en": f["PHFName"],
                "name_tc": t.get("PHFName", ""),
                "address_en": address,
                "address_tc": t["Address"][0]["Address"] if t.get("Address") else "",
                "district": district,
                "phone": " / ".join(x for x in (f.get("PhoneNo"), f.get("PhoneNo2")) if x),
                "collected": today,
            }
    return sorted(rows.values(), key=lambda r: r["phf_no"])


class ORPHFClient:
    """Client for the Private Healthcare Facilities Register (Cap. 633)."""

    def __init__(self, user_agent: str = "hk-spatial-scraper/0.1"):
        self.user_agent = user_agent

    def _open_url(self, opener_fn: Any, url: str) -> bytes:
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
                with opener_fn(req, timeout=120) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise RuntimeError(f"HTTP {e.code} from {url}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                pass
            time.sleep(10 * (2 ** attempt) + random.random())
        raise RuntimeError(f"No answer after 5 tries: {url}")

    def fetch_page(self, lang: str, kind: str, start: int, opener_fn: Any = urllib.request.urlopen, direction: str = "asc") -> dict[str, Any] | None:
        model = json.dumps([{"name": f, "value": kind if f == "PHFType" else ""} for f in ORPHF_SEARCH_FIELDS])
        q = urllib.parse.urlencode({
            "draw": 1, "start": start, "length": 15, "order[0][column]": 1,
            "order[0][dir]": direction, "dataModel": model, "loadingTimes": 0,
        })
        raw = self._open_url(opener_fn, f"{ORPHF_REGISTER}/{lang}/Home/DesktopResult?{q}")
        if not raw.lstrip().startswith(b"{"):
            return None
        answer = json.loads(raw)
        for facility in answer.get("data", []):
            facility.pop("Email", None)
        return answer

    def chinese_opener(self) -> Any:
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        q = urllib.parse.urlencode({"strNewLang": "tc", "strReturnUrl": "/Directory/en/Home/Home", "form": "[]"})
        self._open_url(opener.open, f"{ORPHF_REGISTER}/en/Home/ChangeLanguage?{q}")
        return opener.open


def _clean_html(s: str) -> str:
    return " ".join(html.unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", s, flags=re.S)).split())


def _addr_key(address: str | None) -> str:
    return re.sub(r"[\s,]", "", address or "").upper()


def parse_drugoffice_html(code: str, page: str, collected: str | None = None) -> list[dict[str, Any]]:
    """Parse one Drug Office register HTML page (`4A` or `3A`) into structured rows."""
    today = collected or date.today().isoformat()
    m_date = DRUGOFFICE_UPDATED_RE.search(page)
    if not m_date:
        raise ValueError(f"Register {code} missing Last Updated date")
    d, m, y = m_date.groups()
    found = DRUGOFFICE_ROW_RE.findall(page)
    if [int(f[0]) for f in found] != list(range(1, len(found) + 1)):
        raise ValueError(f"Register {code} incomplete: {len(found)} rows read")

    rows: list[dict[str, Any]] = []
    for _, licence_no, name, address in found:
        shop, _, operator = _clean_html(name).partition(" O/B ")
        rows.append({
            "code": code,
            "licence_no": licence_no.strip(),
            "licence_type": DRUGOFFICE_TYPES[code][0],
            "name_en": shop,
            "operator": operator,
            "address_en": _clean_html(address),
            "list_date": f"{y}-{m}-{d}",
            "collected": today,
        })
    return rows


def _join_pool(rows: list[dict[str, Any]], pool: dict[tuple[str, str], Any], field: str) -> None:
    for r in rows:
        r[field] = pool.pop((r["code"], _addr_key(r["address_en"])), None)
    for r in rows:
        if r[field] is None:
            left = [address for code, address in pool if code == r["code"]]
            near = difflib.get_close_matches(_addr_key(r["address_en"]), left, n=1, cutoff=0.8)
            r[field] = pool.pop((r["code"], near[0])) if near else None


def join_drugoffice_sources(
    rows: list[dict[str, Any]],
    dealers_xml: bytes | str,
    points_geojson_by_code: dict[str, bytes | str | dict[str, Any]],
) -> list[dict[str, Any]]:
    """Enrich parsed Drug Office register rows with XML Chinese names/phones and CSDI coordinates."""
    code_of = {worded: code for code, (_, worded) in DRUGOFFICE_TYPES.items()}
    root = ET.fromstring(dealers_xml)
    dealers: dict[tuple[str, str], ET.Element] = {}
    for d in root:
        code = code_of.get(d.findtext("licenceType") or "")
        if code:
            dealers[(code, _addr_key(d.findtext("companyAddress")))] = d

    points: dict[tuple[str, str], list[float]] = {}
    for code, raw_gj in points_geojson_by_code.items():
        gj = json.loads(raw_gj) if isinstance(raw_gj, (bytes, str)) else raw_gj
        for f in gj.get("features", []):
            points[(code, _addr_key(f["properties"]["AddressEN"]))] = f["geometry"]["coordinates"]

    _join_pool(rows, dealers, "dealer")
    _join_pool(rows, points, "point")

    for r in rows:
        pt = r.pop("point", None)
        if pt:
            r["lon"], r["lat"] = pt[:2]
        dealer = r.pop("dealer", None)
        if dealer is not None:
            comp_name = dealer.findtext("companyName") or ""
            name_tc = _clean_html(comp_name.rpartition("( ")[2].removesuffix(" )"))
            r["name_tc"] = "" if name_tc == NO_CHINESE_NAME else name_tc
            r["district"] = _clean_html(dealer.findtext("district") or "")
            r["phone"] = _clean_html(dealer.findtext("telNo") or "")
    return rows


class DrugOfficeClient:
    """Client for the Hong Kong Drug Office pharmacy & medicine-seller registers."""

    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient()

    def fetch_rows(self, collected: str | None = None) -> list[dict[str, Any]]:
        dealers_xml = self.http.request(f"{DRUGOFFICE_SITE}/psi/DrugDealerList.xml")
        rows: list[dict[str, Any]] = []
        points_by_code: dict[str, bytes] = {}
        for code in DRUGOFFICE_TYPES:
            html_bytes = self.http.request(
                f"{DRUGOFFICE_SITE}/licList?licType={code}&displayRange=all&lang=en&param="
            )
            rows.extend(parse_drugoffice_html(code, html_bytes.decode("utf-8"), collected=collected))
            dataset, layer = DRUGOFFICE_POINT_LISTS[code]
            points_by_code[code] = self.http.request(
                f"{DRUGOFFICE_POINTS}?dataset_id={dataset}&format=geojson&layer_name={layer}"
            )
        return join_drugoffice_sources(rows, dealers_xml, points_by_code)

"""Lands Department GeoCommunity Database (iGeoCom) parser and client."""

from __future__ import annotations

import io
import json
import re
import ssl
import time
import urllib.parse
import zipfile
from datetime import date
from typing import Any

from hk_spatial_scraper.models import HttpClient

IGEOCOM_DOWNLOAD = (
    "https://open.hkmapservice.gov.hk/OpenData/directDownload"
    "?productName=iGeoCom&sheetName=iGeoCom&productFormat=GEOJSON"
)

CATEGORY: dict[str, str] = {
    "CVS": "Lifestyle, snack and convenience",
    "SMK": "Supermarket",
    "CFS": "Restaurant",
    "FLR": "Restaurant",
}

CLASSES: dict[str, str] = {
    "AMD": "Accommodation", "AQU": "Aquatics", "BGD": "Burial Ground", "BUS": "Bus Stop",
    "CMF": "Commercial Facility", "COM": "Community Facility", "CUF": "Cultural Facility",
    "GOV": "Public Service", "HNC": "Health Care", "MUF": "Municipal Facility",
    "PAK": "Conservation", "REM": "Religious", "RSF": "Leisure Facility", "SCH": "Educational",
    "TRF": "Transportation Furniture", "TRH": "Tourism and Hiking", "TRS": "Transportation",
    "UTI": "Utility / Installation",
}

TYPES: dict[str, str] = {
    "GHS": "Guest House", "HCV": "Holiday Camp / Village", "HTL": "Hotel", "YHL": "Youth Hostel",
    "BBS": "Bathing Beach", "YAC": "Boating / Yachting / Water Sports Centre",
    "CEM": "Cemetery", "COL": "Columbarium", "CRE": "Crematorium", "FUN": "Funeral Parlour / Mortuary",
    "BUS": "Bus Terminus", "MIN": "Green Minibus Terminus",
    "ACS": "Association / Club / Society", "CTR": "China Travel Service",
    "CVS": "Convenience Store", "FLR": "Floating Restaurant",
    "MAL": "Mall / Shopping Centre / Commercial Complex",
    "ROI": "Department Store / Retail Outlet of Interest", "SMK": "Supermarket",
    "CMC": "Community Centre / Community Hall / Youth Centre / Welfare Centre",
    "FSC": "Family Service Centre", "RCM": "Rural Committee", "VOF": "Village Office",
    "CHL": "City Hall / Town Hall / Civic Centre", "DMT": "Declared Monument / Antiquity",
    "EXB": "Exhibition Venue", "HST": "Historical Site/Heritage", "LIB": "Library",
    "PAG": "Pagoda", "PFM": "Performing Arts Venue", "SCU": "Sculpture / Memorial Inscription",
    "SSR": "Self-Study Room", "TNC": "Cinema", "TTH": "Ancestral Hall",
    "ABL": "Ambulance Depot", "CMS": "Diplomatic Organization / Foreign Commission",
    "CSD": "Correctional Institution & etc.", "CST": "Consulate", "DLO": "District Land Office",
    "DOF": "District Office", "FSN": "Fire Station", "GOD": "HQ of Government Department",
    "GOF": "Government Offices", "ICA": "ICAC Regional Office", "ICP": "Immigration Control Point",
    "IDB": "Immigration Department (Births and Deaths Registry)",
    "IDM": "Immigration Department (Marriage Registry)",
    "IDP": "Immigration Department (Personal Documentation)",
    "IDR": "Immigration Department (Registration of Persons)",
    "JUD": "Magistracy / District Court",
    "LJB": "Labour Department (Employment Services Division)",
    "LRE": "Labour Department (Labour Relations Division)", "LRY": "Land Registry",
    "MAP": "Map Sales Outlet", "ORG": "Public Service Organization", "POB": "Posting Box",
    "POF": "Post Office", "PPT": "Police Post", "PSI": "Prison", "PSN": "Police Station",
    "RPT": "Police Reporting Centre", "TAN": "Hong Kong Tourism Board",
    "TDT": "Transport Department (Licensing Division)",
    "BDC": "Blood Donor Centre", "CLI": "Clinic / Health Centre / Dispensary",
    "ELD": "Home for the Elderly", "HOS": "Hospital", "REH": "Rehabilitation Centre",
    "BAZ": "Bazaar", "CFS": "Cooked Food Stall", "CSC": "Municipal Complex", "MKT": "Market",
    "RCP": "Refuse Collection Point", "TOI": "Toilet", "WMT": "Wholesale Market",
    "CPB": "Country Parks (Designation) (Consolidation) Order (Cap. 208B)",
    "CRA": "Conservational restricted area",
    "CSA": "Designation of Special Areas within Country Parks (Consolidation) Order (Cap. 208C)",
    "MPB": "Marine Parks (Designation) Order (Cap. 476B)",
    "MRA": "Marine Reserve (Designation) Order (Cap. 476C)", "NRA": "Nature Reserve",
    "SPA": "Special Areas (Designation) (Consolidation) Order (Cap. 208D)",
    "CHU": "Church", "MON": "Monastery / Nunnery", "MOS": "Mosque",
    "RPS": "Other Religious Meeting Place", "SMY": "Seminary", "SYN": "Synagogue", "TMP": "Temple",
    "AMK": "Theme Park", "BAS": "Basketball Court", "BWG": "Bowling Green",
    "BWR": "Indoor Bowling Rink", "CCS": "Recreational Club Site", "GCO": "Golf Course",
    "IGH": "Indoor Sports Venue", "ISR": "Ice Skating / Roller Rink / Skateboard",
    "OSA": "Other Sports and Sports Association", "PAR": "Park", "PAV": "Pavilion",
    "PLG": "Playground", "RCO": "Racecourse", "RGD": "Minor Open Space", "SCO": "Squash Court",
    "SGD": "Sports Ground / Football Field", "SPL": "Swimming Pool", "STD": "Stadium",
    "TCT": "Tennis Court", "VPT": "Viewing Point", "ZOO": "Zoo",
    "CCC": "Child Care Centre", "KDG": "Kindergarten", "MIS": "Riding School / Road Safety Centre",
    "PRS": "Primary School", "SCM": "Educational Branch / Sub-campus",
    "SEC": "Special Education School", "SES": "Secondary School", "TEI": "Post-Secondary",
    "VTI": "Vocational Training Institute / Career Skill Development",
    "AER": "Aeronautical Beacon", "NAU": "Nautical Navigation",
    "REA": "Vehicular Restricted Access", "REN": "Route Exit", "VEB": "Vehicular Barred Access",
    "CAM": "Country / Marine Park Management Centre", "FLO": "Fire Lookout", "SIG": "Scenic Spot",
    "AIR": "Airport", "CBC": "Cable Car", "CBV": "Cross Boundary Vehicle Stop", "CPO": "Car Park",
    "DTC": "Driving Test Centre", "FER": "Ferry Pier", "FET": "Ferry Terminal",
    "HLP": "Helicopter Landing Pad", "HSA": "High Speed Rail Station Entrance",
    "HSN": "High Speed Rail Station", "LRA": "Light Rail Station",
    "MTA": "Railway Station Entrance", "PIE": "Wharf", "PTA": "Peak Tram Access",
    "RSN": "Railway Station", "TOA": "Toll Gate",
    "EES": "Electricity Substation", "LPG": "Liquefied Petroleum Gas Filling Station",
    "PFS": "Petrol Station",
    "SGN": (
        "Radio Transmitting Station / Television Transmitting Station / Radar Station / "
        "Signal Station / Wireless Station / Microwave Station"
    ),
    "SST": "Earth Satellite Station",
}

SUBCATS: dict[str, str] = {
    "BIRTHS": "Births Registry", "BTHDTH": "Births and Deaths Registry",
    "CPINDR": "Car Park - Indoor", "CPMULT": "Car Park - Multi-Storey", "CPOPEN": "Car Park - Open",
    "CTMPCM": "Chinese Temple Committee", "DEATHS": "Deaths Registry",
    "DELDCC": "District Elderly Community Centre",
    "DISTHQ": "Hong Kong Police Force District Headquarters",
    "DIVSTN": "Hong Kong Police Force Divisional Station", "DTLSCH": "School Dental Clinic",
    "ELDHTH": "Elderly Health Centre", "ESUPVS": "Supervised", "EVNSCH": "Evening School",
    "EXBCTR": "Exhibition Centre", "EXBSPC": "Exhibition Venue of Specific Thematic Interest",
    "GENOPC": "General Outpatient Clinical", "GOPCLI": "General Outpatient Clinical",
    "HGP24R": "24-Hour Cross Boundary Coach to Huanggang Port",
    "HSRLIF": "High Speed Rail Barrier-free Access with Lift",
    "HSRRAM": "High Speed Rail Barrier-free Access with Ramp",
    "HSRSLV": "High Speed Rail Barrier-free Access at Same Level",
    "HTLASN": "Member of Hong Kong Hotels Association",
    "IFSGOV": "Integrated Family Service Centre (Social Welfare Department)",
    "IFSSVN": "Integrated Family Service Centre (Subvented Non-Governmental Organization)",
    "INSIDE": "Subordinate Facility inside Pleasure Ground",
    "ISCSVN": "Integrated Services Centre (Subvented Non-Governmental Organization)",
    "KDGCCC": "Kindergarten-cum-Child Care Centre", "MOBILE": "Mobile",
    "MTHDNC": "Methadone Centre", "MTNCHD": "Maternal & Child Health Centre",
    "MTRLIF": "MTR Barrier-free Access with Lift", "MTRRAM": "MTR Barrier-free Access with Ramp",
    "MTRSLV": "MTR Barrier-free Access at Same Level",
    "MTRSTL": "MTR Barrier-free Access with Stair Lift",
    "MTRWCA": "MTR Barrier-free Access with Wheelchair Aid", "NON24R": "Non-24-Hour Open",
    "OPBASE": "Hong Kong Police Force Operational Base",
    "PENQSC": "Public Enquiry Services Counter",
    "PEXMPT": "Private - Exempted under Section 8 of Medical Clinics Ordinance (Chapter 343)",
    "PFMIDR": "Venue for Performing Art (Indoor)",
    "PFMODR": "Venue for Performing Activities (Outdoor)", "RDRSTN": "Radar Station",
    "RESHSE": "Resort House (Holiday Flat)",
    "RGDPSC": "Registered Under the Post-Secondary Colleges Ordinance",
    "RGNHQS": "Hong Kong Police Force Regional Headquarters",
    "RPTC_T": "Hong Kong Police Force Traffic Reporting Centre", "RRLCMT": "Rural Committee",
    "RSTOTL": "Restricted Area (Omni-temporal)", "RSTSSL": "Restricted Area (Seasonal)",
    "SKTBRD": "Skateboard", "SKTICE": "Ice Skating", "SKTRRK": "Roller Rink",
    "SPRSTR": "Superstore",
    "UGCFIT": "University Grants Committee Funded Institutions or University with Self University Ordinance",
    "WESTRN": "Western", "WMNHTH": "Woman Health Centre",
}

SOURCES: dict[int, str] = {
    1: "Facility records from map.gov.hk",
    3: "Gazetted / Deposited Information",
    5: "iB1000 Topographic Map from Lands Department",
    9: "Cadastral Information from Lands Department",
    22: "Information from A-K Government Departments",
    24: "Information from L-Z Government Departments",
    26: "Information from government related organisations",
    27: "Information from private sector",
}

IGEOCOM_COLS = [
    "igeocom_id", "category", "class", "class_name", "type", "type_name", "subcat",
    "subcat_name", "name_en", "name_zh", "floor_en", "floor_zh", "site_en", "site_zh",
    "area_en", "area_zh", "district_en", "district_zh", "region_en", "region_zh",
    "address_en", "address_zh", "lat", "lon", "easting", "northing", "phone", "website",
    "source", "revised", "data_date", "collected",
]


def _clean_text(v: str | None) -> str:
    return " ".join((v or "").split())


def parse_igeocom_feature(feature: dict[str, Any], data_date: str, collected: str | None = None) -> dict[str, Any]:
    """Normalize a single iGeoCom GeoJSON feature using the v5.0 data dictionary."""
    today = collected or date.today().isoformat()
    p = feature["properties"]
    lon, lat = feature["geometry"]["coordinates"][:2]
    day, month, year = p["REV_DATE"].split("/")
    subcat = p.get("SUBCAT") or ""
    return {
        "igeocom_id": p["GEONAMEID"],
        "category": CATEGORY.get(p["TYPE"], ""),
        "class": p["CLASS"],
        "class_name": CLASSES.get(p["CLASS"], ""),
        "type": p["TYPE"],
        "type_name": TYPES.get(p["TYPE"], ""),
        "subcat": subcat,
        "subcat_name": SUBCATS.get(subcat, ""),
        "name_en": _clean_text(p.get("ENGLISHNAME")),
        "name_zh": _clean_text(p.get("CHINESENAME")),
        "floor_en": _clean_text(p.get("E_FLOOR")),
        "floor_zh": _clean_text(p.get("C_FLOOR")),
        "site_en": _clean_text(p.get("E_SITENAME")),
        "site_zh": _clean_text(p.get("C_SITENAME")),
        "area_en": _clean_text(p.get("E_AREA")),
        "area_zh": _clean_text(p.get("C_AREA")),
        "district_en": _clean_text(p.get("E_DISTRICT")),
        "district_zh": _clean_text(p.get("C_DISTRICT")),
        "region_en": _clean_text(p.get("E_REGION")),
        "region_zh": _clean_text(p.get("C_REGION")),
        "address_en": _clean_text(p.get("E_ADDRESS")),
        "address_zh": _clean_text(p.get("C_ADDRESS")),
        "lat": lat,
        "lon": lon,
        "easting": p.get("EASTING", ""),
        "northing": p.get("NORTHING", ""),
        "phone": _clean_text(p.get("TEL_NO")),
        "website": _clean_text(p.get("WEB_SITE")),
        "source": SOURCES.get(p.get("SOURCE"), ""),
        "revised": f"{year}-{int(month):02}-{int(day):02}",
        "data_date": data_date,
        "collected": today,
    }


def parse_igeocom_zip(zip_bytes: bytes, collected: str | None = None) -> list[dict[str, Any]]:
    """Extract and normalize all POI records from an iGeoCom GeoJSON ZIP archive."""
    today = collected or date.today().isoformat()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        member = z.infolist()[0]
        features = json.loads(z.read(member))["features"]
    data_date = date(*member.date_time[:3]).isoformat()
    rows = [parse_igeocom_feature(f, data_date, today) for f in features]
    rows.sort(key=lambda r: (r["class"], r["type"], r["name_en"], r["igeocom_id"]))
    return rows


class IGeoComClient:
    """Client for downloading Hong Kong Lands Department iGeoCom GeoJSON archives."""

    def __init__(self, http: HttpClient | None = None):
        self.http = http or HttpClient()

    def build_tls_context(self) -> ssl.SSLContext:
        """Build an SSL context loading any missing intermediate certificate named in AIA."""
        host = urllib.parse.urlsplit(IGEOCOM_DOWNLOAD).hostname or ""
        cert = ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate((host, 443)))
        match = re.search(rb"http://[!-~]+?\.crt", cert)
        context = ssl.create_default_context()
        if match:
            context.verify_flags &= ~getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
            time.sleep(1)
            context.load_verify_locations(cadata=self.http.request(match.group().decode()))
        return context

    def fetch_rows(self, collected: str | None = None) -> list[dict[str, Any]]:
        ctx = self.build_tls_context() if self.http._fetcher is None else None
        raw = self.http.request(IGEOCOM_DOWNLOAD, context=ctx)
        return parse_igeocom_zip(raw, collected=collected)

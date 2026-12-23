"""
loader_tree_module.py

Tree module for the Charlotte accountability dashboard.

Two halves:
  DELIVERY    Plant Tree Cityworks Work Orders (published, loaded)
  COMMITMENT  Land Development Commercial Projects (published, loaded as proxy)
              Heritage tree removal permits: NOT published as open data.

Also:
  - reprojects work order X/Y from NC State Plane feet to lat/lon
  - geocodes land development case addresses (Census geocoder, cached)

Outputs (written next to this script):
  tree_work_orders.csv
  tree_commitments.csv
  tree_module_summary.json
  tree_module_data.js
  geocode_cache.json

Run: python loader_tree_module.py
"""

import csv
import io
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import date

# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

WORK_ORDERS_URL = (
    "https://data.charlottenc.gov/api/download/v1/items/"
    "1ee87d250b1e4c67ac470c807aa6a78f/csv?layers=0"
)
WORK_ORDERS_TITLE = "Plant Tree Cityworks Work Orders"

COMMERCIAL_URL = (
    "https://data.charlottenc.gov/api/download/v1/items/"
    "667ca2e740da450892000aba4f6f4389/csv?layers=0"
)
COMMERCIAL_TITLE = "Land Development Commercial Projects"

PERMIT_GAP = {
    "what": "Heritage tree removal permits (Unified Development Ordinance, June 2023 onward)",
    "status": "not published as open data",
    "searched": [
        "charlottenc catalog, 335 items",
        "mecklenburg catalog, 188 items",
        "terms: heritage, tree removal, tree permit, mitigation, canopy, forestry",
    ],
    "nearest_public_proxy": COMMERCIAL_TITLE,
    "how_to_obtain": "Records request to the City of Charlotte; the permit record is held in Accela.",
}

REPORTED = {
    "heritage_permits_since_udo": 2390,
    "non_developmental_permits": 1085,
    "developmental_permits": 1305,
    "mitigation_fees_collected_usd": 4500000,
    "permits_requiring_mitigation": 838,
    "mitigation_trees_planted": 323,
    "source": "prior reporting on city data; not re-verified by this loader",
}

# ---------------------------------------------------------------------------
# Reprojection: NC State Plane (NAD83, US survey feet) -> lat/lon
#
# The work orders layer carries X/Y in EPSG:2264 (NC State Plane NAD83 feet).
# Transverse Mercator inverse, GRS80 ellipsoid.
# ---------------------------------------------------------------------------

SP_LAT0 = 33.75
SP_LON0 = -79.0
SP_K0 = 0.99986735
SP_FE = 2000000.0
SP_FN = 0.0

GRS80_A = 6378137.0
GRS80_F = 1 / 298.257222101


def state_plane_to_latlon(x, y):
    a = GRS80_A
    f = GRS80_F
    e2 = 2 * f - f * f
    ep2 = e2 / (1 - e2)

    def m(phi):
        return a * (
            (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
            - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
            + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
            - (35 * e2 ** 3 / 3072) * math.sin(6 * phi)
        )

    lat0 = math.radians(SP_LAT0)
    lon0 = math.radians(SP_LON0)

    m0 = m(lat0)
    x = x - SP_FE
    y = y - SP_FN

    M = m0 + y / SP_K0
    mu = M / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))

    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
        + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
        + (151 * e1 ** 3 / 96) * math.sin(6 * mu)
        + (1097 * e1 ** 4 / 512) * math.sin(8 * mu)
    )

    sin1 = math.sin(phi1)
    cos1 = math.cos(phi1)
    tan1 = math.tan(phi1)

    N1 = a / math.sqrt(1 - e2 * sin1 ** 2)
    T1 = tan1 ** 2
    C1 = ep2 * cos1 ** 2
    R1 = a * (1 - e2) / (1 - e2 * sin1 ** 2) ** 1.5
    D = x / (N1 * SP_K0)

    lat = phi1 - (N1 * tan1 / R1) * (
        D ** 2 / 2
        - (5 + 3 * T1 + 10 * C1 - 4 * C1 ** 2 - 9 * ep2) * D ** 4 / 24
        + (61 + 90 * T1 + 298 * C1 + 45 * T1 ** 2 - 252 * ep2 - 3 * C1 ** 2) * D ** 6 / 720
    )
    lon = lon0 + (
        D
        - (1 + 2 * T1 + C1) * D ** 3 / 6
        + (5 - 2 * C1 + 28 * T1 - 3 * C1 ** 2 + 8 * ep2 + 24 * T1 ** 2) * D ** 5 / 120
    ) / cos1

    return math.degrees(lat), math.degrees(lon)


# ---------------------------------------------------------------------------
# Fetch helpers
# ---------------------------------------------------------------------------

def fetch_csv(url, timeout=180):
    req = urllib.request.Request(
        url, headers={"User-Agent": "charlotte-accountability-loader/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def to_float(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return 0.0


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


# ---------------------------------------------------------------------------
# Geocoding (Census Bureau, cached)
# ---------------------------------------------------------------------------

CACHE_PATH = "geocode_cache.json"
CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"


def load_cache():
    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_cache(cache):
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f)


def geocode_one(address, cache):
    key = address.strip().upper()
    if not key:
        return None
    if key in cache:
        return cache[key]

    params = urllib.parse.urlencode({
        "address": address,
        "benchmark": "Public_AR_Current",
        "format": "json",
    })
    url = f"{CENSUS_URL}?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "charlotte-accountability-loader/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        matches = data.get("result", {}).get("addressMatches", [])
        if matches:
            coords = matches[0]["coordinates"]
            result = {"lat": coords["y"], "lon": coords["x"]}
        else:
            result = None
    except Exception:
        result = None

    cache[key] = result
    return result


def geocode_addresses(addresses, cache):
    """Geocode a list of addresses with polite rate limiting."""
    out = {}
    todo = [a for a in addresses if a and a.strip().upper() not in cache]
    print(f"  geocoding: {len(addresses)} addresses, {len(todo)} not cached")
    for i, addr in enumerate(todo, 1):
        geocode_one(addr, cache)
        if i % 50 == 0:
            save_cache(cache)
            print(f"    {i}/{len(todo)}")
        time.sleep(0.05)
    save_cache(cache)
    for a in addresses:
        if a:
            out[a] = cache.get(a.strip().upper())
    return out


# ---------------------------------------------------------------------------
# Delivery half
# ---------------------------------------------------------------------------

def load_deliveries():
    print("\nLoading work orders (deliveries) ...")
    rows = fetch_csv(WORK_ORDERS_URL)
    print(f"  raw rows: {len(rows)}")
    if not rows:
        return [], {}

    cols = list(rows[0].keys())
    print(f"  columns: {cols}")

    def pick(*candidates):
        for c in candidates:
            for col in cols:
                # strip BOM and whitespace: the X column arrives as '\ufeffX'
                if col.lstrip("\ufeff").strip().lower() == c.lower():
                    return col
        return None

    c_trees = pick("Trees", "Number_of_Trees", "Tree_Count", "Quantity", "Qty")
    c_project = pick("Project", "Project_Name", "ProjectName")
    c_species = pick("Species", "Tree_Species")
    c_date = pick("Date", "Completed_Date", "Work_Order_Date")
    c_status = pick("Status", "Work_Order_Status")
    c_addr = pick("LOCATION", "Address", "Location", "Street_Address")
    c_x = pick("X", "XCoord", "Longitude")
    c_y = pick("Y", "YCoord", "Latitude")

    out = []
    for r in rows:
        x = to_float(r.get(c_x)) if c_x else 0.0
        y = to_float(r.get(c_y)) if c_y else 0.0
        lat = lon = None
        if x and y:
            # NC State Plane feet -> lat/lon
            try:
                lat, lon = state_plane_to_latlon(x, y)
                # sanity: Charlotte area
                if not (34.5 < lat < 36.0 and -82.0 < lon < -79.5):
                    lat = lon = None
            except Exception:
                lat = lon = None

        out.append({
            "trees": to_float(r.get(c_trees)) if c_trees else 0.0,
            "project": (r.get(c_project) or "").strip() if c_project else "",
            "species": (r.get(c_species) or "").strip() if c_species else "",
            "date": (r.get(c_date) or "").strip() if c_date else "",
            "status": (r.get(c_status) or "").strip() if c_status else "",
            "address": (r.get(c_addr) or "").strip() if c_addr else "",
            "lat": lat,
            "lon": lon,
        })

    total = sum(x["trees"] for x in out)
    by_project = {}
    for x in out:
        k = x["project"] or "(blank)"
        by_project[k] = by_project.get(k, 0.0) + x["trees"]

    by_species = {}
    for x in out:
        k = x["species"] or "(blank)"
        by_species[k] = by_species.get(k, 0) + 1

    plotted = sum(1 for x in out if x["lat"] is not None)
    print(f"  rows: {len(out)}")
    print(f"  total trees: {total}")
    print(f"  by project: {by_project}")
    print(f"  reprojected to lat/lon: {plotted}/{len(out)}")

    write_csv(
        "tree_work_orders.csv", out,
        ["trees", "project", "species", "date", "status", "address", "lat", "lon"],
    )
    print("  wrote tree_work_orders.csv")

    return out, {
        "rows": len(out),
        "total_trees": total,
        "by_project": by_project,
        "by_species": by_species,
        "plotted": plotted,
    }


# ---------------------------------------------------------------------------
# Commitment half (proxy)
# ---------------------------------------------------------------------------

def load_commitments(cache):
    print("\nLoading land development cases (commitment proxy) ...")
    rows = fetch_csv(COMMERCIAL_URL)
    print(f"  raw rows: {len(rows)}")
    if not rows:
        return [], {}

    out = []
    addresses = []
    for r in rows:
        addr = (r.get("Address") or "").strip()
        out.append({
            "project_number": (r.get("ProjectNumber") or "").strip(),
            "project_name": (r.get("ProjectName") or "").strip(),
            "project_type": (r.get("ProjectType") or "").strip(),
            "status": (r.get("Status") or "").strip(),
            "status_date": (r.get("StatusDate") or "").strip(),
            "open_date": (r.get("OpenDate") or "").strip(),
            "parcel": (r.get("ParcelNumber") or "").strip(),
            "address": addr,
            "detail_url": (r.get("ProjectDetail") or "").strip(),
            "lat": None,
            "lon": None,
        })
        if addr:
            addresses.append(addr)

    geo = geocode_addresses(addresses, cache)
    for x in out:
        g = geo.get(x["address"])
        if g:
            x["lat"] = g["lat"]
            x["lon"] = g["lon"]

    by_status = {}
    for x in out:
        k = x["status"] or "(blank)"
        by_status[k] = by_status.get(k, 0) + 1

    by_type = {}
    for x in out:
        k = x["project_type"] or "(blank)"
        by_type[k] = by_type.get(k, 0) + 1

    plotted = sum(1 for x in out if x["lat"] is not None)
    print(f"  rows: {len(out)}")
    print(f"  geocoded: {plotted}/{len(out)}")

    write_csv(
        "tree_commitments.csv", out,
        ["project_number", "project_name", "project_type", "status",
         "status_date", "open_date", "parcel", "address", "detail_url", "lat", "lon"],
    )
    print("  wrote tree_commitments.csv")

    return out, {
        "rows": len(out),
        "by_status": by_status,
        "by_type": by_type,
        "geocoded": plotted,
        "note": "Land development cases, not heritage tree permits. Proxy only.",
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    today = date.today().isoformat()
    print(f"Loader run: {today}")

    cache = load_cache()
    deliveries, d_stats = load_deliveries()
    commitments, c_stats = load_commitments(cache)

    summary = {
        "generated": today,
        "module": "Trees: delivery vs commitment",
        "sources": {
            "delivery": {"title": WORK_ORDERS_TITLE, "url": WORK_ORDERS_URL},
            "commitment_proxy": {"title": COMMERCIAL_TITLE, "url": COMMERCIAL_URL},
            "commitment_actual": PERMIT_GAP,
        },
        "delivery": d_stats,
        "commitment_proxy": c_stats,
        "reported_figures": REPORTED,
        "gaps": [
            "Heritage tree removal permits are not published as open data; the commitment side is a proxy.",
            "Delivery records are concentrated in FY24; FY25 shows 4 trees.",
            "Reported figures come from prior reporting and are not re-verified here.",
        ],
    }

    with open("tree_module_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print("\nwrote tree_module_summary.json")

    with open("tree_module_data.js", "w", encoding="utf-8") as f:
        f.write("window.TREE_MODULE = ")
        json.dump({"summary": summary, "deliveries": deliveries, "commitments": commitments}, f)
        f.write(";\n")
    print("wrote tree_module_data.js")
    print("\nDone.")


if __name__ == "__main__":
    main()

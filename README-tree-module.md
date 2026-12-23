# Trees: Delivery vs Commitment — Charlotte

A two-part loader and interactive dashboard comparing what the City of Charlotte planted against what it required of land development. Built from City of Charlotte open data.

## What it does

- Loads **Plant Tree Cityworks Work Orders** (delivery: trees planted, 310 work orders, 491 trees)
- Reprojects work order X/Y from NC State Plane feet (EPSG:2264) to lat/lon
- Loads **Land Development Commercial Projects** (commitment proxy: 6,879 cases)
- Geocodes case addresses through the Census Bureau geocoder, cached to disk
- Writes a summary JSON and a dashboard data payload
- Builds a single-file interactive dashboard: charts, Leaflet map, filterable case table

## The gap it cannot close

Heritage tree removal permits (Unified Development Ordinance, June 2023 onward) are **not published as open data**. The commitment side of this module is a proxy — land development cases — not the permit record. The dashboard states this on its face rather than estimating around it. The actual record is held in Accela and requires a records request to the City of Charlotte.

Figures from prior reporting (2,390 heritage permits, $4.5M in mitigation fees, 838 permits requiring mitigation, 323 trees planted) are shown on the page **labelled as reported**, never as computed. This loader did not re-verify them.

## Requirements

- Python 3.10+
- No third-party packages; standard library only

## Quick start

```bash
python loader_tree_module.py
python build_tree_dashboard.py
```

Then open `tree_dashboard.html` in a browser. Keep it in the same folder as `tree_module_data.js`.

The first run geocodes ~6,700 addresses against the Census Bureau and takes several minutes. It caches to `geocode_cache.json`, so later runs finish in seconds.

## Files

| File | Role |
| --- | --- |
| `loader_tree_module.py` | Fetches both datasets, reprojects, geocodes, writes outputs |
| `build_tree_dashboard.py` | Generates `tree_dashboard.html` from the loader payload |
| `tree_dashboard.html` | The dashboard |
| `tree_module_data.js` | Data payload the dashboard reads |
| `tree_module_summary.json` | Every figure with provenance |
| `tree_work_orders.csv` | Deliveries, one row per work order |
| `tree_commitments.csv` | Land development cases, one row per case |
| `geocode_cache.json` | Address to coordinate cache |

## Outputs and what to commit

Commit the two scripts and this README. The generated files (`tree_dashboard.html`, `tree_module_data.js`, `tree_module_summary.json`, the CSVs, `geocode_cache.json`) are outputs — they can be regenerated and the cache is large. A `.gitignore` covering them is included.

## Limitations

- The commitment side is a proxy, not the permit record.
- Delivery records are concentrated in FY24 (487 trees); FY25 shows 4.
- The species field is largely blank in the published work order record.
- Map tiles are Esri World Street Map, free for this use and requiring no key. Leaflet is loaded from unpkg.
- Geocoding matched 3,409 of 6,879 case addresses; unmatched cases appear in the table but not on the map.

## License

MIT

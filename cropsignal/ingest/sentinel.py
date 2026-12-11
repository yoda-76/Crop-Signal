"""Per-district NDVI zonal statistics from the Copernicus Data Space Statistical API (FR-1, FR-2).
Credentials come from env vars CDSE_CLIENT_ID / CDSE_CLIENT_SECRET (NFR-6).
NOTE: not yet run against the live API; verify on the first fetch."""
import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import requests

from cropsignal.ndvi import INVALID_SCL, WATER_SCL

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
STATS_URL = "https://sh.dataspace.copernicus.eu/api/v1/statistics"
_BAD = list(INVALID_SCL) + [WATER_SCL]


def evalscript(cropland_class=None):
    if cropland_class is None:
        inp, s2, crop = '{bands:["B04","B08","SCL","dataMask"]}', "samples", "true"
        fn = "evaluatePixel(samples)"
    else:
        inp = '{datasource:"s2",bands:["B04","B08","SCL","dataMask"]},{datasource:"wc",bands:["Map"]}'
        s2, crop = "samples.s2[0]", f"samples.wc[0].Map == {cropland_class}"
        fn = "evaluatePixel(samples)"
    return f"""//VERSION=3
function setup() {{ return {{ input: [{inp}],
  output: [{{id:"ndvi",bands:1,sampleType:"FLOAT32"}},{{id:"dataMask",bands:1}}] }}; }}
const BAD = {json.dumps(_BAD)};
function {fn} {{
  const s = {s2};
  const ok = s.dataMask == 1 && BAD.indexOf(s.SCL) < 0 && ({crop}) && (s.B08 + s.B04) > 0;
  return {{ ndvi: [ok ? (s.B08 - s.B04) / (s.B08 + s.B04) : NaN], dataMask: [ok ? 1 : 0] }};
}}"""


def get_token():
    cid, sec = os.environ.get("CDSE_CLIENT_ID"), os.environ.get("CDSE_CLIENT_SECRET")
    if not cid or not sec:
        raise RuntimeError("Set CDSE_CLIENT_ID and CDSE_CLIENT_SECRET (see .env.example)")
    r = requests.post(TOKEN_URL, data={"grant_type": "client_credentials",
                                       "client_id": cid, "client_secret": sec}, timeout=60)
    r.raise_for_status()
    return r.json()["access_token"]


def _coords(g):
    c = g["coordinates"]
    while isinstance(c[0][0], list):
        c = [p for part in c for p in part]
    return c


def resolution_for(geometry, res, max_px=2400):
    """Configured resolution, coarsened just enough to stay under the API's 2500 px limit."""
    xs, ys = zip(*[(p[0], p[1]) for p in _coords(geometry)])
    return max(res, (max(xs) - min(xs)) / max_px, (max(ys) - min(ys)) / max_px)


def build_request(geometry, t0, t1, cfg_s):
    res = resolution_for(geometry, cfg_s["resolution_deg"])
    data = [{"type": "sentinel-2-l2a", "id": "s2",
             "dataFilter": {"maxCloudCoverage": cfg_s["max_scene_cloud"]}}]
    if not cfg_s.get("cropland_collection"):
        del data[0]["id"]  # single source: an id without a matching evalscript datasource is rejected
    else:
        data.append({"type": f"byoc-{cfg_s['cropland_collection']}", "id": "wc"})
    crop = cfg_s["cropland_class"] if cfg_s.get("cropland_collection") else None
    return {
        "input": {"bounds": {"geometry": geometry,
                             "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
                  "data": data},
        "aggregation": {"timeRange": {"from": f"{t0}T00:00:00Z", "to": f"{t1}T23:59:59Z"},
                        "aggregationInterval": {"of": "P1D"},
                        "evalscript": evalscript(crop),
                        "resx": res, "resy": res},
        "calculations": {"default": {}},
    }


def parse_response(district, js):
    rows = []
    for item in js.get("data", []):
        try:
            st = item["outputs"]["ndvi"]["bands"]["B0"]["stats"]
        except KeyError:
            continue
        n, nod = st.get("sampleCount", 0), st.get("noDataCount", 0)
        if not n:
            continue
        valid = n - nod
        rows.append({"district": district, "obs_date": item["interval"]["from"][:10],
                     "ndvi": st.get("mean") if valid else None,
                     "valid_px": valid, "invalid_frac": nod / n})
    return rows


def fetch_ndvi(cfg):
    """Fetch per district per year, caching each response by request hash."""
    from cropsignal.boundaries import load_districts
    cache = Path(cfg["paths"]["cache"]) / "ndvi"
    cache.mkdir(parents=True, exist_ok=True)
    geoms = load_districts(cfg)
    token, rows, manifest = None, [], []
    y0, y1 = int(cfg["date_from"][:4]), int(cfg["date_to"][:4])
    for d, geom in geoms.items():
        for y in range(y0, y1 + 1):
            t0 = max(f"{y}-01-01", cfg["date_from"]); t1 = min(f"{y}-12-31", cfg["date_to"])
            body = build_request(geom, t0, t1, cfg["sentinel"])
            key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
            f = cache / f"{d}_{y}_{key}.json"
            if not f.exists():
                token = token or get_token()
                r = requests.post(STATS_URL, json=body, timeout=600,
                                  headers={"Authorization": f"Bearer {token}"})
                if not r.ok:
                    raise RuntimeError(f"Statistics API {r.status_code} for {d} {y}: {r.text[:800]}")
                f.write_bytes(r.content)
            manifest.append({"district": d, "year": y, "file": f.name,
                             "sha256": hashlib.sha256(f.read_bytes()).hexdigest()})
            rows += parse_response(d, json.loads(f.read_text()))
    pd.DataFrame(manifest).to_csv(cache / "manifest.csv", index=False)
    return pd.DataFrame(rows)

"""District polygons from a GeoJSON file (FR-4). No GDAL needed."""
import json


def load_districts(cfg):
    p = cfg["paths"]
    fc = json.load(open(p["boundaries"], encoding="utf-8"))
    field, wanted = p["boundary_name_field"], {d.lower(): d for d in cfg["districts"]}
    out = {}
    for f in fc["features"]:
        name = str(f["properties"].get(field, "")).strip().lower()
        if name in wanted:
            out[wanted[name]] = f["geometry"]
    missing = set(cfg["districts"]) - set(out)
    if missing:
        raise ValueError(f"Districts not found in {p['boundaries']}: {sorted(missing)}")
    return out

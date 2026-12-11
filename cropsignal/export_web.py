"""Precompute backtests over a small settings grid and export one compact JSON for the website.
The website only looks results up; no analysis runs in the browser.
  python -m cropsignal.cli export-web --web-out ../portfolio/public/crop-health/results.json"""
import copy
import itertools
import json
import time
from pathlib import Path

import pandas as pd

from cropsignal import align, features
from cropsignal.cli import run_backtest
from cropsignal.ingest.prices import load_prices

GRID = {
    "scope": ["Both", "Indore", "Ujjain"],
    "model": ["logistic", "gbm"],
    "window": [2, 4, 8],       # NDVI change window, weeks
    "horizon": [2, 4, 8],      # prediction horizon, weeks
    "cloud": [0.5, 0.7, 0.9],  # max invalid-pixel share per image
}
DEFAULT = {"scope": "Both", "model": "logistic", "window": 4, "horizon": 4, "cloud": 0.7}


def _r(v, k=4):
    return None if v is None or v != v else round(float(v), k)


def _compact(res):
    t = res.get("test")
    if not t:
        return None
    m, b = t["model"], t["baseline"]
    return {
        "hit": _r(m["hit_rate"]), "base": _r(b["hit_rate"]), "prec": _r(m["precision"]), "rec": _r(m["recall"]),
        "ci": [_r(x) for x in t["model_hit_ci"]], "diff": [_r(x) for x in t["hit_diff_vs_baseline_ci"]],
        "sig": t["significant_vs_baseline"], "n": m["n"], "eff_n": t["effective_n"],
        "ret": {c: [_r(v["model_total"]), _r(v["baseline_total"]), v["trades"]] for c, v in t["returns"].items()},
        "seasons": [[s["season"], s["n"], _r(s["hit_rate"]), _r(s["baseline_hit"])] for s in t["by_season"]],
    }


def export_web(cfg, web_out):
    out = Path(cfg["paths"]["out"])
    ndvi_raw = pd.read_csv(out / "ndvi_by_date.csv")
    prices = load_prices(cfg)
    weeks = align.week_index(cfg["date_from"], cfg["date_to"])
    dm = {d: v["markets"] for d, v in cfg["districts"].items()}
    n, pr = cfg["ndvi"], cfg["prices"]
    wp = align.weekly_prices(prices, dm, weeks, pr["publication_lag_days"], pr["ffill_limit_weeks"])

    weekly_by_cloud, results, series = {}, {}, {"week": [w.strftime("%Y-%m-%d") for w in weeks], "price": {}, "ndvi": {}}
    for d in dm:
        series["price"][d] = [_r(v, 0) for v in wp[wp.district == d]["price"]]
    for c in GRID["cloud"]:
        wn = align.weekly_ndvi(ndvi_raw, weeks, n["publication_lag_days"], c, n["min_valid_px"], n["ffill_limit_weeks"])
        weekly_by_cloud[c] = wp.merge(wn, on=["district", "week"], how="left")
        series["ndvi"][str(c)] = {d: [_r(v, 3) for v in wn[wn.district == d]["ndvi"]] for d in dm}

    t0, keys = time.time(), list(itertools.product(*GRID.values()))
    for i, (scope, model, win, hor, cloud) in enumerate(keys):
        c = copy.deepcopy(cfg)
        c["backtest"].update(model=model, bootstrap_block=2 * hor, bootstrap_n=1000)
        c["features"].update(ndvi_change_weeks=win, horizon_weeks=hor)
        f = c["features"]
        feats = features.build_features(weekly_by_cloud[cloud], win, hor, f["dead_band"], f["season_start_month"])
        if scope != "Both":
            feats = feats[feats.district == scope]
        _, res = run_backtest(feats, c)
        results[f"{scope}|{model}|{win}|{hor}|{cloud}"] = _compact(res)
        if i % 20 == 0:
            print(f"{i + 1}/{len(keys)} runs, {time.time() - t0:.0f}s")

    payload = {
        "generated": time.strftime("%Y-%m-%d"),
        "commodity": cfg["commodity"], "state": cfg["state"],
        "date_from": cfg["date_from"], "date_to": cfg["date_to"],
        "grid": GRID, "default": DEFAULT,
        "costs": [str(x) for x in cfg["backtest"]["cost_levels"]],
        "dead_band": cfg["features"]["dead_band"],
        "results": results, "series": series,
    }
    p = Path(web_out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"wrote {p} ({p.stat().st_size / 1024:.0f} KB, {len(results)} runs)")

"""Command line: one command per stage (NFR-1).
  python -m cropsignal.cli fetch-ndvi | build | backtest | report | all  [--config config.yaml]"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from cropsignal import align, backtest, features, report


def load_config(path):
    return yaml.safe_load(open(path, encoding="utf-8"))


def _out(cfg):
    p = Path(cfg["paths"]["out"]); p.mkdir(parents=True, exist_ok=True); return p


def stage_fetch_ndvi(cfg):
    from cropsignal.ingest.sentinel import fetch_ndvi
    df = fetch_ndvi(cfg)
    df.to_csv(_out(cfg) / "ndvi_by_date.csv", index=False)
    print(f"ndvi rows: {len(df)}")


def stage_build(cfg):
    from cropsignal.ingest.prices import load_prices
    out = _out(cfg)
    weeks = align.week_index(cfg["date_from"], cfg["date_to"])
    n, pr, f = cfg["ndvi"], cfg["prices"], cfg["features"]
    wn = align.weekly_ndvi(pd.read_csv(out / "ndvi_by_date.csv"), weeks, n["publication_lag_days"],
                           n["max_invalid_frac"], n["min_valid_px"], n["ffill_limit_weeks"])
    dm = {d: v["markets"] for d, v in cfg["districts"].items()}
    wp = align.weekly_prices(load_prices(cfg), dm, weeks, pr["publication_lag_days"], pr["ffill_limit_weeks"])
    weekly = wp.merge(wn, on=["district", "week"], how="left")
    feats = features.build_features(weekly, f["ndvi_change_weeks"], f["horizon_weeks"],
                                    f["dead_band"], f["season_start_month"])
    feats.to_csv(out / "features.csv", index=False)
    print(f"feature rows: {len(feats)}, with NDVI: {feats['ndvi'].notna().sum()}")


def run_backtest(feats, cfg):
    b, f = cfg["backtest"], cfg["features"]
    seasons = sorted(feats["season"].unique())
    test_seasons = seasons[min(len(seasons) - 1, max(b["min_train_seasons"] + 1,
                                                       int(len(seasons) * b["dev_frac"]))):]
    dev = feats[~feats["season"].isin(test_seasons)]
    wf = lambda df, C: backtest.walk_forward(df, b["feature_cols"], f["horizon_weeks"], f["predict_months"],
                                             b["min_train_seasons"], b["model"], C, b["seed"])
    # tune on the development period only
    best_C, best_hit = None, -1.0
    for C in (b["logistic_C_grid"] if b["model"] == "logistic" else [1.0]):
        p = wf(dev, C)
        hit = backtest.classification(p["label"], p["pred"])["hit_rate"] if len(p) else float("nan")
        if not np.isnan(hit) and hit > best_hit:
            best_C, best_hit = C, hit
    best_C = best_C if best_C is not None else 1.0
    preds = wf(feats, best_C)
    test = preds[preds["season"].isin(test_seasons)] if len(preds) else preds
    res = {"config": {k: cfg[k] for k in ("commodity", "state", "districts", "date_from", "date_to")},
           "model": b["model"], "chosen_C": best_C, "dev_hit_rate": best_hit,
           "test_seasons": [int(s) for s in test_seasons]}
    if len(test):
        res["test"] = backtest.evaluate(test, f["horizon_weeks"], b["cost_levels"],
                                        b["bootstrap_block"], b["bootstrap_n"], b["seed"])
    return preds, res


def stage_backtest(cfg):
    out = _out(cfg)
    feats = pd.read_csv(out / "features.csv", parse_dates=["week"])
    preds, res = run_backtest(feats, cfg)
    preds.to_csv(out / "predictions.csv", index=False)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=float))
    print(json.dumps(res.get("test", {}).get("model", {}), indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["fetch-ndvi", "build", "backtest", "report", "export-web", "all"])
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--web-out", default="data/out/web/results.json")
    a = ap.parse_args()
    try:
        from dotenv import load_dotenv; load_dotenv()
    except ImportError:
        pass
    cfg = load_config(a.config)
    stages = {"fetch-ndvi": [stage_fetch_ndvi], "build": [stage_build], "backtest": [stage_backtest],
              "report": [report.write_report],
              "export-web": [lambda c: __import__("cropsignal.export_web", fromlist=["x"]).export_web(c, a.web_out)],
              "all": [stage_fetch_ndvi, stage_build, stage_backtest, report.write_report]}
    for s in stages[a.stage]:
        s(cfg)


if __name__ == "__main__":
    main()

"""Lagged features and target (FR-9). Features use only rows at or before week t;
the target (label) uses weeks t+1..t+H and is never a feature."""
import numpy as np
import pandas as pd


def build_features(weekly, ndvi_change_weeks, horizon, dead_band, season_start_month):
    """weekly columns: district, week, ndvi, price."""
    out = []
    for _, g in weekly.sort_values("week").groupby("district"):
        g = g.copy()
        p = g["price"]
        g["ndvi_chg"] = g["ndvi"] - g["ndvi"].shift(ndvi_change_weeks)
        g["ret_1"] = p / p.shift(1) - 1
        g["ret_4"] = p / p.shift(4) - 1
        fwd_mean = sum(p.shift(-k) for k in range(1, horizon + 1)) / horizon
        g["fwd_ret"] = fwd_mean / p - 1
        out.append(g)
    df = pd.concat(out, ignore_index=True)
    df["label"] = np.where(df["fwd_ret"] > dead_band, 1.0,
                           np.where(df["fwd_ret"] < -dead_band, 0.0, np.nan))
    df.loc[df["fwd_ret"].isna(), "label"] = np.nan
    wk = pd.to_datetime(df["week"])
    df["season"] = wk.dt.year + (wk.dt.month >= season_start_month).astype(int)
    df["month"] = wk.dt.month
    return df

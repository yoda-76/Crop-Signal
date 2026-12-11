"""Walk-forward backtest by season, baseline, costs and block-bootstrap CIs (FR-10..12)."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def make_model(kind, C=1.0, seed=42):
    if kind == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(alpha=1.0 / C, max_iter=1000))
    if kind == "gbm":
        return HistGradientBoostingClassifier(max_depth=2, max_iter=100, random_state=seed)
    raise ValueError(kind)


def baseline_pred(df):
    """Naive baseline: next month continues the last month's direction."""
    return (df["ret_4"] > 0).astype(float)


def walk_forward(df, feature_cols, horizon, predict_months, min_train_seasons, kind, C=1.0, seed=42):
    """Train on all earlier seasons (with a horizon-length embargo), predict each later season."""
    df = df.dropna(subset=feature_cols).copy()
    df["week"] = pd.to_datetime(df["week"])
    seasons = sorted(df["season"].unique())
    preds = []
    for s in seasons[min_train_seasons:]:
        test = df[(df["season"] == s) & df["month"].isin(predict_months) & df["fwd_ret"].notna()]
        if test.empty:
            continue
        cutoff = test["week"].min() - pd.Timedelta(weeks=horizon)  # label of a train row ends before test
        train = df[(df["season"] < s) & (df["week"] <= cutoff) & df["label"].notna()]
        if train["label"].nunique() < 2:
            continue
        m = make_model(kind, C, seed).fit(train[feature_cols], train["label"])
        t = test.copy()
        t["p_up"] = m.predict_proba(t[feature_cols])[:, 1]
        t["pred"] = (t["p_up"] > 0.5).astype(float)
        t["base"] = baseline_pred(t)
        preds.append(t)
    return pd.concat(preds, ignore_index=True) if preds else pd.DataFrame()


def classification(y, pred):
    m = y.notna()
    y, pred = y[m], pred[m]
    tp = ((pred == 1) & (y == 1)).sum()
    return {
        "n": int(m.sum()),
        "hit_rate": float((pred == y).mean()) if len(y) else float("nan"),
        "precision": float(tp / (pred == 1).sum()) if (pred == 1).sum() else float("nan"),
        "recall": float(tp / (y == 1).sum()) if (y == 1).sum() else float("nan"),
    }


def long_flat_returns(df, signal_col, cost, horizon):
    """Non-overlapping hypothetical trades: every `horizon`-th week per district,
    hold for the horizon when signal==1, pay round-trip `cost`. Returns per-trade series."""
    rows = []
    for _, g in df.sort_values("week").groupby("district"):
        g = g.iloc[::horizon]
        rows.append(np.where(g[signal_col] == 1, g["fwd_ret"] - cost, 0.0))
    return np.concatenate(rows) if rows else np.array([])


def block_bootstrap_ci(values, block, n_boot, seed, stat=np.mean, alpha=0.05):
    """Moving-block bootstrap CI of `stat` over an ordered series."""
    v = np.asarray(values, float)
    v = v[~np.isnan(v)]
    n = len(v)
    if n < block * 2:
        return [float("nan"), float("nan")]
    rng = np.random.default_rng(seed)
    starts = np.arange(n - block + 1)
    k = int(np.ceil(n / block))
    stats = []
    for _ in range(n_boot):
        idx = (rng.choice(starts, k)[:, None] + np.arange(block)).ravel()[:n]
        stats.append(stat(v[idx]))
    lo, hi = np.quantile(stats, [alpha / 2, 1 - alpha / 2])
    return [float(lo), float(hi)]


def evaluate(preds, horizon, cost_levels, block, n_boot, seed):
    p = preds.sort_values(["district", "week"])
    lab = p[p["label"].notna()]
    model_hit = (lab["pred"] == lab["label"]).astype(float).values
    base_hit = (lab["base"] == lab["label"]).astype(float).values
    diff_ci = block_bootstrap_ci(model_hit - base_hit, block, n_boot, seed)
    res = {
        "model": classification(p["label"], p["pred"]),
        "baseline": classification(p["label"], p["base"]),
        "model_hit_ci": block_bootstrap_ci(model_hit, block, n_boot, seed),
        "hit_diff_vs_baseline_ci": diff_ci,
        "effective_n": int(len(lab) // horizon),
        "significant_vs_baseline": bool(diff_ci[0] > 0) if not np.isnan(diff_ci[0]) else False,
        "returns": {},
    }
    for c in cost_levels:
        r_m = long_flat_returns(p, "pred", c, horizon)
        r_b = long_flat_returns(p, "base", c, horizon)
        res["returns"][str(c)] = {
            "model_total": float(r_m.sum()), "baseline_total": float(r_b.sum()),
            "model_mean_ci": block_bootstrap_ci(r_m, 2, n_boot, seed), "trades": int(len(r_m)),
        }
    res["by_season"] = [
        {"season": int(s), **{k: v for k, v in classification(g["label"], g["pred"]).items()},
         "baseline_hit": classification(g["label"], g["base"])["hit_rate"]}
        for s, g in p.groupby("season")
    ]
    return res

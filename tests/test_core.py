import numpy as np
import pandas as pd
import pytest

from cropsignal import align, backtest, features
from cropsignal.ndvi import compute_ndvi, valid_mask, zonal_ndvi


# ---- NDVI and masking (NFR-4)
def test_ndvi_values():
    out = compute_ndvi([0.5, 0.3, 0.0], [0.1, 0.3, 0.0])
    assert out[0] == pytest.approx(0.4 / 0.6)
    assert out[1] == 0
    assert np.isnan(out[2])


def test_cloud_and_cropland_mask():
    scl = np.array([4, 8, 9, 3, 6, 5])
    assert valid_mask(scl).tolist() == [True, False, False, False, False, True]
    crop = np.array([1, 1, 1, 1, 1, 0])
    assert valid_mask(scl, crop).tolist() == [True, False, False, False, False, False]


def test_zonal_drops_cloudy_date():
    nir, red = np.full(10, 0.5), np.full(10, 0.1)
    mean, n, inv = zonal_ndvi(nir, red, np.array([4] * 8 + [9] * 2))
    assert n == 8 and inv == pytest.approx(0.2) and mean == pytest.approx(0.4 / 0.6)
    mean, _, _ = zonal_ndvi(nir, red, np.array([4] * 2 + [9] * 8), max_invalid_frac=0.7)
    assert np.isnan(mean)


# ---- weekly alignment (causal)
WEEKS = align.week_index("2024-01-01", "2024-03-01")


def test_ndvi_respects_publication_lag_and_limit():
    obs = pd.DataFrame({"district": "A", "obs_date": ["2024-01-04"], "ndvi": [0.5],
                        "valid_px": [1000], "invalid_frac": [0.1]})
    w = align.weekly_ndvi(obs, WEEKS, lag_days=3, max_invalid_frac=0.7, min_valid_px=1, ffill_limit_weeks=2)
    s = w.set_index("week")["ndvi"]
    # obs 4 Jan available 7 Jan: not in week ending Fri 5 Jan, present in week ending 12 Jan
    assert np.isnan(s[pd.Timestamp("2024-01-05")])
    assert s[pd.Timestamp("2024-01-12")] == 0.5
    assert np.isnan(s[pd.Timestamp("2024-02-09")])  # staler than the limit


def test_prices_weekly_lag():
    p = pd.DataFrame({"date": ["2024-01-04", "2024-01-10"], "market": "M", "modal_price": [100.0, 110.0]})
    w = align.weekly_prices(p, {"A": ["M"]}, WEEKS, lag_days=2, ffill_limit_weeks=0)
    s = w.set_index("week")["price"]
    assert np.isnan(s[pd.Timestamp("2024-01-05")])  # 4 Jan + 2d = 6 Jan -> week ending 12 Jan
    assert s[pd.Timestamp("2024-01-12")] == 105.0


# ---- synthetic data helpers
def synth(seed=0, years=6):
    rng = np.random.default_rng(seed)
    weeks = align.week_index("2019-07-01", f"{2019 + years}-06-30")
    rows = []
    for d in ["A", "B"]:
        price = 2000 * np.exp(np.cumsum(rng.normal(0, 0.02, len(weeks))))
        ndvi = 0.4 + 0.2 * np.sin(np.arange(len(weeks)) / 52 * 2 * np.pi) + rng.normal(0, 0.02, len(weeks))
        rows.append(pd.DataFrame({"district": d, "week": weeks, "price": price, "ndvi": ndvi}))
    return pd.concat(rows, ignore_index=True)


def feats_of(weekly):
    return features.build_features(weekly, 4, 4, 0.005, 7)


# ---- look-ahead safety (NFR-5)
def test_features_unchanged_when_future_changes():
    w = synth()
    cut = pd.Timestamp("2022-03-04")
    w2 = w.copy()
    fut = w2["week"] > cut
    w2.loc[fut, ["price", "ndvi"]] *= 1.5
    cols = ["ndvi", "ndvi_chg", "ret_1", "ret_4"]
    a, b = feats_of(w), feats_of(w2)
    m = a["week"] <= cut
    pd.testing.assert_frame_equal(a.loc[m, cols], b.loc[m, cols])


def test_predictions_unchanged_when_future_changes():
    cols = ["ndvi_chg", "ndvi", "ret_1", "ret_4"]
    w = synth()
    w2 = w.copy()
    w2.loc[w2["week"] > pd.Timestamp("2023-06-30"), "price"] *= 2  # after end of season 2023
    run = lambda f: backtest.walk_forward(f, cols, 4, [1, 2, 3, 4, 5], 2, "logistic")
    a, b = run(feats_of(w)), run(feats_of(w2))
    a, b = a[a["season"] <= 2023], b[b["season"] <= 2023]
    assert len(a) > 0
    np.testing.assert_allclose(a["p_up"].values, b["p_up"].values)


def test_embargo_train_labels_end_before_test():
    f = feats_of(synth())
    preds = backtest.walk_forward(f, ["ndvi_chg", "ret_4"], 4, [1, 2, 3, 4, 5], 2, "logistic")
    assert set(preds["season"]) <= set(range(2022, 2026))


# ---- costs and bootstrap
def test_long_flat_cost_math():
    df = pd.DataFrame({"district": "A", "week": pd.date_range("2024-01-05", periods=8, freq="W-FRI"),
                       "fwd_ret": [0.05, 9, 9, 9, -0.02, 9, 9, 9], "pred": [1, 1, 1, 1, 0, 1, 1, 1]})
    r = backtest.long_flat_returns(df, "pred", cost=0.01, horizon=4)
    np.testing.assert_allclose(r, [0.04, 0.0])  # non-overlapping; flat when pred=0


def test_bootstrap_deterministic_and_contains_mean():
    v = np.r_[np.ones(30), np.zeros(30)]
    c1 = backtest.block_bootstrap_ci(v, 4, 500, seed=1)
    c2 = backtest.block_bootstrap_ci(v, 4, 500, seed=1)
    assert c1 == c2 and c1[0] < 0.5 < c1[1]


def test_evaluate_runs_and_false_positive_rate_is_low():
    """Calibration: on random walks (no signal) the verdict should rarely say 'significant'."""
    sig = 0
    for seed in range(10):
        f = feats_of(synth(seed=seed))
        preds = backtest.walk_forward(f, ["ndvi_chg", "ndvi", "ret_1", "ret_4"], 4, [1, 2, 3, 4, 5], 2, "logistic")
        res = backtest.evaluate(preds, 4, [0.01, 0.03], 8, 300, 42)
        assert res["effective_n"] > 0 and "0.01" in res["returns"]
        sig += res["significant_vs_baseline"]
    assert sig <= 2

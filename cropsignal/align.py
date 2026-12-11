"""Weekly alignment by availability date (FR-8). Everything here is causal:
a weekly value only uses rows whose availability date is <= the week end."""
import pandas as pd


def week_index(date_from, date_to):
    return pd.date_range(pd.Timestamp(date_from), pd.Timestamp(date_to), freq="W-FRI")


def _asof(obs, weeks, value_col, limit_weeks):
    """Last available value at each week end, ignoring values older than the limit."""
    left = pd.DataFrame({"week": weeks})
    obs = obs.dropna(subset=[value_col]).sort_values("avail")
    out = pd.merge_asof(left, obs[["avail", value_col]], left_on="week", right_on="avail",
                        direction="backward",
                        tolerance=pd.Timedelta(weeks=limit_weeks, days=6))
    return out.set_index("week")[value_col]


def weekly_ndvi(ndvi, weeks, lag_days, max_invalid_frac, min_valid_px, ffill_limit_weeks):
    """ndvi columns: district, obs_date, ndvi, valid_px, invalid_frac."""
    df = ndvi.copy()
    df["obs_date"] = pd.to_datetime(df["obs_date"])
    df = df[(df["invalid_frac"] <= max_invalid_frac) & (df["valid_px"] >= min_valid_px)]
    df["avail"] = df["obs_date"] + pd.Timedelta(days=lag_days)
    parts = []
    for d, g in df.groupby("district"):
        s = _asof(g, weeks, "ndvi", ffill_limit_weeks)
        parts.append(pd.DataFrame({"district": d, "week": s.index, "ndvi": s.values}))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["district", "week", "ndvi"])


def weekly_prices(prices, district_markets, weeks, lag_days, ffill_limit_weeks):
    """prices columns: date, market, modal_price. Weekly = median across a district's
    markets of the mean modal price available during the week, forward-filled with a limit."""
    df = prices.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["avail"] = df["date"] + pd.Timedelta(days=lag_days)
    # assign to the first week end >= availability date
    df["week"] = df["avail"].dt.to_period("W-FRI").dt.end_time.dt.normalize()
    parts = []
    for d, markets in district_markets.items():
        g = df[df["market"].isin(markets)]
        per_mkt = g.groupby(["week", "market"])["modal_price"].mean().unstack("market")
        s = per_mkt.median(axis=1).reindex(weeks)
        if ffill_limit_weeks > 0:
            s = s.ffill(limit=ffill_limit_weeks)
        parts.append(pd.DataFrame({"district": d, "week": weeks, "price": s.values}))
    return pd.concat(parts, ignore_index=True)

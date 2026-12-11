"""Load raw mandi prices (FR-3) into the standard schema: date, market, modal_price.
The raw CSV comes from the chosen source (CEDA Ashoka mirror or data.gov.in);
column names are mapped in config.prices.columns."""
import pandas as pd


def load_prices(cfg):
    cols = cfg["prices"]["columns"]
    raw = pd.read_csv(cfg["paths"]["prices_csv"])
    df = pd.DataFrame({
        "date": pd.to_datetime(raw[cols["date"]], dayfirst=True, errors="coerce"),
        "market": raw[cols["market"]].astype(str).str.strip(),
        "modal_price": pd.to_numeric(raw[cols["modal_price"]], errors="coerce"),
    })
    if cols.get("commodity") and cols["commodity"] in raw:
        df = df[raw[cols["commodity"]].astype(str).str.lower().str.contains(cfg["commodity"].lower())]
    markets = {m for d in cfg["districts"].values() for m in d["markets"]}
    df = df[df["market"].isin(markets)].dropna()
    df = df[df["modal_price"] > 0]
    return df.sort_values(["market", "date"]).reset_index(drop=True)

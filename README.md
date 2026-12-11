# Crop health signal

Research question: does a 4-week change in cropland NDVI predict the direction of next month's
wheat mandi price in Indore and Ujjain (Madhya Pradesh)? See `Crop health signal requirements.md`.

## Setup (Windows or Linux, Python 3.11+)

```
python -m venv .venv
.venv/Scripts/activate        # Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in Copernicus OAuth client id/secret
pytest -q
```

## Inputs you provide (all under `data/`, gitignored)

| File | What | Where to get it |
| --- | --- | --- |
| `data/boundaries/mp_districts.geojson` | District polygons, EPSG:4326, name in `district` property | datameet maps or GADM level 2 |
| `data/raw/prices.csv` | Daily mandi prices: date, market, commodity, modal_price | CEDA Ashoka Agmarknet mirror or data.gov.in (map column names in `config.yaml`) |

## Run

```
python -m cropsignal.cli fetch-ndvi   # Copernicus Statistical API -> data/out/ndvi_by_date.csv (cached)
python -m cropsignal.cli build        # weekly alignment + features -> features.csv
python -m cropsignal.cli backtest     # walk-forward backtest -> predictions.csv, results.json
python -m cropsignal.cli report       # report.html + ndvi_vs_price.png
python -m cropsignal.cli all
python -m cropsignal.cli export-web --web-out ../portfolio/public/crop-health/results.json   # 162-setting grid for the website (~1 min)
```

## Method in brief

- Everything is indexed by **availability date** (observation + publication lag); gaps are forward-filled only.
- Walk-forward by season, with a 4-week embargo between training labels and the test season.
- Hyperparameters tuned on the earliest 60% of seasons; later seasons are the untouched test.
- Hit-rate and return CIs use a moving-block bootstrap (8-week blocks), checked to give
  about a 5% false-positive rate on random-walk data (`tests/test_core.py`).
- "Return" is a hypothetical long/flat score at 1% and 3% round-trip cost; mandi prices are not tradable.

## Limitations

See the requirements doc. Notably: about 7 seasons give only ~35 independent observations,
so only a strong effect can show up as significant.

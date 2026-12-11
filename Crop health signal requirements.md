# Crop health signal requirements

Dec 11, 2026 · @yoda

## Overview

The project tests whether satellite crop-health data, measured as NDVI, helps predict short-term moves in one agricultural commodity price in India. The question is research, not a trading system. A good result is an honest backtest with a clear answer, whether positive, negative, or weak.

- Research question: does a change in regional NDVI over the past 4 weeks predict the direction of the next month's mandi price?
- Commodity: **wheat (rabi)** in **Madhya Pradesh**, districts **Indore and Ujjain**. Chosen because the rabi season has low cloud cover and MP has more private trade than Punjab/Haryana, where MSP procurement pins mandi prices. Sugarcane (FRP-set price), paddy and cotton (monsoon cloud) were rejected.
- Target: the sign of (mean modal price over weeks t+1..t+4) − (modal price in week t), aggregated across the configured mandis. Changes smaller than a configured dead-band (default 0.5%) count as "flat" and are excluded from hit rate.
- Success means a reproducible pipeline, a backtest with a strict time split, and a written result that states its limits.

## Scope

**In scope for version one**

- One commodity, one state (two districts, pooled as a panel), one growing season per year. Backtest range about 2019–2026.
- Sentinel-2 L2A NDVI per district per date, restricted to cropland pixels (ESA WorldCover cropland class), fetched as zonal statistics through the Copernicus Data Space Statistical API rather than full-tile downloads.
- Weekly mandi prices from Agmarknet for the same commodity and markets.
- A simple model (ridge regression or gradient boosting) and a naive baseline.
- A backtest with a strict time split and transaction costs.
- Unit tests and a README.
- A static HTML report generated from the pipeline's results JSON. The pipeline itself runs from the command line.

**Out of scope**

- Live trading, broker integration, or position sizing.
- Futures or options prices. Agmarknet records physical mandi prices only.
- Deep learning, multiple crops, or more than two states.
- Weather, rainfall, and policy data. These are noted as future inputs.

## Users and use cases

| User | Use case | What they need |
| --- | --- | --- |
| Project owner (you) | Run the pipeline end to end and rerun it with new data | One command per stage, documented setup |
| Reviewer or interviewer | Check the result and the method | Clear README, reproducible results, and the backtest report |
| Future collaborator | Extend to another crop or state | Config-driven crop, state, and date range |

## Data sources

| Source | Content | Access | Coverage and gaps |
| --- | --- | --- | --- |
| Copernicus Data Space (Sentinel-2 L2A) | Multispectral images, 10 m resolution for bands used here | Free after registration; usage quotas apply | Revisit about every 5 days. Monsoon cloud cover leaves gaps. History starts about 2015–2017. |
| Agmarknet (mandi prices) | Daily min, max, and modal prices per market and variety | Free public portal; no confirmed official API | Historical download may be slow. Licence unclear on some mirrors. |
| Agmarknet arrivals | Daily arrival quantities per market | Same as above | Optional input for version two. |
| ESA WorldCover 10 m | Land cover, used as cropland mask | Free, CC BY 4.0 | 2020 and 2021 maps; assumed stable over the backtest. |
| District boundaries (datameet / GADM) | District polygons | datameet: open; GADM: non-commercial | Check licence before publishing. |
| District-to-mandi mapping | Which mandis belong to each district | Maintained by hand in the config | Indore, Ujjain mandis to start. |

**Source checks before build**

- [ ] Register on the Copernicus Data Space and download one month of Sentinel-2 for one district.
- [x] Pulled 2019-01 to 2025-10 daily wheat prices for Indore and Ujjain from CEDA (about 260–360 days a year per district).
- [x] Price variation check passed: 4-week-ahead return std about 4% in Jan–May, labels balanced (about 43% up / 13% flat / 44% down). In Apr–Jun, 34–47% of weeks are within 3% of MSP: partly pinned, but not enough to rule out a signal.
- [ ] Confirm the licence terms for the price data before any publication.

Sources seen in research: [Copernicus Data Space terms](https://dataspace.copernicus.eu/node/10), [USGS note on Sentinel-2 access](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-sentinel-2), [Agmarknet CEDA mirror](https://agmarknet.ceda.ashoka.edu.in/README.html), [data.gov.in mandi dataset](https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi).

## Functional requirements

**Ingestion**

- FR-1: The system requests per-district, cropland-masked NDVI statistics (mean, valid-pixel count, cloud fraction) from the Copernicus Data Space Statistical API for the configured date range.
- FR-2: The system caches each API response with its request parameters, date, and checksum, and never re-requests a cached item.
- FR-3: The system downloads Agmarknet prices for the configured commodity, state, and markets.

**Processing**

- FR-4: The system uses district polygons from a configured boundary file (EPSG:4326) as the zones for the statistics request.
- FR-5: The system computes NDVI as (NIR − Red) / (NIR + Red) for each pixel.
- FR-6: The system masks cloudy pixels using the scene classification band (SCL), masks non-cropland pixels, and drops dates with cloud cover above a configured threshold.
- FR-7: The system averages NDVI over cropland pixels per district per date and writes a table.

**Alignment and features**

- FR-8: The system aligns NDVI and prices to a weekly index by **availability date** (observation date plus a configured publication lag: 3 days for Sentinel-2, 2 days for prices), using only data available on or before each date. Gaps are filled forward only, up to a configured limit; no interpolation uses later points.
- FR-9: The system builds lagged features, such as the 4-week NDVI change and the prior price change.

**Modelling and backtest**

- FR-10: The system trains a naive baseline (last price direction) and one model on the training period only.
- FR-11: The system evaluates both on a held-out period that is later than all training data.
- FR-12: The system reports hit rate, precision, recall, and return after transaction costs, with the cost assumption stated.

**Outputs**

- FR-13: The system writes a CSV of features, predictions, and results.
- FR-14: The system generates one map of NDVI for a chosen date and one chart of NDVI against price.
- FR-15: The system writes a results JSON and a static HTML report showing all FR-12 metrics, confidence intervals, a significance verdict, per-season results, and the cost levels used.

## Non-functional requirements

| ID | Area | Requirement | How it is checked |
| --- | --- | --- | --- |
| NFR-1 | Reproducibility | One config file sets crop, states, dates, and thresholds. Same config and data give the same output. | Rerun with a fixed seed and compare output hashes. |
| NFR-2 | Latency | Feature build for the full date range takes under 10 seconds from cache. Model inference per district-week takes under 100 ms. | Timed benchmark script, results in the README. |
| NFR-3 | Platform | Runs on Windows and Linux with Python 3.11 or later; library versions pinned. | Clean virtual environment install from the pinned requirements file. |
| NFR-4 | Testing | Unit tests cover NDVI, cloud masking, weekly alignment, and cost math. | pytest passes in CI or locally. |
| NFR-5 | Look-ahead safety | No feature uses data dated after the prediction date. | A test that shifts future rows and checks predictions do not change. |
| NFR-6 | Credentials | Copernicus and data.gov.in credentials are read from environment variables (`.env`, gitignored), never committed. | Repo scan before publishing. |
| NFR-7 | Documentation | README covers setup, run steps, data sources, and limitations. | Reviewed against a fresh setup. |

Note: the latency targets are proposed, not measured. Adjust after the first benchmark.

## Backtest method

1. **Walk-forward by season.** For each season from the third onwards, train on all earlier seasons and predict that season. Hyperparameters are tuned only on the earliest 60% of seasons (development period); the remaining seasons are the untouched test period. Districts are pooled as a panel to increase sample size. Feature scaling is fitted on training rows only.
2. **Baseline.** Predict next-month direction from the last observed price direction. The model must beat this to count as a result.
3. **Model.** Logistic (ridge-penalised) regression or gradient boosting on NDVI change and price lags. Tune only on the development period.
4. **Costs.** Mandi prices are not tradable and physical wheat cannot be shorted. "Return" is a hypothetical **long/flat** score: hold for 4 weeks when the model predicts up. Apply round-trip costs of **1% and 3%** (mandi fee, commission, storage).
5. **Reporting.** Show hit rate, precision, recall, and cumulative return on the test period. Confidence intervals use a **moving-block bootstrap** (block = 8 weeks, 2× horizon) because features and targets both overlap; this block size gave about a 5% false-positive rate on random-walk data. Say plainly if the result is not significant, and state the effective number of independent observations.
6. **Seasonality check.** Report results per crop season, so one good season does not drive the conclusion.

Not allowed: refitting on the test period, choosing features after seeing test results, or reporting only the best run.

## Milestones

Four weeks, part-time. Each step has a gate that must pass before the next starts.

1. **Week 1: data.** Download one month of Sentinel-2 and three years of prices. Gate: both load cleanly and cover the chosen district.
2. **Week 2: processing.** Clip, mask, and compute NDVI. Build the weekly table. Gate: NDVI map and table pass the unit tests.
3. **Week 3: model and backtest.** Train on the training period and run the strict test. Gate: results and baseline are written up with the look-ahead test passing.
4. **Week 4: finish.** Clean up code, complete the README, and write the results note. Gate: acceptance criteria below are all met.

## Risks

| Risk | Likelihood | Effect | Mitigation |
| --- | --- | --- | --- |
| Cloud removes images | Low (rabi) | Missing NDVI weeks | Forward-fill only, with a limit, and drop weeks with too little data. |
| Too few independent samples | High | Wide CIs, no conclusion | Panel pooling, walk-forward, block bootstrap; report effective n. |
| Prices pinned at MSP | Medium | No signal possible | Check price variance in week 1; switch market if needed. |
| Price history too short or patchy | Medium | Weak backtest | Check coverage before build. Switch commodity or market if needed. |
| Sentinel-2 quota or download limits | Medium | Slow progress | Download small areas, cache every file. |
| Signal is weak or zero | High | Negative result | Report it honestly. The baseline comparison is the test. |
| Look-ahead bias | Medium | Inflated results | Strict time split and the shift test in NFR-5. |
| Mandi prices do not match tradable contracts | High | Limited trading use | Out of scope for version one. Note it in the result. |
| Data licence unclear | Low | Cannot publish | Confirm terms before publishing. |

## Acceptance criteria

- [ ] AC-1: All functional requirements FR-1 to FR-15 pass their checks.
- [ ] AC-2: All non-functional requirements NFR-1 to NFR-7 pass, with latency measured and reported.
- [ ] AC-3: A fresh clone runs end to end from the README on a clean Linux machine.
- [ ] AC-4: The backtest reports the baseline, the model, costs, and confidence intervals.
- [ ] AC-5: The result note states the answer to the research question, including if it is negative.
- [ ] AC-6: No credentials, raw data dumps, or licence-restricted files are in the repository.

## Open questions

- [x] Commodity: wheat. State: Madhya Pradesh. Districts: Indore, Ujjain.
- [x] Date range: 2019-01-01 to 2025-10-31 (limited by price data).
- [x] Research-only; return is a hypothetical long/flat score.
- [x] Python 3.11+, Windows and Linux.
- [x] Price source: CEDA Ashoka API (`/api/prices`, district-level daily min/max/modal, averaged over the district's mandis). Data runs 2019-01-01 to 2025-10-30, so the backtest ends with the 2025 season.
- [ ] CEDA licence/terms: no terms page found (README and About pages return 404). Ask CEDA before publishing any results or data.
- [ ] WorldCover cropland mask: the Sentinel Hub collection ID is `0b940c63-45dd-4e6b-8019-c3660b81b884` (band `Map`, cropland = 40), now set in the config. It is documented for services.sentinel-hub.com, not for Copernicus Data Space, so the first `fetch-ndvi` run will show whether CDSE serves it. If not, use CDSE openEO (`ESA_WORLDCOVER_10M_2021_V2`) or a local mask from the public WorldCover files.

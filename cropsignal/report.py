"""Static HTML report in the project's UI design, filled from pipeline outputs (FR-14, FR-15).
Everything is read from data/out; the page has no server and no run button."""
import html
import json
import time
from pathlib import Path

import pandas as pd

CSS = """
:root{--bg:#f6f7f4;--panel:#fff;--ink:#1d2320;--muted:#6b736e;--line:#dfe3de;--accent:#2f6f4e;--accent-soft:#e3efe8;--warn:#8a5a00;--warn-soft:#fbf3e2}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink);font-size:14px}
header{padding:16px 24px;border-bottom:1px solid var(--line);background:var(--panel);display:flex;align-items:center;justify-content:space-between;gap:12px}
header h1{font-size:16px;margin:0;font-weight:600}.tag{font-size:12px;padding:4px 8px;border-radius:4px;color:var(--muted);background:#eef1ee}
.layout{display:grid;grid-template-columns:280px 1fr;min-height:calc(100vh - 57px)}
aside{background:var(--panel);border-right:1px solid var(--line);padding:20px}main{padding:20px 24px;display:flex;flex-direction:column;gap:16px;min-width:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px}
.card h2{font-size:13px;margin:0 0 12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
dl{margin:0}dt{font-size:12px;color:var(--muted);margin-top:12px}dd{margin:2px 0 0;font-weight:500}
.stages{display:grid;grid-template-columns:repeat(5,1fr);gap:8px}.stage{border:1px solid var(--accent);border-radius:8px;padding:10px;font-size:12px}
.stage b{display:block;margin-bottom:4px;font-size:13px}.stage .state{color:var(--accent)}.stage .d{color:var(--muted);display:block;margin-top:4px}
.stage.missing{border-color:var(--line)}.stage.missing .state{color:var(--muted)}
.verdict{border-radius:10px;padding:14px 16px;font-size:15px;border:1px solid}
.verdict.neg{background:var(--warn-soft);border-color:#ecd9b0;color:#5c3d00}.verdict.pos{background:var(--accent-soft);border-color:#b9d6c5;color:#1f4d36}
.verdict small{display:block;margin-top:4px;font-size:12px;opacity:.85}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.metric .v{font-size:22px;font-weight:600;margin-top:4px}
.metric .k{font-size:12px;color:var(--muted)}.metric .s{font-size:12px;color:var(--muted);margin-top:2px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:500;font-size:12px}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr.hi td{background:var(--accent-soft)}.note{font-size:12px;color:var(--muted);margin-top:8px}
.chart-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
select{padding:5px 8px;border:1px solid var(--line);border-radius:6px;font:inherit;background:#fff}
.legend{font-size:12px;color:var(--muted);display:flex;gap:16px}.legend i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:5px}
svg text{font-size:11px;fill:var(--muted)}
@media (max-width:900px){.layout{grid-template-columns:1fr}.stages,.metrics{grid-template-columns:repeat(2,1fr)}}
"""

JS = """
const D = JSON.parse(document.getElementById('series').textContent);
const sel = document.getElementById('district'), svg = document.getElementById('chart');
Object.keys(D.series).forEach(d => sel.add(new Option(d, d)));
function draw(name) {
  const s = D.series[name], n = s.week.length, W = Math.max(svg.clientWidth, 400), H = 260, L = 44, R = 52, T = 14, B = 28;
  const x = i => L + i / (n - 1) * (W - L - R);
  const fin = a => a.filter(v => v !== null);
  const rng = a => { const f = fin(a); const lo = Math.min(...f), hi = Math.max(...f), p = (hi - lo) * 0.05 || 1; return [lo - p, hi + p]; };
  const [n0, n1] = rng(s.ndvi), [p0, p1] = rng(s.price);
  const yN = v => H - B - (v - n0) / (n1 - n0) * (H - T - B), yP = v => H - B - (v - p0) / (p1 - p0) * (H - T - B);
  const path = (a, y) => { let d = '', pen = false; a.forEach((v, i) => { if (v === null) { pen = false; return; } d += (pen ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(v).toFixed(1); pen = true; }); return d; };
  let g = '';
  for (let k = 0; k <= 4; k++) {
    const yy = T + k * (H - T - B) / 4, nv = n1 - k * (n1 - n0) / 4, pv = p1 - k * (p1 - p0) / 4;
    g += `<line x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="#eef1ee"/>`;
    g += `<text x="${L - 6}" y="${yy + 4}" text-anchor="end">${nv.toFixed(2)}</text><text x="${W - R + 6}" y="${yy + 4}">${Math.round(pv)}</text>`;
  }
  s.week.forEach((w, i) => { if (w.slice(5, 7) === '01' && i > 0 && s.week[i - 1].slice(5, 7) !== '01')
    g += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${w.slice(0, 4)}</text><line x1="${x(i)}" x2="${x(i)}" y1="${H - B}" y2="${H - B + 4}" stroke="#b3bab5"/>`; });
  const mark = (w, label) => { const i = s.week.indexOf(w); if (i < 0) return '';
    return `<line x1="${x(i)}" x2="${x(i)}" y1="${T}" y2="${H - B}" stroke="#8a948e" stroke-dasharray="4 4"/><text x="${x(i) + 4}" y="${T + 10}">${label}</text>`; };
  g += mark(D.marks.pred_start, 'predictions start') + mark(D.marks.test_start, 'test period');
  g += `<path d="${path(s.ndvi, yN)}" fill="none" stroke="#2f6f4e" stroke-width="1.6"/>`;
  g += `<path d="${path(s.price, yP)}" fill="none" stroke="#b5651d" stroke-width="1.6" opacity=".85"/>`;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.innerHTML = g;
}
sel.addEventListener("change", () => draw(sel.value)); window.addEventListener("resize", () => draw(sel.value)); draw(sel.value);
"""


def _pct(v, signed=False):
    if v is None or v != v:
        return "—"
    return f"{v * 100:+.1f}%" if signed else f"{v * 100:.1f}%"


def _ci(c):
    return "—" if not c or c[0] != c[0] else f"{_pct(c[0])} to {_pct(c[1])}"


def _stage(name, ok, detail):
    cls = "stage" if ok else "stage missing"
    return (f'<div class="{cls}"><b>{name}</b><span class="state">{"Done" if ok else "Not run"}</span>'
            f'<span class="d">{html.escape(detail)}</span></div>')


def _mtime(p):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime)) if p.exists() else ""


def write_report(cfg):
    out = Path(cfg["paths"]["out"])
    res = json.loads((out / "results.json").read_text())
    feats = pd.read_csv(out / "features.csv", parse_dates=["week"])
    preds_p, ndvi_p = out / "predictions.csv", out / "ndvi_by_date.csv"
    preds = pd.read_csv(preds_p, parse_dates=["week"]) if preds_p.exists() else pd.DataFrame()
    ndvi_raw = pd.read_csv(ndvi_p) if ndvi_p.exists() else pd.DataFrame()
    t, b, f = res.get("test"), cfg["backtest"], cfg["features"]
    usable = int((ndvi_raw["invalid_frac"] <= cfg["ndvi"]["max_invalid_frac"]).sum()) if len(ndvi_raw) else 0
    n_prices = int(feats["price"].notna().sum())

    # stages
    stages = "".join([
        _stage("1. Ingest", len(ndvi_raw) > 0, f"{len(ndvi_raw)} NDVI dates, {n_prices} price weeks"),
        _stage("2. Process", usable > 0, f"{usable} dates pass cloud filter"),
        _stage("3. Align", len(feats) > 0, f"{len(feats)} district-weeks, {int(feats['ndvi'].notna().sum())} with NDVI"),
        _stage("4. Model", len(preds) > 0, f"{res['model']}, C={res['chosen_C']}"),
        _stage("5. Backtest", bool(t), f"{t['model']['n']} test weeks" if t else "no test rows"),
    ])

    # verdict + metrics
    if t:
        m, base = t["model"], t["baseline"]
        sig = t["significant_vs_baseline"]
        verdict = (f'<div class="verdict {"pos" if sig else "neg"}"><b>'
                   + ("NDVI model beats the baseline." if sig else
                      "No reliable signal: the NDVI model does not beat the baseline.")
                   + f'</b><small>Hit-rate difference vs baseline, 95% CI: {_ci(t["hit_diff_vs_baseline_ci"])}. '
                   f'Effective independent observations: {t["effective_n"]}. '
                   f'Test seasons: {", ".join(str(s["season"]) for s in t["by_season"])}.</small></div>')
        lo_cost = str(min(b["cost_levels"])) if str(min(b["cost_levels"])) in t["returns"] else next(iter(t["returns"]))
        r = t["returns"][lo_cost]
        metrics = f"""
<div class="metric"><div class="k">Model hit rate</div><div class="v">{_pct(m['hit_rate'])}</div><div class="s">95% CI {_ci(t['model_hit_ci'])}</div></div>
<div class="metric"><div class="k">Baseline hit rate</div><div class="v">{_pct(base['hit_rate'])}</div><div class="s">last-month direction</div></div>
<div class="metric"><div class="k">Precision / recall (up)</div><div class="v">{_pct(m['precision'])} / {_pct(m['recall'])}</div><div class="s">baseline {_pct(base['precision'])} / {_pct(base['recall'])}</div></div>
<div class="metric"><div class="k">Return after {_pct(float(lo_cost))} cost</div><div class="v">{_pct(r['model_total'], True)}</div><div class="s">baseline {_pct(r['baseline_total'], True)}, {r['trades']} trades</div></div>"""
        rets = "".join(
            f"<tr><td>{_pct(float(c))}</td><td class=num>{v['trades']}</td><td class=num>{_pct(v['model_total'], True)}</td>"
            f"<td class=num>{_pct(v['baseline_total'], True)}</td><td class=num>{_ci(v['model_mean_ci'])}</td></tr>"
            for c, v in t["returns"].items())
        best = max(t["by_season"], key=lambda s: s["hit_rate"] if s["hit_rate"] == s["hit_rate"] else -1)
        seasons = "".join(
            f"<tr{' class=hi' if s is best and len(t['by_season']) > 1 else ''}><td>{s['season']}</td>"
            f"<td class=num>{s['n']}</td><td class=num>{_pct(s['hit_rate'])}</td><td class=num>{_pct(s['baseline_hit'])}</td>"
            f"<td class=num>{_pct(s['precision'])}</td><td class=num>{_pct(s['recall'])}</td></tr>" for s in t["by_season"])
    else:
        verdict = '<div class="verdict neg"><b>No test predictions.</b><small>Check data coverage.</small></div>'
        metrics = rets = seasons = ""
        best = None

    # chart data
    series = {}
    for d, g in feats.sort_values("week").groupby("district"):
        series[d] = {"week": g["week"].dt.strftime("%Y-%m-%d").tolist(),
                     "ndvi": [None if v != v else round(float(v), 4) for v in g["ndvi"]],
                     "price": [None if v != v else round(float(v), 1) for v in g["price"]]}
    wk = lambda df: df["week"].min().strftime("%Y-%m-%d") if len(df) else ""
    marks = {"pred_start": wk(preds),
             "test_start": wk(preds[preds["season"].isin(res["test_seasons"])]) if len(preds) else ""}
    data = json.dumps({"series": series, "marks": marks}).replace("</", "<\\/")

    c = res["config"]
    dists = ", ".join(f"{k} ({', '.join(v['markets'])})" for k, v in c["districts"].items())
    mask = cfg["sentinel"].get("cropland_collection") or "none (all land in district)"
    side = f"""<div class="card" style="padding:14px"><h2 style="margin-bottom:4px">Run settings</h2><dl>
<dt>Commodity</dt><dd>{html.escape(c['commodity'])}</dd><dt>State</dt><dd>{html.escape(c['state'])}</dd>
<dt>Districts (mandis)</dt><dd>{html.escape(dists)}</dd><dt>Date range</dt><dd>{c['date_from']} to {c['date_to']}</dd>
<dt>Max invalid pixels per date</dt><dd>{_pct(cfg['ndvi']['max_invalid_frac'])}</dd>
<dt>Cropland mask</dt><dd>{html.escape(str(mask))}</dd>
<dt>NDVI change window / horizon</dt><dd>{f['ndvi_change_weeks']} weeks / {f['horizon_weeks']} weeks</dd>
<dt>Flat band</dt><dd>±{_pct(f['dead_band'])}</dd>
<dt>Round-trip costs</dt><dd>{', '.join(_pct(x) for x in b['cost_levels'])}</dd>
<dt>Model</dt><dd>{res['model']} (C={res['chosen_C']}, tuning hit rate {_pct(res['dev_hit_rate'])})</dd></dl>
<p class="note">Read from <code>config.yaml</code>. To change settings, edit the config and rerun the pipeline from the command line.</p></div>"""

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Crop health signal — results</title><style>{CSS}</style></head><body>
<header><h1>Crop health signal</h1><span class="tag">Results generated {_mtime(out / 'results.json')} · research only, not trading advice</span></header>
<div class="layout"><aside>{side}</aside><main>
<div class="card"><h2>Pipeline</h2><div class="stages">{stages}</div></div>
{verdict}
<div class="card"><h2>Backtest summary (test period)</h2><div class="metrics">{metrics}</div>
<p class="note">Walk-forward by season, tuned on earlier seasons only. CIs from a moving-block bootstrap ({b['bootstrap_block']}-week blocks).</p></div>
<div class="card"><div class="chart-head"><h2 style="margin:0">Weekly NDVI vs. modal price</h2><select id="district" aria-label="District"></select></div>
<div class="legend"><span><i style="background:#2f6f4e"></i>NDVI (left axis)</span><span><i style="background:#b5651d"></i>Modal price, Rs/quintal (right axis)</span></div>
<svg id="chart" width="100%" height="260" role="img" aria-label="Weekly NDVI and price"></svg>
<p class="note">NDVI is the latest cloud-filtered value available each week; gaps are weeks with no usable image within the fill limit.</p></div>
<div class="card"><h2>Results by season</h2><table><thead><tr><th>Season</th><th class=num>Weeks</th><th class=num>Model hit</th><th class=num>Baseline hit</th><th class=num>Precision</th><th class=num>Recall</th></tr></thead><tbody>{seasons}</tbody></table>
<p class="note">Highlighted: best season. If one season carries the result, the conclusion is not robust.</p></div>
<div class="card"><h2>Hypothetical long/flat return</h2><table><thead><tr><th>Round-trip cost</th><th class=num>Trades</th><th class=num>Model total</th><th class=num>Baseline total</th><th class=num>Model mean per trade, 95% CI</th></tr></thead><tbody>{rets}</tbody></table>
<p class="note">Mandi prices are not tradable and physical wheat cannot be shorted; this is a directional score, not an achievable return.</p></div>
</main></div>
<script type="application/json" id="series">{data}</script><script>{JS}</script></body></html>"""
    (out / "report.html").write_text(doc, encoding="utf-8")
    print(f"report: {out / 'report.html'}")

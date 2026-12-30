# Market Miscellany for Mavens (v4)

Six public-facing analytical views powered strictly by free public data, topped by an automated **Morning Tape · Mavens Brief** (`./data/daily_brief.json`), plus `stats.html` (*How People Lie with Statistics*). Live GitHub Pages path (`https://gjb23.github.io/deep-cut-terminal/`) and `./data/*.json` schema stay backward-compatible. Zero internal pipeline or embed UI is exposed to readers.

## Views
1. **01 FISCAL** — Net Liquidity proxy, TGA vs. ON RRP, yield curve / term premia, FDIC funding mix.
2. **02 REGIONAL** — Metro housing & labor stress screener.
3. **03 ANALYTICS** — Z-scores, correlations, EPU, NY Fed RDE, and GSCPI.
4. **04 REAL ECONOMY** — Prime-age vs. headline LFPR, JOLTS churn, metro wage dispersion, and commodities.
5. **05 GLOBAL PLUMBING** — Fed Custody USTs (`WMTSECL1`) vs. 10Y ACM term premium (`THREEFYTP10`), TreasuryDirect auctions, Caldara & Iacoviello GPR Threats/Acts vs. IMF PortWatch maritime chokepoint flows.
6. **06 YIELD CYCLES** — Secular US 10Y Treasury yield regimes (1940–2026: WWII YCC, 1981 peak `15.84%`, 2020 trough `0.52%`, late-2026 `5.04%`), academic literature, demographics, fiscal evolution, and neutral political/structural test.

## Files
- `index.html` — Rebranded v4 terminal with responsive 6-tab navigation, canonical metric sync (`DFII10`, `THREEFYTP10`, `DGS10`), and honest per-feed status badges.
- `stats.html` — Standalone mobile-friendly *How People Lie with Statistics* page.
- `fetch_data.py` — Background ETL outputting `fiscal_liquidity.json`, `regional_housing.json`, `labor_commodities.json`, `global_plumbing.json`, `daily_brief.json`, and `yield_cycles.json`.
- `.github/workflows/refresh_terminal.yml` — Weekday GitHub Actions cron workflow.

## Deployment
Upload these files directly to `gjb23/deep-cut-terminal` and keep your `FRED_API_KEY`, `BLS_API_KEY`, and `CENSUS_API_KEY` in **Settings → Secrets and variables → Actions** (`GEMINI_API_KEY` is optional).

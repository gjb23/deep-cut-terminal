# Deep Cut Terminal (Public Release — v3)

Five public-facing analytical views powered strictly by free public data, topped by **The Daily Cut** (an automated weekday Morning Tape brief wired to `./data/daily_brief.json`), plus `stats.html` (*How People Lie with Statistics*). Zero internal pipeline or embed UI is exposed to readers.

## Views
1. **01 FISCAL** — Net Liquidity proxy, TGA vs. ON RRP, yield curve / term premia, FDIC funding mix.
2. **02 REGIONAL** — Metro housing & labor stress screener.
3. **03 ANALYTICS** — Z-scores, correlations, EPU, NY Fed RDE, and GSCPI.
4. **04 REAL ECONOMY** — Prime-age vs. headline LFPR, JOLTS churn, metro wage dispersion, and commodities.
5. **05 GLOBAL PLUMBING** — Fed Custody USTs (`WMTSECL1`) vs. 10Y ACM term premium (`THREEFYTP10`), TreasuryDirect auctions, Caldara & Iacoviello GPR Threats/Acts vs. IMF PortWatch maritime chokepoint flows.

## Files
- `index.html` — Public-facing Deep Cut Terminal v3 with dynamic `./data/*.json` fetch & graceful fallback.
- `stats.html` — Standalone mobile-friendly *How People Lie with Statistics* page.
- `fetch_data.py` — Background ETL outputting `fiscal_liquidity.json`, `regional_housing.json`, `labor_commodities.json`, `global_plumbing.json`, and `daily_brief.json` (deterministic generator by default; optional `GEMINI_API_KEY` hook to polish phrasing, plus commented GDELT v2 free tone hook).
- `.github/workflows/refresh_terminal.yml` — Weekday GitHub Actions cron workflow.

## Deployment
Upload these files directly to `gjb23/deep-cut-terminal` and keep your `FRED_API_KEY`, `BLS_API_KEY`, and `CENSUS_API_KEY` in **Settings → Secrets and variables → Actions** (`GEMINI_API_KEY` is optional).

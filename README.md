# Deep Cut Terminal (Public Release)

Four public-facing analytical views powered strictly by free public data (`01 FISCAL`, `02 REGIONAL`, `03 ANALYTICS`, `04 REAL ECONOMY`), plus `stats.html` (*How People Lie with Statistics*). Zero internal pipeline UI exposed to readers.

## Files
- `index.html` — Public-facing Deep Cut Terminal with dynamic `./data/*.json` fetch & fallback.
- `stats.html` — Standalone mobile-friendly *How People Lie with Statistics* page.
- `fetch_data.py` — Background ETL outputting `fiscal_liquidity.json`, `regional_housing.json`, and `labor_commodities.json`.
- `.github/workflows/refresh_terminal.yml` — Weekday GitHub Actions cron workflow.

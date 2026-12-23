# Deep Cut Terminal

Public-data macroeconomic, fiscal/liquidity plumbing, and regional housing stress terminal—plus the standalone **How People Lie with Statistics** interactive field guide—for `garrettjamesblack.net`.

## Repository Contents
- `index.html` — **Deep Cut Terminal** (`01 FISCAL`, `02 REGIONAL`, `03 ANALYTICS`, `04 PIPELINE`) with live `./data/*.json` fetch and automatic fallback to embedded sample snapshots.
- `stats.html` — **How People Lie with Statistics** interactive guide (citing Darrell Huff, *How to Lie with Statistics*, 1954).
- `fetch_data.py` — Standalone Python ETL script pulling free public APIs/CSVs (U.S. Treasury Fiscal Data, FDIC BankFind, FRED incl. `USEPUINDXM`/`USEPUINDXD`, NY Fed RDE & GSCPI via `openpyxl`, FHFA HPI CSV, with BLS/Census API key hooks).
- `.github/workflows/refresh_terminal.yml` (and root copy `refresh_terminal.yml`) — Weekday GitHub Actions cron workflow to refresh `data/*.json`.
- `data/` — Target folder for generated `fiscal_liquidity.json` and `regional_housing.json`.

## Quick Setup (GitHub + Cloudflare Pages, $0/mo)
1. Upload all files in this folder into your `deep-cut-terminal` GitHub repository (preserve `.github/workflows/refresh_terminal.yml`).
2. Add free API keys in **Settings -> Secrets and variables -> Actions**:
   - `FRED_API_KEY` (required for `WALCL`, `RRPONTSYD`, `DFII10`, `T10YIE`, `T10Y2Y`, `THREEFYTP10`, `USEPUINDXM`, `USEPUINDXD`)
   - `BLS_API_KEY` (recommended free key)
   - `CENSUS_API_KEY` (recommended free key)
   - *No key needed:* U.S. Treasury Fiscal Data, FDIC BankFind, FHFA HPI CSV, NY Fed RDE & GSCPI.
3. Run the workflow manually once via **Actions -> Refresh Deep Cut Terminal -> Run workflow**.
4. Connect the repo to **Cloudflare Pages** (build command: none, output directory: `/`) and add a single DNS `CNAME` record for `garrettjamesblack.net`:
   - `Type: CNAME | Name: terminal | Target: <your-project>.pages.dev | Proxy: On`
   - Your root WordPress site stays untouched.

## WordPress Custom HTML Embed Snippets

### Deep Cut Terminal (`index.html`)
```html
<iframe
  src="https://terminal.garrettjamesblack.net/"
  title="Deep Cut Terminal"
  style="width:100%; min-height:1100px; border:0; border-radius:12px;"
  loading="lazy">
</iframe>
```

### How People Lie with Statistics (`stats.html`)
```html
<iframe
  src="https://terminal.garrettjamesblack.net/stats.html"
  title="How People Lie with Statistics"
  style="width:100%; min-height:1900px; border:0; border-radius:12px;"
  loading="lazy">
</iframe>
```

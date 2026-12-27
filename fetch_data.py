#!/usr/bin/env python3
"""
fetch_data.py — Background public-data ETL for Deep Cut Terminal (gjb23/deep-cut-terminal).
Outputs:
  ./data/fiscal_liquidity.json
  ./data/regional_housing.json
  ./data/labor_commodities.json

Env vars (free API keys):
  FRED_API_KEY   -> https://fred.stlouisfed.org/docs/api/api_key.html
  BLS_API_KEY    -> https://data.bls.gov/registrationEngine/
  CENSUS_API_KEY -> https://api.census.gov/data/key_signup.html
"""
import io, json, os
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import requests

OUT = Path("data")
OUT.mkdir(exist_ok=True)
FRED_KEY = os.getenv("FRED_API_KEY", "")
BLS_KEY = os.getenv("BLS_API_KEY", "")
CENSUS_KEY = os.getenv("CENSUS_API_KEY", "")

def zscore_latest(series):
    arr = np.array(series, dtype=float)
    if len(arr) < 3 or np.std(arr) == 0:
        return 0.0
    return round(float((arr[-1] - np.mean(arr)) / np.std(arr)), 3)

def fetch_treasury_tga(limit=520):
    url = (
        "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
        f"v1/accounting/dts/operating_cash_balance?sort=-record_date&page[size]={limit}"
        "&fields=record_date,account_type,close_today_bal"
    )
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    rows = [
        {"date": x["record_date"], "value": float(x["close_today_bal"]) / 1000.0}
        for x in r.json().get("data", [])
        if "Treasury General Account" in (x.get("account_type") or "")
        and x.get("close_today_bal") not in (None, "null")
    ]
    return sorted(rows, key=lambda d: d["date"])

def fetch_fred(series_id, start="2023-01-01"):
    if not FRED_KEY:
        return []
    r = requests.get(
        "https://api.stlouisfed.org/fred/series/observations",
        params={"series_id": series_id, "api_key": FRED_KEY, "file_type": "json", "observation_start": start},
        timeout=30,
    )
    r.raise_for_status()
    return [
        {"date": o["date"], "value": float(o["value"])}
        for o in r.json().get("observations", [])
        if o["value"] not in (".", "", None)
    ]

def fetch_fdic_aggregates(limit=24):
    r = requests.get(
        "https://banks.data.fdic.gov/api/financials",
        params={
            "filters": "REPDTE:[20230101 TO 20261231]",
            "fields": "CERT,REPDTE,DEP,DEPDOM,COREDEP,ASSET",
            "sort_by": "REPDTE",
            "sort_order": "DESC",
            "limit": limit,
            "format": "json",
        },
        timeout=30,
    )
    r.raise_for_status()
    return [x.get("data", {}) for x in r.json().get("data", [])]

def fetch_fhfa_hpi_metro():
    r = requests.get("https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv", timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df = df[(df["level"] == "MSA") & (df["yr"] >= 2024)]
    latest = df.sort_values(["place_id", "yr", "period"]).groupby("place_id").tail(1)
    return latest[["place_id", "place_name", "yr", "period", "index_nsa"]].to_dict("records")

def build_labor_commodities(meta):
    """Build ./data/labor_commodities.json from FRED (BLS/EIA/World Bank series)."""
    palfpr = fetch_fred("LNS11300060")
    civpart = fetch_fred("CIVPART")
    jtsjol = fetch_fred("JTSJOL")
    jtshil = fetch_fred("JTSHIL")
    jtsqul = fetch_fred("JTSQUL")
    jtsldl = fetch_fred("JTSLDL")
    unemp_lvl = fetch_fred("UNEMPLOY")
    ahe = fetch_fred("CES0500000003")
    wti = fetch_fred("DCOILWTICO")
    natgas = fetch_fred("DHHNGSP")
    copper = fetch_fred("PCOPPUSDM")

    out = {"meta": meta}
    if palfpr and civpart:
        df_p = pd.DataFrame(palfpr).rename(columns={"value": "pa"})
        df_c = pd.DataFrame(civpart).rename(columns={"value": "hl"})
        df_p["date"] = pd.to_datetime(df_p["date"])
        df_c["date"] = pd.to_datetime(df_c["date"])
        m = pd.merge(df_p, df_c, on="date").sort_values("date").tail(12)
        out["months"] = m["date"].dt.strftime("%Y-%m").tolist()
        out["prime_lfpr"] = m["pa"].round(1).tolist()
        out["headline_lfpr"] = m["hl"].round(1).tolist()
    if jtsjol and unemp_lvl:
        op_m = jtsjol[-1]["value"] / 1000.0
        un_m = unemp_lvl[-1]["value"] / 1000.0
        out["jolts"] = {
            "period": jtsjol[-1]["date"],
            "openings": round(op_m, 2),
            "hires": round((jtshil[-1]["value"] / 1000.0) if jtshil else 0.0, 2),
            "quits": round((jtsqul[-1]["value"] / 1000.0) if jtsqul else 0.0, 2),
            "layoffs": round((jtsldl[-1]["value"] / 1000.0) if jtsldl else 0.0, 2),
            "vu_ratio": round(op_m / un_m, 2) if un_m else 0.0,
        }
    if ahe and len(ahe) >= 13:
        latest_ahe = ahe[-1]["value"]
        yago_ahe = ahe[-13]["value"]
        out["national_wage"] = {
            "as_of": ahe[-1]["date"],
            "ahe": round(latest_ahe, 2),
            "yoy_nom": round(((latest_ahe / yago_ahe) - 1.0) * 100.0, 2),
        }
    out["commodity_raw"] = {
        "wti_latest": wti[-1] if wti else None,
        "natgas_latest": natgas[-1] if natgas else None,
        "copper_latest": copper[-1] if copper else None,
    }
    return out

def main():
    meta = {"source": "live", "updated_utc": datetime.now(timezone.utc).isoformat()}
    fiscal = {"meta": meta, "fdic_raw": fetch_fdic_aggregates()}
    tga = pd.DataFrame(fetch_treasury_tga()).rename(columns={"value": "tga"})
    walcl = pd.DataFrame(fetch_fred("WALCL")).rename(columns={"value": "walcl"})
    rrp = pd.DataFrame(fetch_fred("RRPONTSYD")).rename(columns={"value": "rrp"})
    real10y = pd.DataFrame(fetch_fred("DFII10")).rename(columns={"value": "real10y"})
    tp = pd.DataFrame(fetch_fred("THREEFYTP10")).rename(columns={"value": "term_prem"})
    sp = pd.DataFrame(fetch_fred("T10Y2Y")).rename(columns={"value": "spread2s10s"})
    if not walcl.empty and not tga.empty and not rrp.empty:
        frames = []
        for s in [walcl, tga, rrp, real10y, tp, sp]:
            if not s.empty:
                s["date"] = pd.to_datetime(s["date"])
                frames.append(s.set_index("date").resample("ME").last())
        merged = pd.concat(frames, axis=1).ffill().dropna().tail(24)
        merged["walcl"] = merged["walcl"] / 1000.0
        merged["net_liq"] = merged["walcl"] - merged["tga"] - merged["rrp"]
        fiscal.update({
            "labels": merged.index.strftime("%Y-%m").tolist(),
            "walcl": merged["walcl"].round(1).tolist(),
            "tga": merged["tga"].round(1).tolist(),
            "rrp": merged["rrp"].round(1).tolist(),
            "real10y": merged["real10y"].round(2).tolist(),
            "termPrem": merged["term_prem"].round(2).tolist(),
            "spread2s10s": merged["spread2s10s"].round(2).tolist(),
            "z_scores": {k: zscore_latest(merged[k]) for k in ["net_liq", "tga", "rrp", "real10y", "term_prem", "spread2s10s"]},
        })

    # EPU + NY Fed RDE / GSCPI
    epu_m = fetch_fred("USEPUINDXM")
    epu_d = fetch_fred("USEPUINDXD")
    if epu_m:
        fiscal["epu"] = [round(x["value"], 2) for x in epu_m[-24:]]
    if epu_d:
        fiscal["epu_daily_latest"] = epu_d[-1]
    try:
        gscpi_r = requests.get("https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx", timeout=30)
        if gscpi_r.ok:
            g_df = pd.read_excel(io.BytesIO(gscpi_r.content), sheet_name="GSCPI Monthly Data", skiprows=4).iloc[:, :2].dropna()
            g_df.columns = ["date", "gscpi"]
            fiscal["gscpi"] = g_df["gscpi"].tail(24).astype(float).round(3).tolist()
    except Exception as exc:
        fiscal["nyfed_gscpi_status"] = f"fallback:{exc}"

    (OUT / "fiscal_liquidity.json").write_text(json.dumps(fiscal, indent=2))
    (OUT / "regional_housing.json").write_text(json.dumps({"meta": meta, "fhfa_msa_latest": fetch_fhfa_hpi_metro()[:50]}, indent=2))
    (OUT / "labor_commodities.json").write_text(json.dumps(build_labor_commodities(meta), indent=2))
    print("Wrote fiscal_liquidity.json, regional_housing.json, labor_commodities.json")

if __name__ == "__main__":
    main()

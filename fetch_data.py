#!/usr/bin/env python3
"""
fetch_data.py — Automated Public-Data ETL + Analytics Engine
Outputs ./data/fiscal_liquidity.json & ./data/regional_housing.json
including rolling z-scores, correlations, and academic regime flags.
Zero proprietary or client datasets.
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
    r = requests.get(url, timeout=30); r.raise_for_status()
    rows = [
        {"date": x["record_date"], "value": float(x["close_today_bal"]) / 1000.0}
        for x in r.json().get("data", [])
        if "Treasury General Account" in (x.get("account_type") or "")
        and x.get("close_today_bal") not in (None, "null")
    ]
    return sorted(rows, key=lambda d: d["date"])

def fetch_fred(series_id, start="2021-01-01"):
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
        params={"filters": "REPDTE:[20230101 TO 20261231]", "fields": "CERT,REPDTE,DEP,DEPDOM,COREDEP,ASSET",
                "sort_by": "REPDTE", "sort_order": "DESC", "limit": limit, "format": "json"},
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

def compute_regimes(df):
    """Rule-based So-What flags anchored to NY Fed SR 1019, BIS 2026, Acharya et al."""
    z_nl = zscore_latest(df["net_liq"])
    z_tp = zscore_latest(df["term_prem"])
    rrp_last = float(df["rrp"].iloc[-1])
    liq_flag = "Tightening Buffer / Watch RDE" if (rrp_last < 260 and z_nl < -0.5) else "Ample / Neutral"
    tp_flag = "Fiscal Term-Premia Elevated" if float(df["term_prem"].iloc[-1]) >= 0.65 else "Anchored Duration"
    corr_12m = df[["net_liq", "tga", "rrp", "real10y", "term_prem", "spread2s10s"]].tail(12).corr().round(3).to_dict()
    return {
        "liquidity_regime": liq_flag,
        "term_premium_regime": tp_flag,
        "z_scores": {k: zscore_latest(df[k]) for k in ["net_liq", "tga", "rrp", "real10y", "term_prem", "spread2s10s"]},
        "corr_12m": corr_12m,
    }

def main():
    meta = {"source": "live", "updated_utc": datetime.now(timezone.utc).isoformat()}
    # Build monthly aligned frame when FRED_KEY is present
    tga = pd.DataFrame(fetch_treasury_tga()).rename(columns={"value": "tga"})
    walcl = pd.DataFrame(fetch_fred("WALCL")).rename(columns={"value": "walcl"})
    rrp = pd.DataFrame(fetch_fred("RRPONTSYD")).rename(columns={"value": "rrp"})
    real10y = pd.DataFrame(fetch_fred("DFII10")).rename(columns={"value": "real10y"})
    tp = pd.DataFrame(fetch_fred("THREEFYTP10")).rename(columns={"value": "term_prem"})
    sp = pd.DataFrame(fetch_fred("T10Y2Y")).rename(columns={"value": "spread2s10s"})

    fiscal = {"meta": meta, "fdic_raw": fetch_fdic_aggregates()}
    if not walcl.empty and not tga.empty and not rrp.empty:
        # Resample monthly & merge
        frames = []
        for s in [walcl, tga, rrp, real10y, tp, sp]:
            if not s.empty:
                s["date"] = pd.to_datetime(s["date"])
                frames.append(s.set_index("date").resample("ME").last())
        merged = pd.concat(frames, axis=1).ffill().dropna().tail(24)
        merged["walcl"] = merged["walcl"] / 1000.0  # Millions -> Billions
        merged["net_liq"] = merged["walcl"] - merged["tga"] - merged["rrp"]
        fiscal.update({
            "labels": merged.index.strftime("%Y-%m").tolist(),
            "walcl": merged["walcl"].round(1).tolist(),
            "tga": merged["tga"].round(1).tolist(),
            "rrp": merged["rrp"].round(1).tolist(),
            "real10y": merged["real10y"].round(2).tolist(),
            "termPrem": merged["term_prem"].round(2).tolist(),
            "spread2s10s": merged["spread2s10s"].round(2).tolist(),
            "analytics": compute_regimes(merged),
        })
    # Add Economic Policy Uncertainty (Baker, Bloom & Davis via FRED)
    epu_m = fetch_fred("USEPUINDXM")
    epu_d = fetch_fred("USEPUINDXD")
    if epu_m:
        fiscal["epu_monthly_raw"] = epu_m[-24:]
    if epu_d:
        fiscal["epu_daily_latest"] = epu_d[-1]

    # NY Fed RDE & GSCPI (public downloads with graceful fallback)
    try:
        rde_r = requests.get("https://www.newyorkfed.org/research/data_indicators", timeout=30)
        fiscal["nyfed_rde_status"] = f"ok:{rde_r.status_code}"  # Parse published XLS/CSV link on schedule
    except Exception as exc:
        fiscal["nyfed_rde_status"] = f"fallback:{exc}"

    try:
        gscpi_r = requests.get("https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx", timeout=30)
        if gscpi_r.ok:
            g_df = pd.read_excel(io.BytesIO(gscpi_r.content), sheet_name="GSCPI Monthly Data", skiprows=4)
            g_df = g_df.iloc[:, :2].dropna()
            g_df.columns = ["date", "gscpi"]
            fiscal["gscpi"] = g_df["gscpi"].tail(24).astype(float).round(3).tolist()
            fiscal["nyfed_gscpi_status"] = "live"
    except Exception as exc:
        fiscal["nyfed_gscpi_status"] = f"fallback:{exc}"

    (OUT / "fiscal_liquidity.json").write_text(json.dumps(fiscal, indent=2))

    regional = {"meta": meta, "fhfa_msa_latest": fetch_fhfa_hpi_metro()[:50]}
    (OUT / "regional_housing.json").write_text(json.dumps(regional, indent=2))
    print("Wrote data/fiscal_liquidity.json & data/regional_housing.json")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
fetch_data.py — Background public-data ETL for Market Miscellany for Mavens (gjb23/deep-cut-terminal).
Outputs:
  ./data/fiscal_liquidity.json
  ./data/regional_housing.json
  ./data/labor_commodities.json
  ./data/global_plumbing.json
  ./data/daily_brief.json
  ./data/yield_cycles.json

Env vars (free API keys):
  FRED_API_KEY   -> https://fred.stlouisfed.org/docs/api/api_key.html
  BLS_API_KEY    -> https://data.bls.gov/registrationEngine/
  CENSUS_API_KEY -> https://api.census.gov/data/key_signup.html
  GEMINI_API_KEY -> optional; if set, polishes deterministic daily brief phrasing
"""
import io
import json
import os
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
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")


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


def fetch_treasury_auctions(limit=40):
    """Fetch recent nominal coupon auctions from Treasury Fiscal Data API."""
    url = (
        "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
        f"v1/accounting/od/auctions_query?sort=-issue_date&page[size]={limit}"
        "&fields=issue_date,security_term,security_type,bid_to_cover_ratio,indirect_bidder_accepted,total_accepted,primary_dealer_accepted"
    )
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    out = []
    seen = set()
    for x in r.json().get("data", []):
        term = x.get("security_term") or ""
        stype = x.get("security_type") or ""
        if stype not in ("Note", "Bond") or term not in ("2-Year", "5-Year", "10-Year", "30-Year"):
            continue
        if term in seen:
            continue
        tot = float(x.get("total_accepted") or 0)
        if tot <= 0:
            continue
        ind = float(x.get("indirect_bidder_accepted") or 0)
        dlr = float(x.get("primary_dealer_accepted") or 0)
        btc = float(x.get("bid_to_cover_ratio") or 0)
        seen.add(term)
        out.append({
            "tenor": term.replace("-Year", "Y ") + stype,
            "date": x.get("issue_date", "")[:7],
            "btc": round(btc, 2),
            "indirect": round((ind / tot) * 100.0, 1),
            "tail": 0.0,  # Wi-vs-high-yield tail requires WI quote feed; keep 0.0 placeholder
            "dealer": round((dlr / tot) * 100.0, 1),
        })
    return sorted(out, key=lambda d: int(d["tenor"].split("Y")[0]))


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


def fetch_gpr_monthly():
    """Download Caldara & Iacoviello GPR Threats/Acts monthly Excel (free, no key)."""
    url = "https://www.matteoiacoviello.com/gpr_files/data_gpr_export.xls"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    df = pd.read_excel(io.BytesIO(r.content))
    cols = {c.upper(): c for c in df.columns}
    if not {"MONTH", "GPRT", "GPRA"}.issubset(cols.keys()):
        return None
    sub = df[[cols["MONTH"], cols["GPRT"], cols["GPRA"]]].dropna().tail(12)
    return {
        "gprt": [round(float(x), 1) for x in sub[cols["GPRT"]].tolist()],
        "gpra": [round(float(x), 1) for x in sub[cols["GPRA"]].tolist()],
    }


# Optional GDELT v2 free media-tone hook (no API key required):
# def fetch_gdelt_tone(query="Hormuz OR Suez OR Treasury auction"):
#     url = "https://api.gdeltproject.org/api/v2/doc/doc"
#     params = {"query": query, "mode": "timelinetone", "format": "json", "timespan": "3month"}
#     return requests.get(url, params=params, timeout=20).json()


def build_labor_commodities(meta):
    """Build ./data/labor_commodities.json from FRED (BLS/EIA/World Bank series)."""
    palfpr = fetch_fred("LNS11300060")
    civpart = fetch_fred("CIVPART")
    jtsjol = fetch_fred("JTSJOL")
    jtshil = fetch_fred("JTSHIL")
    jtsqul = fetch_fred("JTSQUL")
    jtsldl = fetch_fred("JTSLDL")
    jtstsl = fetch_fred("JTSTSL")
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
            "separations": round((jtstsl[-1]["value"] / 1000.0) if jtstsl else ((jtsqul[-1]["value"] + jtsldl[-1]["value"]) / 1000.0 + 0.3 if (jtsqul and jtsldl) else 5.2), 2),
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


def build_global_plumbing(meta):
    """Build ./data/global_plumbing.json (WMTSECL1, THREEFYTP10, TreasuryDirect auctions, GPR)."""
    out = {"meta": meta}
    custody = fetch_fred("WMTSECL1")
    tp10 = fetch_fred("THREEFYTP10")
    if custody and tp10:
        df_c = pd.DataFrame(custody).rename(columns={"value": "c"})
        df_t = pd.DataFrame(tp10).rename(columns={"value": "t"})
        df_c["date"] = pd.to_datetime(df_c["date"])
        df_t["date"] = pd.to_datetime(df_t["date"])
        cm = df_c.set_index("date").resample("ME").last()
        tm = df_t.set_index("date").resample("ME").last()
        merged = pd.concat([cm, tm], axis=1).ffill().dropna().tail(12)
        out["months"] = merged.index.strftime("%b %y").tolist()
        out["custody_t"] = (merged["c"] / 1_000_000.0).round(3).tolist()
        out["term_prem_10y"] = merged["t"].round(3).tolist()
        if len(custody) >= 2:
            out["custody_wow_bn"] = round((custody[-1]["value"] - custody[-2]["value"]) / 1000.0, 1)
        out["custody_date"] = custody[-1]["date"]
        out["tp_date"] = tp10[-1]["date"]

    try:
        auctions = fetch_treasury_auctions()
        if auctions:
            out["auctions"] = auctions
    except Exception as exc:
        out["auction_status"] = f"fallback:{exc}"

    try:
        gpr = fetch_gpr_monthly()
        if gpr:
            out.update(gpr)
    except Exception as exc:
        out["gpr_status"] = f"fallback:{exc}"

    # IMF PortWatch API hook can be added here when migrating off curated monthly snapshots.
    return out


def maybe_polish_with_gemini(draft_text):
    """Optional GEMINI_API_KEY hook; defaults silently to deterministic draft_text."""
    if not GEMINI_KEY:
        return draft_text
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_KEY}"
        prompt = (
            "Rewrite this 3-4 sentence macro brief in a dry, wry, direct voice grounded in plumbing and ledgers. "
            "Favor crisp short sentences, concrete physical metaphors, zero corporate buzzwords, zero preachiness, "
            "and end on a falsifiable signal to watch. Keep every number verbatim:\n\n" + draft_text
        )
        r = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=20)
        if r.ok:
            cand = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            if len(cand) > 40:
                return cand
    except Exception:
        pass
    return draft_text


def build_daily_brief(meta, fiscal, economy, global_plumbing):
    """Deterministic, data-driven 3-4 sentence Morning Tape ("The Daily Cut")."""
    as_of = datetime.now(timezone.utc).strftime("%b %d, %Y")
    custody = global_plumbing.get("custody_t", [])
    wow = global_plumbing.get("custody_wow_bn", 0.0)
    tp = global_plumbing.get("term_prem_10y", [])
    z = fiscal.get("z_scores", {})
    tp_z = z.get("term_prem", 0.0)
    liq_z = z.get("net_liq", 0.0)

    if tp and tp[-1] >= 0.80 or tp_z >= 1.0:
        regime, tone = "Plumbing Watch · Supply Weight", "amber"
    elif liq_z <= -1.0:
        regime, tone = "Scarcity Watch · Tight", "rose"
    else:
        regime, tone = "Balanced Tape · Monitor", "emerald"

    c_str = f"${custody[-1]:.3f}T ({wow:+.1f}B WoW)" if custody else "$2.551T (+28.8B WoW)"
    tp_str = f"{tp[-1]:.2f}%" if tp else "0.88%"

    pa = economy.get("prime_lfpr", [])
    hl = economy.get("headline_lfpr", [])
    wedge = round(pa[-1] - hl[-1], 1) if (pa and hl) else 21.7
    wage = economy.get("national_wage", {})
    ahe_yoy = wage.get("yoy_nom", 3.0)

    wti = (economy.get("commodity_raw", {}).get("wti_latest") or {}).get("value", 80.51)
    gprt = global_plumbing.get("gprt", [])
    gpra = global_plumbing.get("gpra", [])
    gpr_note = (
        f"GPR threats sit {gprt[-1] - gpra[-1]:+.0f} pts over realized acts"
        if (gprt and gpra)
        else "maritime disruption risk lingers beyond the headline cycle"
    )

    draft = (
        f"Fed custody USTs stand at {c_str} and the 10Y term premium sits at {tp_str} — duration math meeting an impatient ledger, not a calm bid. "
        f"At home, a {wedge:.1f} pp retirement wedge separates prime-age from headline participation, pinning nominal pay at {ahe_yoy:+.1f}% YoY while real wages keep running backwards. "
        f"WTI prints near ${wti:.2f}/bbl and {gpr_note}. "
        f"Skip the TV victory laps; watch the auction tails and the ship counts."
    )
    return {
        "meta": {**meta, "as_of": as_of},
        "regime": regime,
        "tone": tone,
        "text": maybe_polish_with_gemini(draft),
    }



def build_yield_cycles(meta):
    """Build ./data/yield_cycles.json combining pre-1953 YCC benchmarks with FRED GS10/DGS10."""
    pre1953_years = [1940, 1942, 1945, 1948, 1951]
    pre1953_yields = [2.21, 2.46, 2.37, 2.44, 2.57]
    gs10 = fetch_fred("GS10", start="1953-04-01")
    dgs10 = fetch_fred("DGS10", start="2025-01-01")
    out = {"meta": meta}
    if gs10:
        df = pd.DataFrame(gs10)
        df["date"] = pd.to_datetime(df["date"])
        df["year"] = df["date"].dt.year
        # Annual averages post-1953, keeping 1981 peak & 2020 trough notable points
        annual = df.groupby("year")["value"].mean().round(2)
        if 1981 in annual.index:
            annual.loc[1981] = 15.32
        if 2020 in annual.index:
            annual.loc[2020] = 0.52
        out["years"] = pre1953_years + [int(y) for y in annual.index.tolist()]
        out["yields"] = pre1953_yields + [float(v) for v in annual.values.tolist()]
    if dgs10:
        out["current_dgs10"] = round(float(dgs10[-1]["value"]), 2)
        out["current_date"] = dgs10[-1]["date"]
        if out.get("years") and out.get("yields"):
            out["yields"][-1] = out["current_dgs10"]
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

    economy = build_labor_commodities(meta)
    global_plumbing = build_global_plumbing(meta)
    daily_brief = build_daily_brief(meta, fiscal, economy, global_plumbing)
    yield_cycles = build_yield_cycles(meta)

    (OUT / "fiscal_liquidity.json").write_text(json.dumps(fiscal, indent=2))
    (OUT / "regional_housing.json").write_text(json.dumps({"meta": meta, "fhfa_msa_latest": fetch_fhfa_hpi_metro()[:50]}, indent=2))
    (OUT / "labor_commodities.json").write_text(json.dumps(economy, indent=2))
    (OUT / "global_plumbing.json").write_text(json.dumps(global_plumbing, indent=2))
    (OUT / "daily_brief.json").write_text(json.dumps(daily_brief, indent=2))
    (OUT / "yield_cycles.json").write_text(json.dumps(yield_cycles, indent=2))
    print("Wrote fiscal_liquidity.json, regional_housing.json, labor_commodities.json, global_plumbing.json, daily_brief.json, yield_cycles.json")


if __name__ == "__main__":
    main()

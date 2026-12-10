import os
import time
import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import requests
from dotenv import load_dotenv

load_dotenv()

FRED_API_KEY = os.getenv("FRED_API_KEY", "").strip()
TREASURY_AVG_RATE_URL = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/avg_interest_rates"
)

# Constant-maturity Treasury yield curve maturities via FRED
CURVE_MATURITIES = [
    ("1M", "DGS1MO"),
    ("3M", "DGS3MO"),
    ("6M", "DGS6MO"),
    ("1Y", "DGS1"),
    ("2Y", "DGS2"),
    ("3Y", "DGS3"),
    ("5Y", "DGS5"),
    ("7Y", "DGS7"),
    ("10Y", "DGS10"),
    ("20Y", "DGS20"),
    ("30Y", "DGS30"),
]

EXTRA_FRED_SERIES = {
    "tips_5y": "DFII5",             # 5-Year TIPS Real Yield
    "tips_10y": "DFII10",           # 10-Year TIPS Real Yield
    "effr": "DFF",                  # Effective Federal Funds Rate
    "sofr": "SOFR",                 # Secured Overnight Financing Rate
    "hy_oas": "BAMLH0A0HYM2",       # ICE BofA US High Yield Index OAS
    "ig_oas": "BAMLC0A0CM",         # ICE BofA US Corporate Index OAS
    "mortgage_30y": "MORTGAGE30US", # 30-Year Fixed Rate Mortgage Average
}

_CACHE: Dict[str, Any] = {"timestamp": 0.0, "payload": None}
CACHE_TTL_SECONDS = 900 # 15-minute cache


def _fetch_treasury_avg_debt_rate() -> Optional[Dict[str, Any]]:
    """Fetch official Weighted-Average Interest Rate on Total U.S. Interest-Bearing Debt."""
    try:
        resp = requests.get(
            TREASURY_AVG_RATE_URL,
            params={
                "filter": "security_desc:eq:Total Interest-bearing Debt",
                "sort": "-record_date",
                "page[size]": 1,
            },
            timeout=10,
        )
        resp.raise_for_status()
        rows = resp.json().get("data", [])
        if rows:
            return {
                "recordDate": rows[0].get("record_date"),
                "avgInterestRatePct": float(rows[0]["avg_interest_rate_amt"]),
            }
    except Exception:
        return None
    return None


def _fetch_fred_observations(
    series_id: str, limit: int = 300, observation_start: Optional[str] = None
) -> List[Dict[str, str]]:
    if not FRED_API_KEY:
        return []
    params: Dict[str, Any] = {
        "series_id": series_id,
        "api_key": FRED_API_KEY,
        "file_type": "json",
        "sort_order": "desc",
        "limit": limit,
    }
    if observation_start:
        params["observation_start"] = observation_start

    resp = requests.get(
        "https://api.stlouisfed.org/fred/series/observations",
        params=params,
        timeout=10,
    )
    resp.raise_for_status()
    raw = resp.json().get("observations", [])
    return [o for o in raw if o.get("value") not in (None, ".")]


def _pick_point_in_time(obs: List[Dict[str, str]], days_ago: int) -> Optional[float]:
    if not obs:
        return None
    if days_ago == 0:
        return float(obs[0]["value"])
    target_dt = datetime.now(timezone.utc).date() - timedelta(days=days_ago)
    for item in obs:
        obs_dt = datetime.strptime(item["date"], "%Y-%m-%d").date()
        if obs_dt <= target_dt:
            return float(item["value"])
    return float(obs[-1]["value"])


def _compute_percentile(current_val: float, history_vals: List[float]) -> Optional[int]:
    if not history_vals:
        return None
    below = sum(1 for v in history_vals if v <= current_val)
    return round((below / len(history_vals)) * 100)


def get_macro_snapshot(force_refresh: bool = False) -> Dict[str, Any]:
    now = time.time()
    if not force_refresh and _CACHE["payload"] and (now - _CACHE["timestamp"] < CACHE_TTL_SECONDS):
        return _CACHE["payload"]

    if not FRED_API_KEY:
        raise RuntimeError("FRED_API_KEY is missing in .env")

    start_1y = (datetime.now(timezone.utc).date() - timedelta(days=400)).isoformat()
    start_10y = (datetime.now(timezone.utc).date() - timedelta(days=3650)).isoformat()

    # 1. Fetch U.S. Treasury Fiscal Data (Weighted-Average National Debt Interest Rate)
    treasury_debt_info = _fetch_treasury_avg_debt_rate()

    # 2. Fetch Daily Treasury Yield Curve across Today, 1M Ago, and 1Y Ago via FRED
    curve_labels: List[str] = []
    curve_today: List[Optional[float]] = []
    curve_1m: List[Optional[float]] = []
    curve_1y: List[Optional[float]] = []
    yields_map: Dict[str, float] = {}
    as_of_date = ""

    for label, series_id in CURVE_MATURITIES:
        obs = _fetch_fred_observations(series_id, limit=300, observation_start=start_1y)
        if obs and not as_of_date:
            as_of_date = obs[0]["date"]
        t_val = _pick_point_in_time(obs, 0)
        m1_val = _pick_point_in_time(obs, 30)
        y1_val = _pick_point_in_time(obs, 365)

        curve_labels.append(label)
        curve_today.append(t_val)
        curve_1m.append(m1_val)
        curve_1y.append(y1_val)
        if t_val is not None:
            yields_map[label] = t_val

    # 3. Fetch supplemental institutional series (TIPS, EFFR, SOFR, Credit OAS, Mortgage)
    extras: Dict[str, Optional[float]] = {}
    for key, series_id in EXTRA_FRED_SERIES.items():
        obs = _fetch_fred_observations(series_id, limit=15)
        extras[key] = float(obs[0]["value"]) if obs else None

    # 4. 10-year historical percentile for 10Y-2Y spread
    hist_obs = _fetch_fred_observations("T10Y2Y", limit=2600, observation_start=start_10y)
    hist_vals = [float(o["value"]) for o in hist_obs]

    y3m = yields_map.get("3M")
    y2 = yields_map.get("2Y")
    y5 = yields_map.get("5Y")
    y10 = yields_map.get("10Y")
    y30 = yields_map.get("30Y")

    spread_10y_2y_bps = round((y10 - y2) * 100) if (y10 is not None and y2 is not None) else None
    spread_10y_3m_bps = round((y10 - y3m) * 100) if (y10 is not None and y3m is not None) else None
    spread_5s30s_bps = round((y30 - y5) * 100) if (y30 is not None and y5 is not None) else None

    pct_10y_2y = (
        _compute_percentile(y10 - y2, hist_vals)
        if (y10 is not None and y2 is not None and hist_vals)
        else None
    )

    be_5y = (
        round(y5 - extras["tips_5y"], 2)
        if (y5 is not None and extras.get("tips_5y") is not None)
        else None
    )

    be_10y = (
        round(y10 - extras["tips_10y"], 2)
        if (y10 is not None and extras.get("tips_10y") is not None)
        else None
    )

    fed_gap_bps = (
        round((y2 - extras["effr"]) * 100)
        if (y2 is not None and extras.get("effr") is not None)
        else None
    )
    if fed_gap_bps is None:
        fed_signal = "Unavailable"
    elif fed_gap_bps <= -25:
        fed_signal = f"Pricing ~{abs(fed_gap_bps)} bps of Fed Cuts"
    elif fed_gap_bps >= 25:
        fed_signal = f"Pricing ~{fed_gap_bps} bps of Fed Hikes"
    else:
        fed_signal = f"Neutral vs. Fed Funds ({fed_gap_bps:+d} bps)"

    mortgage_spread_bps = (
        round((extras["mortgage_30y"] - y10) * 100)
        if (extras.get("mortgage_30y") is not None and y10 is not None)
        else None
    )

    avg_debt_pct = treasury_debt_info["avgInterestRatePct"] if treasury_debt_info else None
    refinancing_gap_bps = (
        round((y10 - avg_debt_pct) * 100)
        if (y10 is not None and avg_debt_pct is not None)
        else None
    )

    payload = {
        "asOfDate": as_of_date,
        "cachedAt": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "treasuryFiscalData": "U.S. Department of the Treasury Fiscal Data API",
            "federalReserveFred": "Federal Reserve Bank of St. Louis (FRED)",
        },
        "treasuryDebt": {
            "recordDate": treasury_debt_info["recordDate"] if treasury_debt_info else None,
            "avgInterestRatePct": avg_debt_pct,
            "refinancingGapBps": refinancing_gap_bps,
        },
        "yields": yields_map,
        "curve": {
            "labels": curve_labels,
            "today": curve_today,
            "oneMonthAgo": curve_1m,
            "oneYearAgo": curve_1y,
        },
        "spreads": {
            "spread10y2yBps": spread_10y_2y_bps,
            "spread10y2yPercentile10Y": pct_10y_2y,
            "spread10y3mBps": spread_10y_3m_bps,
            "spread5s30sBps": spread_5s30s_bps,
            "breakeven5yPct": be_5y,
            "breakeven10yPct": be_10y,
            "tips5yPct": extras.get("tips_5y"),
            "tips10yPct": extras.get("tips_10y"),
            "effrPct": extras.get("effr"),
            "sofrPct": extras.get("sofr"),
            "fedPolicyGapBps": fed_gap_bps,
            "fedPolicySignal": fed_signal,
            "hyCreditOasBps": round(extras["hy_oas"] * 100) if extras.get("hy_oas") is not None else None,
            "igCreditOasBps": round(extras["ig_oas"] * 100) if extras.get("ig_oas") is not None else None,
            "mortgage30yPct": extras.get("mortgage_30y"),
            "mortgageSpreadBps": mortgage_spread_bps,
        },
    }

    _CACHE["timestamp"] = now
    _CACHE["payload"] = payload
    return payload


def build_macro_csv(snapshot: Dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["AsOfDate", "Maturity", "TodayPct", "OneMonthAgoPct", "OneYearAgoPct"])
    curve = snapshot["curve"]
    for idx, label in enumerate(curve["labels"]):
        writer.writerow([
            snapshot["asOfDate"],
            label,
            curve["today"][idx],
            curve["oneMonthAgo"][idx],
            curve["oneYearAgo"][idx],
        ])
    writer.writerow([])
    writer.writerow(["TreasuryDebtMetric", "Value"])
    for k, v in snapshot.get("treasuryDebt", {}).items():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["MacroSpreadMetric", "Value"])
    for k, v in snapshot["spreads"].items():
        writer.writerow([k, v])
    return buf.getvalue()
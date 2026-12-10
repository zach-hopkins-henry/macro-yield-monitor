# U.S. Treasury Curve, Real Yields & Credit Stress Monitor

An institutional fixed-income and macroeconomic analytics dashboard built with **Python/Flask, Compiled GnuCOBOL (`COMP-3` Packed Decimal), Chart.js**, and routed through **Apigee-Style Enterprise API Gateway**. It synthesizes live data from the **U.S. Department of the Treasury Fiscal Data API** and the **Federal Reserve Bank of St. Louis (FRED®)** into actionable yield curve spreads, breakeven inflation metrics, corporate credit stress indicators, and fixed-point bond duration/DV01 stress simulations.

**Live Web Dashboard:** [https://macro-yield-monitor.onrender.com](https://macro-yield-monitor.onrender.com)

---

## Architecture & Data Pipeline

```text
[Institutional / Public Browser UI (Dark-Mode Terminal + Chart.js)]
                     │
                     ▼  (HTTPS + x-api-key)
     [apigee-style-gateway (/v1/macro/*)]
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                macro-yield-monitor (Python 3.13 / Flask)                │
│                                                                         │
│  1. Dual Official Government Data Ingestion:                            │
│     • U.S. Treasury Fiscal Data API (Weighted-Avg National Debt Rate    │
│       & Refinancing Gap vs. 10Y Treasury Yield)                         │
│     • Federal Reserve FRED API (1M–30Y Par Yield Curve, 5Y/10Y TIPS,    │
│       SOFR, EFFR, HY/IG Corporate Credit OAS, 30Y Fixed Mortgage Rate)  │
│                                                                         │
│  2. Institutional Spread & Percentile Analytics Engine:                 │
│     • 10Y–2Y & 10Y–3M Recession Spreads + 10-Year Historical Percentile │
│     • 5s30s Curve Steepness & 5Y/10Y TIPS Breakeven Inflation           │
│     • Fed Policy Pricing Gap (2Y Treasury − Effective Fed Funds Rate)   │
│     • One-Click Institutional CSV Export (/api/macro/export.csv)        │
│                                                                         │
│  3. Compiled GnuCOBOL (COMP-3) Fixed-Point Risk Engine (YIELDRPT.CBL):  │
│     • Native compiled COBOL executable pricing Macaulay Duration,       │
│       Modified Duration, Convexity, DV01, and Historical Shock P&L      │
└─────────────────────────────────────────────────────────────────────────┘
```

## Key Features
* **Multi-Horizon Yield Curve Visualization:** Overlays Today's U.S. Treasury Par Yield Curve (`1M` through `30Y`) against `1 Month Ago` and `1 Year Ago` snapshots.
* **Institutional Spread & Credit Stress Cards:** Tracks `10Y–2Y` (with 10-year historical percentile), `10Y–3M`, `5s30s` steepness, `5Y/10Y` breakeven inflation, Fed rate cut/hike market pricing, High-Yield & Investment-Grade Corporate OAS, 30Y Mortgage spreads, and the U.S. Treasury debt refinancing gap.
* **Compiled COBOL `COMP-3` Bond Stress Simulator:** Executes a native GnuCOBOL binary (`cobol/YIELDRPT.CBL`) using packed-decimal arithmetic for exact Macaulay/Modified Duration, Convexity, DV01, and one-click historical regime shocks (`2022 Hiking +300 bps`, `2020 COVID Rally -100 bps`, `1994 Bond Shock +200 bps`, `Bull Steepener -50 bps`). Includes `zos-batch/RUNYIELD.JCL` for IBM z/OS mainframe portability.
* **One-Click CSV Export & Gateway Telemetry:** Normalizes Treasury and FRED time series into downloadable CSV reports and routes live traffic through `apigee-style-gateway` with `VerifyAPIKey`, `SpikeArrest`, and `X-Correlation-ID` tracing.

## Local Development & Testing
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest     # Runs unit & contract tests
python app.py        # Starts local dashboard on http://localhost:5001
```

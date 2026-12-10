import os
from flask import Flask, render_template, request, jsonify, Response
from dotenv import load_dotenv
from macro_engine import get_macro_snapshot, build_macro_csv
from cobol_risk_engine import calculate_bond_risk

load_dotenv()

app = Flask(__name__)


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "UP", "service": "macro-yield-monitor"})


@app.route("/api/macro/summary", methods=["GET"])
def api_macro_summary():
    force_refresh = request.args.get("refresh", "").lower() in ("1", "true", "yes")
    try:
        snapshot = get_macro_snapshot(force_refresh=force_refresh)
        live_10y = snapshot["yields"].get("10Y", 4.44)
        default_risk = calculate_bond_risk(
            par_value=1000000.0,
            coupon_pct=4.50,
            maturity_years=10,
            base_yield_pct=live_10y,
            shock_bps=300,
        )
        return jsonify({
            "snapshot": snapshot,
            "defaultRisk": default_risk,
        })
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


@app.route("/api/macro/risk", methods=["GET", "POST"])
def api_macro_risk():
    data = request.get_json(silent=True) or request.args
    try:
        par_value = float(data.get("parValue", 1000000.0))
        coupon_pct = float(data.get("couponPct", 4.50))
        maturity_years = int(data.get("maturityYears", 10))
        base_yield_pct = float(data.get("baseYieldPct", 4.44))
        shock_bps = int(data.get("shockBps", 300))

        risk = calculate_bond_risk(
            par_value=par_value,
            coupon_pct=coupon_pct,
            maturity_years=maturity_years,
            base_yield_pct=base_yield_pct,
            shock_bps=shock_bps,
        )
        return jsonify({"risk": risk})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/macro/export.csv", methods=["GET"])
def api_macro_export_csv():
    try:
        snapshot = get_macro_snapshot()
        csv_body = build_macro_csv(snapshot)
        filename = f"us_treasury_macro_spreads_{snapshot['asOfDate'] or 'latest'}.csv"
        return Response(
            csv_body,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 502


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    app.run(debug=True, host="0.0.0.0", port=port)
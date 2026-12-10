import pytest
from app import app
from cobol_risk_engine import calculate_bond_risk
from macro_engine import build_macro_csv

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "UP"

def test_fixed_point_bond_risk_calculation():
    risk = calculate_bond_risk(
        par_value=1000000.0,
        coupon_pct=4.50,
        maturity_years=10,
        base_yield_pct=4.50,
        shock_bps=100,
    )
    assert risk["basePrice"] == 1000000.0
    assert risk["exactPnl"] < 0
    assert risk["modifiedDuration"] > 7.5
    assert risk["dv01"] > 750.0

def test_api_macro_risk_endpoint(client):
    res = client.post(
        "/api/macro/risk",
        json={
            "parValue": 500000,
            "couponPct": 4.0,
            "maturityYears": 5,
            "baseYieldPct": 4.2,
            "shockBps": -50,
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["risk"]["exactPnl"] > 0

def test_build_macro_csv_formatting():
    sample_snapshot = {
        "asOfDate": "2026-12-10",
        "curve": {
            "labels": ["2Y", "10Y"],
            "today": [3.88, 4.44],
            "oneMonthAgo": [3.95, 4.30],
            "oneYearAgo": [4.15, 4.20],
        },
        "treasuryDebt": {"avgInterestRatePct": 3.63},
        "spreads": {"spread10y2yBps": 56},
    }
    csv_out = build_macro_csv(sample_snapshot)
    assert "AsOfDate,Maturity,TodayPct,OneMonthAgoPct,OneYearAgoPct" in csv_out
    assert "2026-12-10,10Y,4.44,4.3,4.2" in csv_out
    assert "spread10y2yBps,56" in csv_out
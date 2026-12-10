import os
import shutil
import subprocess
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, Tuple

BASE_DIR = Path(__file__).parent
COBOL_SRC = BASE_DIR / "cobol" / "YIELDRPT.CBL"
COBOL_BIN = BASE_DIR / "cobol" / "yieldrpt"

def _ensure_cobol_compiled() -> bool:
    if COBOL_BIN.exists() and os.access(COBOL_BIN, os.X_OK):
        return True
    if not shutil.which("cobc") or not COBOL_SRC.exists():
        return False
    try:
        subprocess.run(
            ["cobc", "-x", "-free", str(COBOL_SRC), "-o", str(COBOL_BIN)],
            check=True,
            capture_output=True,
            text=True,
        )
        return COBOL_BIN.exists()
    except Exception:
        return False

def _decimal_fixed_point_fallback(
    par_value: float,
    coupon_pct: float,
    maturity_years: int,
    base_yield_pct: float,
    shock_bps: int,
) -> Dict[str, Any]:
    par = Decimal(str(par_value))
    coupon_rate = Decimal(str(coupon_pct)) / Decimal("100")
    years = int(maturity_years)
    base_y = Decimal(str(base_yield_pct)) / Decimal("100")
    shock_y = max(Decimal("0"), base_y + (Decimal(str(shock_bps)) / Decimal("10000")))

    periods = years * 2
    semi_coupon = (par * coupon_rate) / Decimal("2")

    def price_at(y: Decimal) -> Tuple[Decimal, Decimal, Decimal]:
        semi_y = y / Decimal("2")
        price = Decimal("0")
        w_time = Decimal("0")
        conv_sum = Decimal("0")
        df = Decimal("1")
        for p in range(1, periods + 1):
            df = df * (Decimal("1") + semi_y)
            cf = semi_coupon + (par if p == periods else Decimal("0"))
            pv = cf / df
            t = Decimal(p) / Decimal("2")
            price += pv
            w_time += pv * t
            conv_sum += pv * t * (t + Decimal("0.5"))
        return price, w_time, conv_sum

    base_price, w_time, conv_sum = price_at(base_y)
    shock_price, _, _ = price_at(shock_y)

    mac_dur = w_time / base_price
    mod_dur = mac_dur / (Decimal("1") + (base_y / Decimal("2")))
    convexity = conv_sum / (base_price * ((Decimal("1") + (base_y / Decimal("2"))) ** 2))
    dv01 = (mod_dur * base_price) / Decimal("10000")
    pnl = (shock_price - base_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    pnl_pct = ((pnl / base_price) * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    return {
        "engine": "Python Fixed-Point Decimal (GnuCOBOL COMP-3 Ready)",
        "basePrice": float(base_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "shockedPrice": float(shock_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "exactPnl": float(pnl),
        "pnlPct": float(pnl_pct),
        "macaulayDuration": float(mac_dur.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "modifiedDuration": float(mod_dur.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "convexity": float(convexity.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "dv01": float(dv01.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
    }


def calculate_bond_risk(
    par_value: float = 1000000.0,
    coupon_pct: float = 4.50,
    maturity_years: int = 10,
    base_yield_pct: float = 4.44,
    shock_bps: int = 300,
) -> Dict[str, Any]:
    if _ensure_cobol_compiled():
        res = subprocess.run(
            [
                str(COBOL_BIN),
                f"{par_value:.2f}",
                f"{coupon_pct:.4f}",
                str(int(maturity_years)),
                f"{base_yield_pct:.4f}",
                str(int(shock_bps)),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        parsed: Dict[str, float] = {}
        for line in res.stdout.strip().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                parsed[k.strip()] = float(v.strip())
        return {
            "engine": "Compiled GnuCOBOL (COMP-3 Packed Decimal)",
            "basePrice": parsed["BASE_PRICE"],
            "shockedPrice": parsed["SHOCK_PRICE"],
            "exactPnl": parsed["EXACT_PNL"],
            "pnlPct": parsed["PNL_PCT"],
            "macaulayDuration": parsed["MAC_DUR"],
            "modifiedDuration": parsed["MOD_DUR"],
            "convexity": parsed["CONVEXITY"],
            "dv01": parsed["DV01"],
        }

    return _decimal_fixed_point_fallback(
        par_value, coupon_pct, maturity_years, base_yield_pct, shock_bps
    )
import math
from datetime import datetime, timezone
from typing import Any, Literal, Optional
import numpy as np
from scipy.stats import norm

from app.core.config import DEFAULT_RISK_FREE_RATE


def _dte_from_expiry(expiry_str: Optional[str], fallback: float) -> float:
    if not expiry_str:
        return fallback
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%d%b%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(expiry_str.strip(), fmt).date()
            return max(0.0, float((dt - datetime.now(timezone.utc).date()).days))
        except ValueError:
            continue
    return fallback

LOT_SIZES_DEFAULT: dict[str, int] = {
    "NIFTY": 75,
    "BANKNIFTY": 30,
    "FINNIFTY": 65,
    "MIDCPNIFTY": 120,
    "RELIANCE": 250,
    "TCS": 175,
    "HDFCBANK": 550,
    "INFY": 400,
    "ICICIBANK": 700,
    "SBIN": 750,
    "BHARTIARTL": 475,
    "ITC": 1600,
    "LT": 150,
    "TATAMOTORS": 550,
}


def bs_price_and_greeks(
    spot: float,
    strike: float,
    t_years: float,
    sigma: float,
    option_type: Literal["CE", "PE"],
    r: float = DEFAULT_RISK_FREE_RATE,
) -> dict[str, float]:
    """Compute Black-Scholes price and standard Greeks (per unit, Theta per calendar day, Vega per 1% IV)."""
    is_call = option_type.upper() == "CE"
    sigma = max(sigma, 1e-4)
    if t_years <= 1e-6:
        intrinsic = max(spot - strike, 0.0) if is_call else max(strike - spot, 0.0)
        delta = (1.0 if spot > strike else 0.0) if is_call else (-1.0 if spot < strike else 0.0)
        return {"price": intrinsic, "delta": delta, "gamma": 0.0, "theta": 0.0, "vega": 0.0}

    sqrt_t = math.sqrt(t_years)
    d1 = (math.log(max(spot, 1e-6) / max(strike, 1e-6)) + (r + 0.5 * sigma * sigma) * t_years) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t

    pdf_d1 = float(norm.pdf(d1))
    cdf_d1 = float(norm.cdf(d1))
    cdf_d2 = float(norm.cdf(d2))
    disc = math.exp(-r * t_years)

    if is_call:
        price = spot * cdf_d1 - strike * disc * cdf_d2
        delta = cdf_d1
        theta_annual = -(spot * pdf_d1 * sigma) / (2 * sqrt_t) - r * strike * disc * cdf_d2
    else:
        price = strike * disc * (1.0 - cdf_d2) - spot * (1.0 - cdf_d1)
        delta = cdf_d1 - 1.0
        theta_annual = -(spot * pdf_d1 * sigma) / (2 * sqrt_t) + r * strike * disc * (1.0 - cdf_d2)

    gamma = pdf_d1 / (spot * sigma * sqrt_t)
    vega = spot * pdf_d1 * sqrt_t / 100.0  # per 1% IV change
    theta = theta_annual / 365.0           # per calendar day

    return {
        "price": round(float(price), 4),
        "delta": round(float(delta), 4),
        "gamma": round(float(gamma), 6),
        "theta": round(float(theta), 4),
        "vega": round(float(vega), 4),
    }


def _find_breakevens(xs: np.ndarray, ys: np.ndarray) -> list[float]:
    breakevens: list[float] = []
    for i in range(len(xs) - 1):
        y1, y2 = float(ys[i]), float(ys[i + 1])
        if y1 == 0.0:
            breakevens.append(round(float(xs[i]), 2))
        elif (y1 < 0 < y2) or (y1 > 0 > y2):
            frac = abs(y1) / (abs(y1) + abs(y2))
            be = float(xs[i] + frac * (xs[i + 1] - xs[i]))
            breakevens.append(round(be, 2))
    # Deduplicate close points
    unique: list[float] = []
    for b in breakevens:
        if not unique or abs(b - unique[-1]) > 1.0:
            unique.append(b)
    return unique


def _estimate_margin(legs: list[dict[str, Any]], spot: float, lot_size: int) -> float:
    """Simplified NSE SPAN-like margin estimate for UI display."""
    short_notionals = 0.0
    long_premium = 0.0
    has_short_ce = False
    has_short_pe = False
    has_long_ce = False
    has_long_pe = False

    for leg in legs:
        if not leg.get("active", True) or leg.get("closed", False):
            continue
        qty = int(leg.get("lots", 1)) * int(leg.get("lot_size") or lot_size)
        price = float(leg.get("entry_price", 0.0))
        opt = leg.get("option_type", "CE").upper()
        if leg.get("action", "BUY").upper() == "SELL":
            short_notionals += spot * qty
            if opt == "CE":
                has_short_ce = True
            else:
                has_short_pe = True
        else:
            long_premium += price * qty
            if opt == "CE":
                has_long_ce = True
            else:
                has_long_pe = True

    if short_notionals == 0:
        return round(long_premium, 2)

    hedged = (has_short_ce and has_long_ce) or (has_short_pe and has_long_pe)
    factor = 0.055 if hedged else 0.125
    return round(short_notionals * factor + long_premium * 0.2, 2)


def analyze_strategy_payoff(
    spot: float,
    legs: list[dict[str, Any]],
    days_to_expiry: float = 7.0,
    target_dte: Optional[float] = None,
    iv_shift_pct: float = 0.0,
    target_spot: Optional[float] = None,
    lot_size: int = 75,
    range_pct: float = 0.12,
    steps: int = 161,
    r: float = DEFAULT_RISK_FREE_RATE,
) -> dict[str, Any]:
    active_legs = [l for l in legs if l.get("active", True)]
    if not active_legs:
        return {
            "spot": spot,
            "target_spot": target_spot or spot,
            "points": [],
            "max_profit": 0.0,
            "max_loss": 0.0,
            "is_unlimited_profit": False,
            "is_unlimited_loss": False,
            "risk_reward": None,
            "breakevens": [],
            "pop_pct": 0.0,
            "net_greeks": {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0},
            "estimated_margin": 0.0,
            "target_pnl": 0.0,
            "net_premium": 0.0,
        }

    # Calculate payoff horizon based on nearest open expiry
    open_legs = [l for l in active_legs if not l.get("closed", False)]
    leg_dtes = [_dte_from_expiry(l.get("expiry"), days_to_expiry) for l in open_legs]
    nearest_dte = min(leg_dtes) if leg_dtes else days_to_expiry
    eval_dte = nearest_dte if target_dte is None else max(0.0, min(target_dte, nearest_dte))
    elapsed_days = max(0.0, nearest_dte - eval_dte)
    eval_spot = target_spot if target_spot is not None else spot

    strikes = [float(l["strike"]) for l in active_legs]
    min_k, max_k = min(strikes), max(strikes)
    low_s = max(1.0, min(spot * (1 - range_pct), min_k * 0.94))
    high_s = max(spot * (1 + range_pct), max_k * 1.06)
    xs = np.linspace(low_s, high_s, steps)

    expiry_pnl = np.zeros_like(xs)
    target_pnl_curve = np.zeros_like(xs)
    net_delta = net_gamma = net_theta = net_vega = 0.0
    net_premium = 0.0
    realized_pnl = 0.0
    net_call_qty = 0
    net_put_qty = 0
    net_fut_qty = 0

    for leg in active_legs:
        strike = float(leg["strike"])
        opt = str(leg["option_type"]).upper()
        sign = 1.0 if str(leg["action"]).upper() == "BUY" else -1.0
        leg_lot = int(leg.get("lot_size") or lot_size)
        qty = int(leg.get("lots", 1)) * leg_lot
        entry = float(leg.get("entry_price", 0.0))

        # Opstra-style closed/adjusted leg: locks in realized P&L, 0 Greeks/exposure
        if leg.get("closed", False):
            exit_p = float(leg.get("exit_price") if leg.get("exit_price") is not None else entry)
            realized_pnl += sign * (exit_p - entry) * qty
            continue

        # Multi-expiry support (calendars, diagonals, rolled covered calls)
        leg_dte = _dte_from_expiry(leg.get("expiry"), days_to_expiry)
        rem_dte_at_nearest = max(0.0, leg_dte - nearest_dte)
        rem_dte_at_eval = max(0.0, leg_dte - elapsed_days)
        t_eval_leg = rem_dte_at_eval / 365.0
        t_exp_leg = rem_dte_at_nearest / 365.0

        base_iv = float(leg.get("iv", 14.0))
        # Accept IV as percentage (e.g. 14.5) or decimal (0.145)
        sigma_curr = base_iv / 100.0 if base_iv > 1.5 else base_iv
        sigma_shifted = max(0.01, sigma_curr + iv_shift_pct / 100.0)

        if opt in ("CE", "PE"):
            net_premium += -sign * entry * qty  # credit positive, debit negative
        if opt == "CE":
            net_call_qty += int(sign * qty)
        elif opt == "PE":
            net_put_qty += int(sign * qty)
        else:
            net_fut_qty += int(sign * qty)

        # At nearest expiry: expired legs use intrinsic; longer-dated legs use Black-Scholes
        if opt in ("CE", "PE"):
            if t_exp_leg <= 1e-6:
                intrinsic = np.maximum(xs - strike, 0.0) if opt == "CE" else np.maximum(strike - xs, 0.0)
                expiry_pnl += sign * (intrinsic - entry) * qty
            else:
                for idx, s_val in enumerate(xs):
                    res_exp = bs_price_and_greeks(float(s_val), strike, t_exp_leg, sigma_shifted, opt, r)
                    expiry_pnl[idx] += sign * (res_exp["price"] - entry) * qty

            for idx, s_val in enumerate(xs):
                res = bs_price_and_greeks(float(s_val), strike, t_eval_leg, sigma_shifted, opt, r)
                target_pnl_curve[idx] += sign * (res["price"] - entry) * qty
            g_curr = bs_price_and_greeks(eval_spot, strike, max(t_eval_leg, 1e-5), sigma_shifted, opt, r)
            net_delta += sign * g_curr["delta"] * qty
            net_gamma += sign * g_curr["gamma"] * qty
            net_theta += sign * g_curr["theta"] * qty
            net_vega += sign * g_curr["vega"] * qty
        else:
            expiry_pnl += sign * (xs - entry) * qty
            target_pnl_curve += sign * (xs - entry) * qty
            net_delta += sign * 1.0 * qty

    # Shift payoff curves by locked-in realized P&L from closed/rolled legs
    expiry_pnl += realized_pnl
    target_pnl_curve += realized_pnl

    # Target spot single-point P&L
    target_pnl = realized_pnl
    for leg in open_legs:
        strike = float(leg["strike"])
        opt = str(leg["option_type"]).upper()
        sign = 1.0 if str(leg["action"]).upper() == "BUY" else -1.0
        leg_lot = int(leg.get("lot_size") or lot_size)
        qty = int(leg.get("lots", 1)) * leg_lot
        entry = float(leg.get("entry_price", 0.0))
        leg_dte = _dte_from_expiry(leg.get("expiry"), days_to_expiry)
        t_eval_leg = max(0.0, leg_dte - elapsed_days) / 365.0
        base_iv = float(leg.get("iv", 14.0))
        sigma_curr = base_iv / 100.0 if base_iv > 1.5 else base_iv
        sigma_shifted = max(0.01, sigma_curr + iv_shift_pct / 100.0)
        if opt in ("CE", "PE"):
            val = bs_price_and_greeks(eval_spot, strike, t_eval_leg, sigma_shifted, opt, r)["price"]
        else:
            val = eval_spot
        target_pnl += sign * (val - entry) * qty

    # Tail-risk analysis (upper tail: net_call_qty + net_fut_qty; lower tail: net_fut_qty - net_put_qty)
    upper_slope = net_call_qty + net_fut_qty
    lower_slope = net_fut_qty - net_put_qty
    unlimited_profit = upper_slope > 0
    unlimited_loss = upper_slope < 0 or lower_slope > 0
    max_profit = float(np.max(expiry_pnl))
    max_loss = float(np.min(expiry_pnl))

    risk_reward: Optional[float] = None
    if not unlimited_profit and not unlimited_loss and max_loss < 0:
        risk_reward = round(abs(max_profit / max_loss), 2)

    breakevens = _find_breakevens(xs, expiry_pnl)

    # Analytical lognormal CDF Probability of Profit across profitable intervals
    iv_list = [
        (float(l.get("iv", 14.0)) / 100.0 if float(l.get("iv", 14.0)) > 1.5 else float(l.get("iv", 14.0)))
        for l in open_legs
        if str(l.get("option_type")).upper() in ("CE", "PE")
    ]
    avg_iv = max(0.05, float(np.mean(iv_list)) if iv_list else 0.14)
    t_curr = max(nearest_dte, 0.01) / 365.0
    if t_curr > 1e-5:
        mu = math.log(spot) + (r - 0.5 * avg_iv * avg_iv) * t_curr
        sd = avg_iv * math.sqrt(t_curr)

        def lognorm_cdf(price: float) -> float:
            if price <= 0:
                return 0.0
            return float(norm.cdf((math.log(price) - mu) / sd))

        # Partition (0, ∞) using exact breakevens and sum probability of positive-P&L intervals
        boundaries = [0.0] + breakevens + [float("inf")]
        pop = 0.0
        for j in range(len(boundaries) - 1):
            lo, hi = boundaries[j], boundaries[j + 1]
            mid = (lo + hi) / 2.0 if math.isfinite(hi) else (lo * 1.15 if lo > 0 else spot)
            # Sample curve sign at nearest grid point
            idx = int(np.argmin(np.abs(xs - mid)))
            if expiry_pnl[idx] > 0:
                p_hi = 1.0 if not math.isfinite(hi) else lognorm_cdf(hi)
                pop += max(0.0, p_hi - lognorm_cdf(lo))
        pop_pct = pop * 100.0
    else:
        pop_pct = 100.0 if target_pnl > 0 else 0.0

    est_margin = _estimate_margin(active_legs, spot, lot_size)
    roi_pct = (
        round((max_profit / est_margin) * 100.0, 2)
        if not unlimited_profit and est_margin > 0
        else None
    )

    points = [
        {
            "spot": round(float(xs[i]), 2),
            "expiry_pnl": round(float(expiry_pnl[i]), 2),
            "target_pnl": round(float(target_pnl_curve[i]), 2),
        }
        for i in range(len(xs))
    ]

    return {
        "spot": round(spot, 2),
        "target_spot": round(eval_spot, 2),
        "days_to_expiry": round(days_to_expiry, 2),
        "target_dte": round(eval_dte, 2),
        "iv_shift_pct": round(iv_shift_pct, 2),
        "points": points,
        "max_profit": None if unlimited_profit else round(max_profit, 2),
        "max_loss": None if unlimited_loss else round(max_loss, 2),
        "is_unlimited_profit": unlimited_profit,
        "is_unlimited_loss": unlimited_loss,
        "risk_reward": risk_reward,
        "breakevens": breakevens,
        "pop_pct": round(pop_pct, 1),
        "net_greeks": {
            "delta": round(net_delta, 2),
            "gamma": round(net_gamma, 4),
            "theta": round(net_theta, 2),
            "vega": round(net_vega, 2),
        },
        "estimated_margin": est_margin,
        "roi_pct": roi_pct,
        "target_pnl": round(target_pnl, 2),
        "realized_pnl": round(realized_pnl, 2),
        "net_premium": round(net_premium, 2),
    }

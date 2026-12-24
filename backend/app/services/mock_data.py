import math
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np

from app.services.black_scholes import LOT_SIZES_DEFAULT, bs_price_and_greeks

STOCK_SEEDS: dict[str, dict[str, Any]] = {
    "RELIANCE": {"name": "Reliance Industries Ltd", "price": 1284.50, "prev_close": 1272.10, "step": 20, "sector": "Energy"},
    "TCS": {"name": "Tata Consultancy Services Ltd", "price": 4142.80, "prev_close": 4168.40, "step": 50, "sector": "IT"},
    "HDFCBANK": {"name": "HDFC Bank Ltd", "price": 1768.25, "prev_close": 1751.60, "step": 20, "sector": "Banking"},
    "INFY": {"name": "Infosys Ltd", "price": 1892.40, "prev_close": 1880.00, "step": 20, "sector": "IT"},
    "ICICIBANK": {"name": "ICICI Bank Ltd", "price": 1298.60, "prev_close": 1289.10, "step": 10, "sector": "Banking"},
    "SBIN": {"name": "State Bank of India", "price": 842.30, "prev_close": 835.75, "step": 10, "sector": "Banking"},
    "BHARTIARTL": {"name": "Bharti Airtel Ltd", "price": 1624.15, "prev_close": 1612.80, "step": 20, "sector": "Telecom"},
    "ITC": {"name": "ITC Ltd", "price": 478.90, "prev_close": 481.20, "step": 5, "sector": "FMCG"},
    "LT": {"name": "Larsen & Toubro Ltd", "price": 3648.00, "prev_close": 3615.40, "step": 50, "sector": "Infra"},
    "TATAMOTORS": {"name": "Tata Motors Ltd", "price": 782.45, "prev_close": 776.10, "step": 10, "sector": "Auto"},
    "NIFTY": {"name": "NIFTY 50", "price": 24180.50, "prev_close": 24065.20, "step": 50, "sector": "Index"},
    "NIFTY 50": {"name": "NIFTY 50", "price": 24180.50, "prev_close": 24065.20, "step": 50, "sector": "Index"},
    "BANKNIFTY": {"name": "NIFTY BANK", "price": 51920.00, "prev_close": 51685.40, "step": 100, "sector": "Index"},
    "NIFTY BANK": {"name": "NIFTY BANK", "price": 51920.00, "prev_close": 51685.40, "step": 100, "sector": "Index"},
    "FINNIFTY": {"name": "NIFTY FIN SERVICE", "price": 23845.00, "prev_close": 23760.10, "step": 50, "sector": "Index"},
    "MIDCPNIFTY": {"name": "NIFTY MID SELECT", "price": 12760.00, "prev_close": 12695.00, "step": 25, "sector": "Index"},
}


def _rng_for(key: str) -> np.random.Generator:
    seed = sum(ord(c) * (i + 1) for i, c in enumerate(key)) % (2**31 - 1)
    return np.random.default_rng(seed)


def mock_market_status() -> dict[str, Any]:
    now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    is_open = now_ist.weekday() < 5 and (9, 15) <= (now_ist.hour, now_ist.minute) <= (15, 30)
    return {
        "is_open": is_open,
        "status": "Open" if is_open else "Closed (Mock Fallback)",
        "timestamp": now_ist.strftime("%d-%b-%Y %H:%M:%S IST"),
        "nifty50": {
            "last": 24180.50,
            "change": 115.30,
            "pct_change": 0.48,
        },
        "banknifty": {
            "last": 51920.00,
            "change": 234.60,
            "pct_change": 0.45,
        },
        "gift_nifty": {
            "last": 24236.00,
            "change": 55.50,
            "pct_change": 0.23,
        },
        "india_vix": {
            "last": 13.82,
            "change": -0.41,
            "pct_change": -2.88,
        },
        "advances": 1642,
        "declines": 1024,
        "source": "mock",
    }


def mock_equity_quote(symbol: str) -> dict[str, Any]:
    sym = symbol.upper().strip()
    meta = STOCK_SEEDS.get(sym, {"name": f"{sym} Ltd", "price": 1000.0, "prev_close": 992.0, "step": 10, "sector": "Equity"})
    rng = _rng_for(sym)
    ltp = float(meta["price"])
    prev = float(meta["prev_close"])
    change = round(ltp - prev, 2)
    pct = round((change / prev) * 100.0, 2) if prev else 0.0
    tick = 0.05 if ltp < 500 else (0.10 if ltp < 2000 else 0.50)

    bids = []
    asks = []
    for i in range(5):
        bids.append({
            "price": round(ltp - (i + 1) * tick, 2),
            "quantity": int(rng.integers(120, 4200)),
            "orders": int(rng.integers(3, 45)),
        })
        asks.append({
            "price": round(ltp + (i + 1) * tick, 2),
            "quantity": int(rng.integers(120, 4200)),
            "orders": int(rng.integers(3, 45)),
        })

    total_vol = int(rng.integers(1_200_000, 9_500_000))
    deliv_pct = round(float(rng.uniform(32.0, 68.5)), 2)

    return {
        "symbol": sym,
        "name": meta["name"],
        "sector": meta["sector"],
        "ltp": ltp,
        "prev_close": prev,
        "open": round(prev + (ltp - prev) * 0.25, 2),
        "high": round(max(ltp, prev) * 1.012, 2),
        "low": round(min(ltp, prev) * 0.991, 2),
        "vwap": round((ltp + prev) / 2.0 + float(rng.uniform(-2, 2)), 2),
        "change": change,
        "pct_change": pct,
        "volume": total_vol,
        "delivery_qty": int(total_vol * deliv_pct / 100.0),
        "delivery_pct": deliv_pct,
        "week_52_high": round(ltp * 1.18, 2),
        "week_52_low": round(ltp * 0.74, 2),
        "depth": {
            "bids": bids,
            "asks": asks,
            "total_buy_qty": sum(b["quantity"] for b in bids) * 28,
            "total_sell_qty": sum(a["quantity"] for a in asks) * 24,
        },
        "source": "mock",
    }


def mock_equity_history(symbol: str, timeframe: str = "1D") -> list[dict[str, Any]]:
    sym = symbol.upper().strip()
    meta = STOCK_SEEDS.get(sym, {"price": 1000.0, "prev_close": 992.0})
    target_price = float(meta["price"])
    rng = _rng_for(f"{sym}-{timeframe}")

    bars = 180 if timeframe in ("1D", "1M") else (120 if timeframe == "1W" else 250)
    today = datetime.now(timezone.utc).date()

    # Generate random walk ending at target_price
    drift = 0.0005
    vol = 0.014 if timeframe == "1D" else 0.022
    rets = rng.normal(drift, vol, bars)
    log_path = np.cumsum(rets)
    log_path = log_path - log_path[-1]
    closes = target_price * np.exp(log_path)

    candles = []
    # Build business dates backwards
    dates = []
    d = today
    step_days = 1 if timeframe in ("1D", "1M") else (7 if timeframe == "1W" else 1)
    while len(dates) < bars:
        if d.weekday() < 5:
            dates.append(d)
        d -= timedelta(days=step_days)
    dates.reverse()

    for i, dt in enumerate(dates):
        c = float(closes[i])
        prev_c = float(closes[i - 1]) if i > 0 else c * (1 - float(rng.normal(0, 0.008)))
        o = prev_c * (1 + float(rng.normal(0, 0.003)))
        spread = abs(c - o) + c * float(rng.uniform(0.003, 0.012))
        h = max(o, c) + spread * float(rng.uniform(0.25, 0.7))
        l = min(o, c) - spread * float(rng.uniform(0.25, 0.7))
        v = int(rng.integers(450_000, 6_500_000))
        candles.append({
            "time": dt.isoformat(),
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(max(1.0, l), 2),
            "close": round(c, 2),
            "volume": v,
        })
    return candles


def mock_expiries() -> list[str]:
    """Generate next 6 Thursday expiries in DD-MMM-YYYY format."""
    today = datetime.now(timezone.utc).date()
    expiries = []
    d = today
    while len(expiries) < 6:
        d += timedelta(days=1)
        if d.weekday() == 3:  # Thursday
            expiries.append(d.strftime("%d-%b-%Y"))
    return expiries


def _days_until_expiry(expiry_str: Optional[str]) -> float:
    if not expiry_str:
        return 7.0
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(expiry_str, fmt).date()
            diff = (dt - datetime.now(timezone.utc).date()).days
            return max(0.5, float(diff))
        except ValueError:
            continue
    return 7.0


def mock_option_chain(symbol: str, expiry: Optional[str] = None, strike_range: int = 15) -> dict[str, Any]:
    sym = symbol.upper().strip()
    meta = STOCK_SEEDS.get(sym, {"price": 1000.0, "prev_close": 992.0, "step": 20})
    spot = float(meta["price"])
    step = int(meta.get("step", 50))
    atm = round(spot / step) * step
    expiries = mock_expiries()
    active_expiry = expiry or expiries[0]
    dte = _days_until_expiry(active_expiry)
    t_years = dte / 365.0
    rng = _rng_for(f"oc-{sym}-{active_expiry}")
    base_iv = 13.8 if sym in ("NIFTY", "FINNIFTY") else (15.4 if sym == "BANKNIFTY" else 24.5)
    lot_size = LOT_SIZES_DEFAULT.get(sym, 100)

    strikes = [atm + i * step for i in range(-strike_range, strike_range + 1)]
    rows = []
    total_ce_oi = 0
    total_pe_oi = 0

    for k in strikes:
        moneyness = (k - spot) / spot
        # Realistic volatility skew/smile
        ce_iv = round(max(8.0, base_iv + 85.0 * (moneyness ** 2) - 18.0 * moneyness + float(rng.uniform(-0.35, 0.35))), 2)
        pe_iv = round(max(8.0, base_iv + 95.0 * (moneyness ** 2) - 24.0 * moneyness + float(rng.uniform(-0.35, 0.35))), 2)

        ce_bs = bs_price_and_greeks(spot, float(k), t_years, ce_iv / 100.0, "CE")
        pe_bs = bs_price_and_greeks(spot, float(k), t_years, pe_iv / 100.0, "PE")

        dist = abs(k - atm) / step
        # Higher call OI above ATM (resistance), higher put OI below ATM (support)
        ce_oi_base = 120000 if k >= atm else 35000
        pe_oi_base = 125000 if k <= atm else 32000
        oi_decay = math.exp(-0.08 * dist)

        ce_oi = int(ce_oi_base * oi_decay * float(rng.uniform(0.65, 1.85))) * lot_size // 10
        pe_oi = int(pe_oi_base * oi_decay * float(rng.uniform(0.65, 1.85))) * lot_size // 10
        ce_chg_oi = int(ce_oi * float(rng.uniform(-0.18, 0.32)))
        pe_chg_oi = int(pe_oi * float(rng.uniform(-0.18, 0.34)))
        ce_vol = int(ce_oi * float(rng.uniform(0.4, 2.2)))
        pe_vol = int(pe_oi * float(rng.uniform(0.4, 2.2)))

        total_ce_oi += ce_oi
        total_pe_oi += pe_oi

        rows.append({
            "strike": float(k),
            "is_atm": k == atm,
            "call": {
                "oi": ce_oi,
                "chg_oi": ce_chg_oi,
                "volume": ce_vol,
                "iv": ce_iv,
                "ltp": round(max(0.05, ce_bs["price"]), 2),
                "net_chg": round(float(rng.uniform(-18, 22)) * (0.4 + 0.08 * ce_bs["price"] / max(1, ce_bs["price"] * 0.25)), 2),
                "delta": ce_bs["delta"],
                "gamma": ce_bs["gamma"],
                "theta": ce_bs["theta"],
                "vega": ce_bs["vega"],
            },
            "put": {
                "oi": pe_oi,
                "chg_oi": pe_chg_oi,
                "volume": pe_vol,
                "iv": pe_iv,
                "ltp": round(max(0.05, pe_bs["price"]), 2),
                "net_chg": round(float(rng.uniform(-18, 22)), 2),
                "delta": pe_bs["delta"],
                "gamma": pe_bs["gamma"],
                "theta": pe_bs["theta"],
                "vega": pe_bs["vega"],
            },
        })

    # Compute Max Pain
    max_pain_strike = atm
    min_pain = float("inf")
    for candidate in strikes:
        pain = 0.0
        for row in rows:
            k = row["strike"]
            if candidate > k:
                pain += (candidate - k) * row["call"]["oi"]
            if candidate < k:
                pain += (k - candidate) * row["put"]["oi"]
        if pain < min_pain:
            min_pain = pain
            max_pain_strike = int(candidate)

    atm_row = next((r for r in rows if r["is_atm"]), rows[len(rows) // 2])
    atm_iv = round((atm_row["call"]["iv"] + atm_row["put"]["iv"]) / 2.0, 2)
    pcr = round(total_pe_oi / max(total_ce_oi, 1), 2)

    return {
        "symbol": sym,
        "expiry": active_expiry,
        "expiries": expiries,
        "days_to_expiry": round(dte, 1),
        "spot": spot,
        "futures_price": round(spot * (1 + 0.068 * t_years), 2),
        "atm_strike": float(atm),
        "strike_step": step,
        "lot_size": lot_size,
        "atm_iv": atm_iv,
        "pcr": pcr,
        "max_pain": float(max_pain_strike),
        "total_ce_oi": total_ce_oi,
        "total_pe_oi": total_pe_oi,
        "rows": rows,
        "source": "mock",
    }

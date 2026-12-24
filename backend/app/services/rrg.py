"""
Relative Rotation Graph (RRG) — Julius de Kempenaer Enhanced EMA Engine
=====================================================================
Uses the exact user-provided JdK RRG algorithm with live NSE sectoral
index history fetched through NseKit.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional

import pandas as pd

from app.core.cache import cache
from app.core.config import TTL_HISTORY
from app.services.nse_service import _safe_float, nse_service

logger = logging.getLogger("rrg_service")

RRG_EMA_PERIOD = 14
RRG_ROC_PERIOD = 10
RRG_TAIL_COUNT = 8

SECTOR_INDICES: list[str] = [
    "NIFTY BANK",
    "NIFTY IT",
    "NIFTY AUTO",
    "NIFTY PHARMA",
    "NIFTY FMCG",
    "NIFTY METAL",
    "NIFTY REALTY",
    "NIFTY ENERGY",
    "NIFTY PSU BANK",
    "NIFTY INFRA",
    "NIFTY MEDIA",
    "NIFTY FIN SERVICE",
    "NIFTY HEALTHCARE",
    "NIFTY OIL & GAS",
    "NIFTY CONSUMER DURABLES",
    "NIFTY COMMODITIES",
]


def compute_ema(arr: List[float], period: int) -> List[float]:
    """Calculates Exponential Moving Average matching Julius de Kempenaer formula."""
    if not arr:
        return []
    alpha = 2.0 / (period + 1.0)
    res = [float(arr[0])]
    for i in range(1, len(arr)):
        res.append(alpha * float(arr[i]) + (1.0 - alpha) * res[-1])
    return res


def classify_quadrant(rs_ratio: float, rs_momentum: float) -> str:
    """Classifies (RS-Ratio, RS-Momentum) into Julius de Kempenaer RRG Quadrant."""
    if rs_ratio > 100.0 and rs_momentum > 100.0:
        return "LEADING"
    if rs_ratio > 100.0 and rs_momentum <= 100.0:
        return "WEAKENING"
    if rs_ratio <= 100.0 and rs_momentum <= 100.0:
        return "LAGGING"
    return "IMPROVING"


def tail_direction(rs_ratio_delta: float, rs_momentum_delta: float) -> str:
    """Classifies movement heading of the RRG head from the previous step."""
    if rs_ratio_delta > 0 and rs_momentum_delta > 0:
        return "↗ ACCELERATING"
    if rs_ratio_delta > 0 and rs_momentum_delta <= 0:
        return "→ DECELERATING"
    if rs_ratio_delta <= 0 and rs_momentum_delta > 0:
        return "↗ RECOVERING"
    return "↘ WEAKENING"


def compute_rrg(
    asset_close: List[float],
    benchmark_close: List[float],
    m: int = RRG_EMA_PERIOD,
    k: int = RRG_ROC_PERIOD,
    tail_len: int = RRG_TAIL_COUNT,
) -> Optional[Dict[str, Any]]:
    """
    Computes current RRG coordinates, quadrant, heading, distance from (100, 100),
    and chronological tail points for a single asset vs a benchmark.
    """
    length = min(len(asset_close), len(benchmark_close))
    sc = asset_close[-length:]
    bc = benchmark_close[-length:]

    min_required = m + k + m + tail_len
    if length < min_required:
        return None

    # Step 1: Raw Relative Strength
    rs = [sc[i] / bc[i] if bc[i] != 0 else 1.0 for i in range(length)]

    # Step 2: EMA of RS (period m)
    ema_rs = compute_ema(rs, m)

    # Step 3: RS_Ratio = 100 * (EMA_RS / SMA(EMA_RS, m))
    rs_ratio: List[Optional[float]] = [None] * length
    for i in range(m - 1, length):
        mean = sum(ema_rs[i - m + 1 : i + 1]) / m
        if mean != 0:
            rs_ratio[i] = 100.0 * (ema_rs[i] / mean)

    # Step 4: ROC of RS_Ratio (lookback k)
    roc_start = m - 1 + k
    roc: List[Optional[float]] = [None] * length
    for i in range(roc_start, length):
        if (
            rs_ratio[i] is not None
            and rs_ratio[i - k] is not None
            and rs_ratio[i - k] != 0
        ):
            roc[i] = (rs_ratio[i] - rs_ratio[i - k]) / rs_ratio[i - k]

    # Step 5: EMA of ROC (period m)
    valid_roc = [roc[i] if roc[i] is not None else 0.0 for i in range(roc_start, length)]
    if len(valid_roc) < m:
        return None
    ema_roc = compute_ema(valid_roc, m)

    # Step 6: RS_Momentum = 100 + 100 * EMA_ROC
    rs_mom = [100.0 + 100.0 * v for v in ema_roc]

    mom_len = len(rs_mom)
    if mom_len < tail_len + 1:
        return None

    current_mom = rs_mom[-1]
    prev_mom = rs_mom[-2]

    current_rs_idx = roc_start + mom_len - 1
    prev_rs_idx = roc_start + mom_len - 2

    current_rs = rs_ratio[current_rs_idx]
    prev_rs = rs_ratio[prev_rs_idx]

    if current_rs is None or prev_rs is None:
        return None

    # Step 7: Build Tail (chronological: oldest -> newest for charting)
    tail_points = []
    tail_rs = []
    tail_mom = []

    for t in range(tail_len - 1, -1, -1):
        midx = mom_len - 1 - t
        rsidx = roc_start + midx
        r_val = round(rs_ratio[rsidx], 2) if (rsidx < len(rs_ratio) and rs_ratio[rsidx] is not None) else None
        m_val = round(rs_mom[midx], 2) if (0 <= midx < len(rs_mom)) else None
        tail_points.append({"rs_ratio": r_val, "rs_momentum": m_val, "step": tail_len - t})
        tail_rs.append(r_val)
        tail_mom.append(m_val)

    rs_ratio_delta = round(current_rs - prev_rs, 3)
    rs_mom_delta = round(current_mom - prev_mom, 3)
    quadrant = classify_quadrant(current_rs, current_mom)
    direction = tail_direction(rs_ratio_delta, rs_mom_delta)
    distance = round(math.sqrt((current_rs - 100.0) ** 2 + (current_mom - 100.0) ** 2), 2)

    return {
        "rs_ratio": round(current_rs, 2),
        "rs_momentum": round(current_mom, 2),
        "rs_ratio_delta": rs_ratio_delta,
        "rs_momentum_delta": rs_mom_delta,
        "quadrant": quadrant,
        "direction": direction,
        "distance": distance,
        "tail_points": tail_points,
        "tail_rs": list(reversed(tail_rs)),
        "tail_mom": list(reversed(tail_mom)),
    }


def compute_rrg_batch(
    assets_close_map: Dict[str, List[float]],
    benchmark_close: List[float],
    m: int = RRG_EMA_PERIOD,
    k: int = RRG_ROC_PERIOD,
    tail_len: int = RRG_TAIL_COUNT,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for symbol, closes in assets_close_map.items():
        rrg = compute_rrg(closes, benchmark_close, m=m, k=k, tail_len=tail_len)
        if rrg is not None:
            results.append({"symbol": symbol, **rrg})
    results.sort(key=lambda x: (x["rs_ratio"], x["rs_momentum"]), reverse=True)
    return results


async def _fetch_index_series(index_name: str, period: str) -> dict[str, float]:
    """Fetch {YYYY-MM-DD: close} series for an NSE index using NseKit (cached 10m)."""
    cache_key = f"idx_series:{index_name}:{period}"
    cached = await cache.get(cache_key)
    if cached is not None:
        return cached

    client = nse_service._get_client()
    if client is None:
        return {}

    try:
        df = await nse_service._call_live(
            client.index_historical_data, index=index_name, period=period, timeout=25.0
        )
        rows = nse_service._df_to_records(df)
        series: dict[str, float] = {}
        for r in rows:
            raw_dt = r.get("Date") or r.get("DATE") or r.get("HistoricalDate") or r.get("TIMESTAMP")
            if not raw_dt:
                continue
            try:
                dt_iso = pd.to_datetime(str(raw_dt), dayfirst=True).date().isoformat()
            except Exception:
                continue
            close = _safe_float(r.get("Close") or r.get("CLOSE") or r.get("Close Price"))
            if close > 0:
                series[dt_iso] = close
        if series:
            await cache.set(cache_key, series, TTL_HISTORY)
        return series
    except Exception as exc:
        logger.warning("index_historical_data(%s, %s) failed: %s", index_name, period, exc)
        return {}


async def get_sector_rrg(
    benchmark: str = "NIFTY 50",
    period: str = "1Y",
    m: int = RRG_EMA_PERIOD,
    k: int = RRG_ROC_PERIOD,
    tail_len: int = RRG_TAIL_COUNT,
) -> dict[str, Any]:
    cache_key = f"rrg:{benchmark}:{period}:{m}:{k}:{tail_len}"
    cached = await cache.get(cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    bench_series = await _fetch_index_series(benchmark, period)
    if not bench_series:
        return {
            "benchmark": benchmark,
            "period": period,
            "m": m,
            "k": k,
            "tail_len": tail_len,
            "as_of": None,
            "bars": 0,
            "sectors": [],
            "source": "error",
            "warning": f"Could not fetch benchmark {benchmark} from NseKit.",
        }

    bench_dates = sorted(bench_series.keys())
    sectors_out: list[dict[str, Any]] = []

    for sector in SECTOR_INDICES:
        if sector == benchmark:
            continue
        sec_series = await _fetch_index_series(sector, period)
        if not sec_series:
            continue
        # Align strictly on common trading dates (oldest -> newest)
        common_dates = [d for d in bench_dates if d in sec_series]
        if len(common_dates) < m + k + m + tail_len:
            continue
        a_closes = [sec_series[d] for d in common_dates]
        b_closes = [bench_series[d] for d in common_dates]
        rrg = compute_rrg(a_closes, b_closes, m=m, k=k, tail_len=tail_len)
        if rrg is not None:
            ret_1m = (
                round(((a_closes[-1] - a_closes[-21]) / a_closes[-21]) * 100, 2)
                if len(a_closes) >= 22
                else None
            )
            sectors_out.append({
                "symbol": sector,
                "last_close": round(a_closes[-1], 2),
                "ret_1m_pct": ret_1m,
                "bars": len(common_dates),
                **rrg,
            })

    sectors_out.sort(key=lambda x: (x["rs_ratio"], x["rs_momentum"]), reverse=True)
    result = {
        "benchmark": benchmark,
        "period": period,
        "m": m,
        "k": k,
        "tail_len": tail_len,
        "as_of": bench_dates[-1],
        "bars": len(bench_dates),
        "sectors": sectors_out,
        "source": "live",
        "cached": False,
    }
    if sectors_out:
        await cache.set(cache_key, result, TTL_HISTORY)
    return result

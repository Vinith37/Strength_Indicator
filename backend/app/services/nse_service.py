import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd

from app.core.cache import cache
from app.core.config import (
    FORCE_MOCK,
    LIVE_REQUEST_TIMEOUT,
    TTL_HISTORY,
    TTL_LIVE_QUOTE,
    TTL_MARKET_STATUS,
    TTL_OPTION_CHAIN,
    TTL_REFERENCE,
)
from app.core.rate_limiter import rate_limiter
from app.services.black_scholes import LOT_SIZES_DEFAULT, bs_price_and_greeks
from app.services.indicators import compute_indicators
from app.services.mock_data import (
    STOCK_SEEDS,
    _days_until_expiry,
    mock_equity_history,
    mock_equity_quote,
    mock_expiries,
    mock_market_status,
    mock_option_chain,
)

logger = logging.getLogger("nse_service")


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "-" or val == "":
        return default
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    return int(round(_safe_float(val, float(default))))


# Common exact NSE split / bonus price adjustment factors
_CLEAN_CA_FACTORS = (
    1 / 10,  # 10:1 split
    1 / 5,   # 5:1 split
    1 / 4,   # 4:1 split / 3:1 bonus
    1 / 3,   # 3:1 split / 2:1 bonus
    2 / 5,   # 5:2 split / 3:2 bonus
    1 / 2,   # 2:1 split / 1:1 bonus
    3 / 5,   # 2:3 bonus
    2 / 3,   # 1:2 bonus
    3 / 4,   # 1:3 bonus
    4 / 5,   # 1:4 bonus
    5 / 6,   # 1:5 bonus
)


def _adjust_splits_and_bonuses(candles: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Back-adjust historical OHLCV for splits & bonuses where NSE returns unadjusted prices.

    Walks backward and detects overnight Open/PrevClose drops beyond NSE's 20% daily band
    (ratio <= 0.72), snapping to standard split/bonus ratios when within 5%.
    """
    if len(candles) < 2:
        return candles, []

    adj = [dict(c) for c in candles]
    events: list[dict[str, Any]] = []
    cum_factor = 1.0

    for i in range(len(adj) - 1, 0, -1):
        prev_close = adj[i - 1]["close"]
        curr_open = adj[i]["open"]
        if prev_close <= 0 or curr_open <= 0:
            adj[i]["open"] = round(adj[i]["open"] * cum_factor, 2)
            adj[i]["high"] = round(adj[i]["high"] * cum_factor, 2)
            adj[i]["low"] = round(adj[i]["low"] * cum_factor, 2)
            adj[i]["close"] = round(adj[i]["close"] * cum_factor, 2)
            adj[i]["volume"] = int(round(adj[i]["volume"] / cum_factor))
            continue

        # Scale current bar first using accumulated factor from later splits
        adj[i]["open"] = round(adj[i]["open"] * cum_factor, 2)
        adj[i]["high"] = round(adj[i]["high"] * cum_factor, 2)
        adj[i]["low"] = round(adj[i]["low"] * cum_factor, 2)
        adj[i]["close"] = round(adj[i]["close"] * cum_factor, 2)
        adj[i]["volume"] = int(round(adj[i]["volume"] / cum_factor))

        ratio = curr_open / prev_close
        # Detect split/bonus drop (beyond NSE 20% daily band)
        if ratio <= 0.72:
            snapped = min(_CLEAN_CA_FACTORS, key=lambda f: abs(f - ratio))
            factor = snapped if abs(snapped - ratio) / snapped <= 0.06 else ratio
            events.append({
                "date": adj[i]["time"],
                "raw_ratio": round(ratio, 4),
                "applied_factor": round(factor, 4),
            })
            cum_factor *= factor

    # Scale bar 0
    adj[0]["open"] = round(adj[0]["open"] * cum_factor, 2)
    adj[0]["high"] = round(adj[0]["high"] * cum_factor, 2)
    adj[0]["low"] = round(adj[0]["low"] * cum_factor, 2)
    adj[0]["close"] = round(adj[0]["close"] * cum_factor, 2)
    adj[0]["volume"] = int(round(adj[0]["volume"] / cum_factor))

    events.reverse()
    return adj, events


class NSEService:
    """Async bridge to NseKit (same underlying library as NseKit-MCP) with TTL cache & mock fallback."""

    def __init__(self) -> None:
        self._nse: Any = None
        self._init_attempted = False

    def _get_client(self) -> Any:
        if FORCE_MOCK:
            return None
        if not self._init_attempted:
            self._init_attempted = True
            try:
                from NseKit import NseKit  # type: ignore

                self._nse = NseKit.Nse()
                logger.info("Initialized NseKit live client")
            except Exception as exc:
                logger.warning("NseKit unavailable, using mock fallback: %s", exc)
                self._nse = None
        return self._nse

    async def _call_live(self, fn: Any, *args: Any, timeout: float = LIVE_REQUEST_TIMEOUT, **kwargs: Any) -> Any:
        await rate_limiter.acquire()
        loop = asyncio.get_running_loop()
        return await asyncio.wait_for(
            loop.run_in_executor(None, lambda: fn(*args, **kwargs)),
            timeout=timeout,
        )

    def _df_to_records(self, data: Any) -> list[dict[str, Any]]:
        if isinstance(data, pd.DataFrame):
            return data.to_dict(orient="records")
        if isinstance(data, list):
            return data
        return []

    # ------------------------------------------------------------------
    # 1. market_live_status
    # ------------------------------------------------------------------
    async def get_market_status(self) -> dict[str, Any]:
        cache_key = "market_status"
        cached = await cache.get(cache_key)
        if cached is not None:
            return {**cached, "cached": True}

        client = self._get_client()
        if client is not None:
            try:
                status_raw = self._df_to_records(await self._call_live(client.nse_market_status, "Market Status"))
                gift_raw = self._df_to_records(await self._call_live(client.nse_market_status, "Gift Nifty"))
                nifty_raw = self._df_to_records(await self._call_live(client.nse_market_status, "Nifty50"))

                base = mock_market_status()
                if status_raw:
                    first = status_raw[0]
                    st_text = str(first.get("marketStatus") or first.get("Market Status") or base["status"])
                    base["status"] = st_text
                    base["is_open"] = "open" in st_text.lower()
                if nifty_raw:
                    n = nifty_raw[0]
                    base["nifty50"] = {
                        "last": _safe_float(
                            n.get("last") or n.get("lastPrice") or n.get("casValue") or n.get("LastPrice"),
                            base["nifty50"]["last"],
                        ),
                        "change": _safe_float(
                            n.get("variation") or n.get("change") or n.get("Change"),
                            base["nifty50"]["change"],
                        ),
                        "pct_change": _safe_float(
                            n.get("percentChange") or n.get("pChange") or n.get("PercentChange"),
                            base["nifty50"]["pct_change"],
                        ),
                    }
                if gift_raw:
                    g = gift_raw[0]
                    g_last = _safe_float(g.get("LASTPRICE") or g.get("last") or g.get("LastPrice"), 0.0)
                    if g_last > 0:
                        base["gift_nifty"] = {
                            "last": g_last,
                            "change": _safe_float(g.get("DAYCHANGE") or g.get("DayChange") or g.get("change"), 0.0),
                            "pct_change": _safe_float(g.get("PERCHANGE") or g.get("PerChange") or g.get("pct_change"), 0.0),
                        }
                base["source"] = "live"
                base["cached"] = False
                await cache.set(cache_key, base, TTL_MARKET_STATUS)
                return base
            except Exception as exc:
                logger.warning("market_live_status failed, falling back to mock: %s", exc)
                fallback = mock_market_status()
                fallback["warning"] = f"Live NSE feed unavailable ({type(exc).__name__}); showing fallback data."
                await cache.set(cache_key, fallback, TTL_MARKET_STATUS)
                return {**fallback, "cached": False}

        data = mock_market_status()
        await cache.set(cache_key, data, TTL_MARKET_STATUS)
        return {**data, "cached": False}

    # ------------------------------------------------------------------
    # 2. equity_live_stock_info
    # ------------------------------------------------------------------
    async def get_equity_quote(self, symbol: str) -> dict[str, Any]:
        sym = symbol.upper().strip()
        cache_key = f"quote:{sym}"
        cached = await cache.get(cache_key)
        if cached is not None:
            return {**cached, "cached": True}

        client = self._get_client()
        if client is not None:
            try:
                raw = await self._call_live(client.cm_live_equity_info, sym)
                if isinstance(raw, dict) and raw:
                    # Handle NseKit's flat dict format (current nsekit>=0.0.51)
                    if "LastTradedPrice" in raw or "PreviousClose" in raw:
                        ltp = _safe_float(raw.get("LastTradedPrice") or raw.get("closePrice"))
                        if ltp > 0:
                            bids = [
                                {
                                    "price": _safe_float(raw.get(f"Bid Price {i}")),
                                    "quantity": _safe_int(raw.get(f"Bid Quantity {i}")),
                                    "orders": 1,
                                }
                                for i in range(1, 6)
                            ]
                            asks = [
                                {
                                    "price": _safe_float(raw.get(f"Ask Price {i}")),
                                    "quantity": _safe_int(raw.get(f"Ask Quantity {i}")),
                                    "orders": 1,
                                }
                                for i in range(1, 6)
                            ]
                            result = {
                                "symbol": sym,
                                "name": str(raw.get("CompanyName") or sym),
                                "sector": str(raw.get("Sector") or raw.get("Industry") or "Equity"),
                                "ltp": ltp,
                                "prev_close": _safe_float(raw.get("PreviousClose"), ltp),
                                "open": _safe_float(raw.get("Open"), ltp),
                                "high": _safe_float(raw.get("DayHigh"), ltp),
                                "low": _safe_float(raw.get("DayLow"), ltp),
                                "vwap": _safe_float(raw.get("VWAP"), ltp),
                                "change": _safe_float(raw.get("Change"), 0.0),
                                "pct_change": _safe_float(raw.get("PercentChange"), 0.0),
                                "volume": _safe_int(raw.get("TotalTradedVolume") or raw.get("Quantity Traded"), 0),
                                "delivery_qty": _safe_int(raw.get("DeliveryQty"), 0),
                                "delivery_pct": _safe_float(raw.get("DeliveryPercent"), 0.0),
                                "week_52_high": _safe_float(raw.get("52WeekHigh"), ltp),
                                "week_52_low": _safe_float(raw.get("52WeekLow"), ltp),
                                "depth": {
                                    "bids": bids,
                                    "asks": asks,
                                    "total_buy_qty": _safe_int(raw.get("TotalBuyQuantity"), 0),
                                    "total_sell_qty": _safe_int(raw.get("TotalSellQuantity"), 0),
                                },
                                "source": "live",
                                "cached": False,
                            }
                            await cache.set(cache_key, result, TTL_LIVE_QUOTE)
                            return result

                    info = raw.get("priceInfo") or raw.get("Price Information") or {}
                    meta = raw.get("info") or raw.get("Meta Data") or {}
                    trade = raw.get("preOpenMarket") or raw.get("Trade Information") or {}
                    sec_dp = raw.get("securityWiseDP") or {}
                    ob = raw.get("orderBook") or raw.get("Order Book") or {}
                    intra = info.get("intraDayHighLow") or {}
                    wk52 = info.get("weekHighLow") or {}

                    bids_raw = ob.get("bid") or raw.get("bid") or []
                    asks_raw = ob.get("ask") or raw.get("ask") or []
                    bids = [
                        {
                            "price": _safe_float(b.get("price")),
                            "quantity": _safe_int(b.get("quantity")),
                            "orders": _safe_int(b.get("orders"), 1),
                        }
                        for b in bids_raw[:5]
                    ]
                    asks = [
                        {
                            "price": _safe_float(a.get("price")),
                            "quantity": _safe_int(a.get("quantity")),
                            "orders": _safe_int(a.get("orders"), 1),
                        }
                        for a in asks_raw[:5]
                    ]

                    ltp = _safe_float(info.get("lastPrice") or raw.get("lastPrice"))
                    if ltp > 0:
                        fallback = mock_equity_quote(sym)
                        result = {
                            "symbol": sym,
                            "name": meta.get("companyName") or fallback["name"],
                            "sector": (raw.get("industryInfo") or {}).get("sector") or fallback["sector"],
                            "ltp": ltp,
                            "prev_close": _safe_float(info.get("previousClose"), fallback["prev_close"]),
                            "open": _safe_float(info.get("open"), fallback["open"]),
                            "high": _safe_float(intra.get("max"), fallback["high"]),
                            "low": _safe_float(intra.get("min"), fallback["low"]),
                            "vwap": _safe_float(info.get("vwap"), fallback["vwap"]),
                            "change": _safe_float(info.get("change"), fallback["change"]),
                            "pct_change": _safe_float(info.get("pChange"), fallback["pct_change"]),
                            "volume": _safe_int(sec_dp.get("quantityTraded") or trade.get("totalTradedVolume"), fallback["volume"]),
                            "delivery_qty": _safe_int(sec_dp.get("deliveryQuantity"), fallback["delivery_qty"]),
                            "delivery_pct": _safe_float(sec_dp.get("deliveryToTradedQuantity"), fallback["delivery_pct"]),
                            "week_52_high": _safe_float(wk52.get("max"), fallback["week_52_high"]),
                            "week_52_low": _safe_float(wk52.get("min"), fallback["week_52_low"]),
                            "depth": {
                                "bids": bids or fallback["depth"]["bids"],
                                "asks": asks or fallback["depth"]["asks"],
                                "total_buy_qty": _safe_int(ob.get("totalBuyQuantity"), fallback["depth"]["total_buy_qty"]),
                                "total_sell_qty": _safe_int(ob.get("totalSellQuantity"), fallback["depth"]["total_sell_qty"]),
                            },
                            "source": "live",
                            "cached": False,
                        }
                        await cache.set(cache_key, result, TTL_LIVE_QUOTE)
                        return result
            except Exception as exc:
                logger.warning("equity_live_stock_info(%s) failed: %s", sym, exc)
                fallback = mock_equity_quote(sym)
                fallback["warning"] = f"Live quote unavailable for {sym}; using fallback."
                await cache.set(cache_key, fallback, TTL_LIVE_QUOTE)
                return {**fallback, "cached": False}

        data = mock_equity_quote(sym)
        await cache.set(cache_key, data, TTL_LIVE_QUOTE)
        return {**data, "cached": False}

    # ------------------------------------------------------------------
    # 3. Historical OHLCV + built-in indicators
    # ------------------------------------------------------------------
    async def get_equity_history(self, symbol: str, timeframe: str = "1D") -> dict[str, Any]:
        sym = symbol.upper().strip()
        tf = timeframe.upper().strip()
        cache_key = f"hist:{sym}:{tf}"
        cached = await cache.get(cache_key)
        if cached is not None:
            return {**cached, "cached": True}

        candles: list[dict[str, Any]] = []
        source = "mock"
        warning: Optional[str] = None

        client = self._get_client()
        if client is not None:
            try:
                period_map = {
                    "1D": "1Y",
                    "1W": "3Y",
                    "1M": "1M",
                    "3M": "3M",
                    "6M": "6M",
                    "1Y": "1Y",
                    "2Y": "2Y",
                    "3Y": "5Y",
                    "5Y": "5Y",
                    "10Y": "10Y",
                    "MAX": "MAX",
                }
                period = period_map.get(tf, "10Y")
                hist_timeout = 60.0 if period in ("5Y", "10Y", "MAX") else 25.0
                is_index = sym in ("NIFTY", "NIFTY 50", "BANKNIFTY", "NIFTY BANK", "FINNIFTY", "MIDCPNIFTY")
                if is_index:
                    idx_name = "NIFTY 50" if sym == "NIFTY" else ("NIFTY BANK" if sym == "BANKNIFTY" else sym)
                    raw_rows = self._df_to_records(
                        await self._call_live(client.index_historical_data, index=idx_name, period=period, timeout=hist_timeout)
                    )
                else:
                    raw_rows = self._df_to_records(
                        await self._call_live(client.cm_hist_security_wise_data, symbol=sym, period=period, timeout=hist_timeout)
                    )

                has_eq = any(str(r.get("Series") or "").strip().upper() == "EQ" for r in raw_rows)
                for r in raw_rows:
                    if has_eq:
                        ser = str(r.get("Series") or "").strip().upper()
                        if ser and ser != "EQ":
                            continue
                    raw_date = r.get("Date") or r.get("DATE") or r.get("TIMESTAMP")
                    if not raw_date:
                        continue
                    try:
                        dt = pd.to_datetime(str(raw_date), dayfirst=True).date().isoformat()
                    except Exception:
                        continue
                    o = _safe_float(r.get("Open") or r.get("OPEN") or r.get("Open Price"))
                    h = _safe_float(r.get("High") or r.get("HIGH") or r.get("High Price"))
                    l = _safe_float(r.get("Low") or r.get("LOW") or r.get("Low Price"))
                    c = _safe_float(r.get("Close") or r.get("CLOSE") or r.get("Close Price") or r.get("LTP"))
                    v = _safe_int(r.get("Total Traded Quantity") or r.get("VOLUME") or r.get("Volume") or r.get("Shares Traded"))
                    if c > 0:
                        candles.append({"time": dt, "open": o or c, "high": h or c, "low": l or c, "close": c, "volume": v})
                if candles:
                    candles.sort(key=lambda x: x["time"])
                    # Deduplicate dates
                    seen = {}
                    for bar in candles:
                        seen[bar["time"]] = bar
                    candles = list(seen.values())
                    if tf == "3Y" and len(candles) > 760:
                        candles = candles[-760:]
                    source = "live"
            except Exception as exc:
                logger.warning("equity_price_history(%s) failed: %s", sym, exc)
                warning = f"Live history unavailable for {sym}; showing fallback candles."

        corporate_actions: list[dict[str, Any]] = []
        if not candles:
            candles = mock_equity_history(sym, tf)
            source = "mock"
        elif source == "live" and not (sym in ("NIFTY", "NIFTY 50", "BANKNIFTY", "NIFTY BANK", "FINNIFTY", "MIDCPNIFTY")):
            candles, corporate_actions = _adjust_splits_and_bonuses(candles)

        indicators = compute_indicators(candles)
        result = {
            "symbol": sym,
            "timeframe": tf,
            "candles": candles,
            "indicators": indicators,
            "corporate_actions": corporate_actions,
            "source": source,
            "cached": False,
        }
        if warning:
            result["warning"] = warning
        await cache.set(cache_key, result, TTL_HISTORY)
        return result

    # ------------------------------------------------------------------
    # 4. Symbol universe
    # ------------------------------------------------------------------
    async def search_symbols(self, query: str = "") -> list[dict[str, Any]]:
        q = query.upper().strip()
        items = [
            {
                "symbol": k,
                "name": v["name"],
                "sector": v["sector"],
                "ltp": v["price"],
                "pct_change": round(((v["price"] - v["prev_close"]) / v["prev_close"]) * 100, 2),
                "is_fno": True,
            }
            for k, v in STOCK_SEEDS.items()
            if k not in ("NIFTY 50", "NIFTY BANK")
        ]
        if not q:
            return items
        return [it for it in items if q in it["symbol"] or q in it["name"].upper()]

    # ------------------------------------------------------------------
    # 5. F&O Underlyings & Official Lot Sizes
    # ------------------------------------------------------------------
    async def get_fno_underlyings(self) -> dict[str, Any]:
        cache_key = "fno_underlyings"
        cached = await cache.get(cache_key)
        if cached is not None:
            return cached

        client = self._get_client()
        if client is not None:
            try:
                raw = await self._call_live(client.fno_eom_lot_size)
                if isinstance(raw, pd.DataFrame) and not raw.empty:
                    raw = raw.copy()
                    raw.columns = [str(c).strip() for c in raw.columns]
                    sym_col = next((c for c in raw.columns if c.upper() == "SYMBOL"), raw.columns[1])
                    name_col = next((c for c in raw.columns if c.upper() == "UNDERLYING"), raw.columns[0])
                    # First month column after SYMBOL holds the current contract lot size
                    lot_cols = [c for c in raw.columns if c not in (sym_col, name_col)]

                    known_indices = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50", "FPI150"}
                    indices: list[dict[str, Any]] = []
                    stocks: list[dict[str, Any]] = []
                    seen: set[str] = set()

                    for _, row in raw.iterrows():
                        sym = str(row.get(sym_col) or "").strip().upper()
                        if not sym or sym in seen or sym == "SYMBOL":
                            continue
                        seen.add(sym)
                        name = str(row.get(name_col) or sym).strip()
                        lot_val = 0
                        for lc in lot_cols:
                            v = _safe_int(row.get(lc), 0)
                            if v > 0:
                                lot_val = v
                                break
                        if lot_val <= 0:
                            lot_val = LOT_SIZES_DEFAULT.get(sym, 1)
                        # Keep global map updated so option-chain / payoff use real lot sizes
                        LOT_SIZES_DEFAULT[sym] = lot_val

                        entry = {"symbol": sym, "name": name, "lot_size": lot_val}
                        if sym in known_indices or name.upper().startswith("NIFTY "):
                            indices.append(entry)
                        else:
                            stocks.append(entry)

                    indices.sort(key=lambda x: (0 if x["symbol"] == "NIFTY" else (1 if x["symbol"] == "BANKNIFTY" else 2), x["symbol"]))
                    stocks.sort(key=lambda x: x["symbol"])
                    out = {
                        "indices": indices,
                        "stocks": stocks,
                        "total": len(indices) + len(stocks),
                        "source": "live",
                    }
                    await cache.set(cache_key, out, TTL_REFERENCE)
                    return out
            except Exception as exc:
                logger.warning("fno_eom_lot_size failed: %s", exc)

        indices_fb = [{"symbol": s, "name": s, "lot_size": LOT_SIZES_DEFAULT.get(s, 50)} for s in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")]
        stocks_fb = [{"symbol": s, "name": s, "lot_size": LOT_SIZES_DEFAULT.get(s, 100)} for s in ("RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL", "ITC", "LT", "TATAMOTORS")]
        out = {"indices": indices_fb, "stocks": stocks_fb, "total": len(indices_fb) + len(stocks_fb), "source": "mock"}
        await cache.set(cache_key, out, TTL_REFERENCE)
        return out

    # ------------------------------------------------------------------
    # 6. F&O Expiries & Lot Sizes
    # ------------------------------------------------------------------
    async def get_fno_expiries(self, symbol: str = "NIFTY") -> dict[str, Any]:
        sym = symbol.upper().strip()
        cache_key = f"expiries:{sym}"
        cached = await cache.get(cache_key)
        if cached is not None:
            return cached

        client = self._get_client()
        if client is not None:
            try:
                raw = await self._call_live(client.fno_expiry_dates, sym, "All")
                recs = self._df_to_records(raw)
                exps = []
                for r in recs:
                    if isinstance(r, str):
                        exps.append(r)
                    elif isinstance(r, dict):
                        val = r.get("Expiry") or r.get("expiryDate") or next(iter(r.values()), None)
                        if val:
                            exps.append(str(val))
                if exps:
                    out = {"symbol": sym, "expiries": exps, "lot_size": LOT_SIZES_DEFAULT.get(sym, 100), "source": "live"}
                    await cache.set(cache_key, out, TTL_REFERENCE)
                    return out
            except Exception as exc:
                logger.warning("fno_expiry_dates(%s) failed: %s", sym, exc)

        out = {"symbol": sym, "expiries": mock_expiries(), "lot_size": LOT_SIZES_DEFAULT.get(sym, 100), "source": "mock"}
        await cache.set(cache_key, out, TTL_REFERENCE)
        return out

    # ------------------------------------------------------------------
    # 6. F&O Option Chain + Greeks
    # ------------------------------------------------------------------
    async def get_option_chain(
        self, symbol: str = "NIFTY", expiry: Optional[str] = None, strike_range: int = 15
    ) -> dict[str, Any]:
        sym = symbol.upper().strip()
        cache_key = f"oc:{sym}:{expiry or 'nearest'}:{strike_range}"
        cached = await cache.get(cache_key)
        if cached is not None:
            return {**cached, "cached": True}

        client = self._get_client()
        warning: Optional[str] = None
        if client is not None:
            try:
                exp_info = await self.get_fno_expiries(sym)
                active_exp = expiry or exp_info["expiries"][0]
                chain_df = await self._call_live(
                    client.fno_live_option_chain, sym, expiry_date=active_exp, oi_mode="full"
                )
                greeks_df = await self._call_live(
                    client.fno_live_option_greek, sym, expiry_date=active_exp, greek_mode="compact", text_format=False
                )
                chain_rows = self._df_to_records(chain_df)
                greek_rows = self._df_to_records(greeks_df)

                if chain_rows:
                    greek_map: dict[float, dict[str, Any]] = {}
                    for g in greek_rows:
                        sk = _safe_float(g.get("Strike Price") or g.get("strikePrice"))
                        if sk > 0:
                            greek_map[sk] = g

                    spot = _safe_float(
                        chain_rows[0].get("Underlying_Value")
                        or chain_rows[0].get("Underlying Value")
                        or chain_rows[0].get("underlyingValue")
                    )
                    if spot <= 0:
                        spot = STOCK_SEEDS.get(sym, {"price": 24180.5})["price"]
                    dte = _days_until_expiry(active_exp)
                    t_years = dte / 365.0

                    parsed_rows = []
                    total_ce_oi = 0
                    total_pe_oi = 0
                    for r in chain_rows:
                        k = _safe_float(
                            r.get("Strike_Price")
                            or r.get("STRIKE_PRICE")
                            or r.get("Strike Price")
                            or r.get("strikePrice")
                        )
                        if k <= 0:
                            continue
                        g = greek_map.get(k, {})
                        ce_iv = _safe_float(r.get("CALLS_IV") or g.get("CE IV"), 14.0)
                        pe_iv = _safe_float(r.get("PUTS_IV") or g.get("PE IV"), 14.0)
                        ce_bs = bs_price_and_greeks(spot, k, t_years, max(0.05, ce_iv / 100.0), "CE")
                        pe_bs = bs_price_and_greeks(spot, k, t_years, max(0.05, pe_iv / 100.0), "PE")

                        ce_oi = _safe_int(r.get("CALLS_OI"))
                        pe_oi = _safe_int(r.get("PUTS_OI"))
                        total_ce_oi += ce_oi
                        total_pe_oi += pe_oi

                        parsed_rows.append({
                            "strike": k,
                            "is_atm": False,
                            "call": {
                                "oi": ce_oi,
                                "chg_oi": _safe_int(r.get("CALLS_Chng_in_OI")),
                                "volume": _safe_int(r.get("CALLS_Volume")),
                                "iv": ce_iv,
                                "ltp": _safe_float(r.get("CALLS_LTP")),
                                "net_chg": _safe_float(r.get("CALLS_Net_Chng")),
                                "delta": _safe_float(g.get("CE Delta"), ce_bs["delta"]),
                                "gamma": _safe_float(g.get("CE Gamma"), ce_bs["gamma"]),
                                "theta": _safe_float(g.get("CE Theta"), ce_bs["theta"]),
                                "vega": _safe_float(g.get("CE Vega"), ce_bs["vega"]),
                            },
                            "put": {
                                "oi": pe_oi,
                                "chg_oi": _safe_int(r.get("PUTS_Chng_in_OI")),
                                "volume": _safe_int(r.get("PUTS_Volume")),
                                "iv": pe_iv,
                                "ltp": _safe_float(r.get("PUTS_LTP")),
                                "net_chg": _safe_float(r.get("PUTS_Net_Chng")),
                                "delta": _safe_float(g.get("PE Delta"), pe_bs["delta"]),
                                "gamma": _safe_float(g.get("PE Gamma"), pe_bs["gamma"]),
                                "theta": _safe_float(g.get("PE Theta"), pe_bs["theta"]),
                                "vega": _safe_float(g.get("PE Vega"), pe_bs["vega"]),
                            },
                        })

                    if parsed_rows:
                        parsed_rows.sort(key=lambda x: x["strike"])
                        atm_idx = min(range(len(parsed_rows)), key=lambda i: abs(parsed_rows[i]["strike"] - spot))
                        parsed_rows[atm_idx]["is_atm"] = True
                        atm_strike = parsed_rows[atm_idx]["strike"]
                        lo = max(0, atm_idx - strike_range)
                        hi = min(len(parsed_rows), atm_idx + strike_range + 1)
                        sliced = parsed_rows[lo:hi]

                        step = (
                            abs(parsed_rows[atm_idx + 1]["strike"] - atm_strike)
                            if atm_idx + 1 < len(parsed_rows)
                            else STOCK_SEEDS.get(sym, {"step": 50})["step"]
                        )
                        atm_iv = round((parsed_rows[atm_idx]["call"]["iv"] + parsed_rows[atm_idx]["put"]["iv"]) / 2, 2)

                        # Max Pain
                        max_pain = atm_strike
                        min_p = float("inf")
                        for cand in [x["strike"] for x in sliced]:
                            pain = 0.0
                            for row in sliced:
                                if cand > row["strike"]:
                                    pain += (cand - row["strike"]) * row["call"]["oi"]
                                if cand < row["strike"]:
                                    pain += (row["strike"] - cand) * row["put"]["oi"]
                            if pain < min_p:
                                min_p = pain
                                max_pain = cand

                        atm_row_obj = parsed_rows[atm_idx]
                        atm_straddle = round(atm_row_obj["call"]["ltp"] + atm_row_obj["put"]["ltp"], 2)
                        max_ce_row = max(sliced, key=lambda x: x["call"]["oi"])
                        max_pe_row = max(sliced, key=lambda x: x["put"]["oi"])

                        result = {
                            "symbol": sym,
                            "expiry": active_exp,
                            "expiries": exp_info["expiries"],
                            "days_to_expiry": round(dte, 1),
                            "spot": round(spot, 2),
                            "futures_price": round(spot * (1 + 0.068 * t_years), 2),
                            "atm_strike": atm_strike,
                            "atm_straddle": atm_straddle,
                            "expected_move_pct": round((atm_straddle / spot) * 100.0, 2) if spot > 0 else 0.0,
                            "resistance_strike": max_ce_row["strike"],
                            "support_strike": max_pe_row["strike"],
                            "strike_step": step,
                            "lot_size": LOT_SIZES_DEFAULT.get(sym, 100),
                            "atm_iv": atm_iv,
                            "pcr": round(total_pe_oi / max(total_ce_oi, 1), 2),
                            "max_pain": max_pain,
                            "total_ce_oi": total_ce_oi,
                            "total_pe_oi": total_pe_oi,
                            "rows": sliced,
                            "source": "live",
                            "cached": False,
                        }
                        await cache.set(cache_key, result, TTL_OPTION_CHAIN)
                        return result
            except Exception as exc:
                logger.warning("fno_live_option_chain(%s) failed: %s", sym, exc)
                warning = f"Live option chain unavailable for {sym} ({type(exc).__name__}); using fallback."

        fallback = mock_option_chain(sym, expiry=expiry, strike_range=strike_range)
        if warning:
            fallback["warning"] = warning
        await cache.set(cache_key, fallback, TTL_OPTION_CHAIN)
        return {**fallback, "cached": False}


nse_service = NSEService()

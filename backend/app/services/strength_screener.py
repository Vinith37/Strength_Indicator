import asyncio
import json
import logging
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote
from urllib.request import Request, urlopen

from app.core.config import DB_PATH

logger = logging.getLogger("strength_screener")

# =====================================================================
# CONSTANTS (Mirrored 1:1 from Combined Google Apps Script v2)
# =====================================================================

NIFTY_SYMBOL = "^NSEI"
R360_BASE_URL = "https://www.research360.in"
IST_TZ = timezone(timedelta(hours=5, minutes=30))

MARKET_OPEN_MIN = 9 * 60 + 15     # 09:15 IST
EOD_FINAL_MIN = 15 * 60 + 35      # 15:35 IST
SESSION_MINUTES = 375             # 09:15 -> 15:30
RVOL_PACE_MIN_ELAPSED = 60

ROLLOVER_DTE_THRESHOLD = 4
HISTORY_RETENTION_DAYS = 60
WALL_MIGRATION_LOOKBACK_SESSIONS = 5

CACHE_TTL_SEC = 6 * 60 * 60       # 6 hours

R360_SYMBOL_ALIASES: dict[str, str] = {
    "MCDOWELL-N": "UNITDSPR",
    "ICICIPRULI": "ICICILIFE",
    "LTIM": "LTM",
}

MANUAL_TICKERS: list[str] = [
    "360ONE.NS", "ABB.NS", "ABCAPITAL.NS", "ACUTAAS.NS", "ADANIENSOL.NS",
    "ADANIENT.NS", "ADANIGREEN.NS", "ADANIPORTS.NS", "ADANIPOWER.NS", "ALKEM.NS",
    "AMBER.NS", "AMBUJACEM.NS", "ANANDRATHI.NS", "ANGELONE.NS", "APARINDS.NS",
    "APLAPOLLO.NS", "APOLLOHOSP.NS", "ASHOKLEY.NS", "ASIANPAINT.NS", "ASTRAL.NS",
    "AUBANK.NS", "AUROPHARMA.NS", "AXISBANK.NS", "BAJAJ-AUTO.NS", "BAJAJFINSV.NS",
    "BAJFINANCE.NS", "BANDHANBNK.NS", "BANKBARODA.NS", "BANKINDIA.NS", "BDL.NS",
    "BEL.NS", "BHARATFORG.NS", "BHARTIARTL.NS", "BHEL.NS", "BIOCON.NS",
    "BLUESTARCO.NS", "BOSCHLTD.NS", "BPCL.NS", "BRITANNIA.NS", "BSE.NS",
    "CAMS.NS", "CANBK.NS", "CDSL.NS", "CGPOWER.NS", "CHOLAFIN.NS",
    "CIPLA.NS", "COALINDIA.NS", "COCHINSHIP.NS", "COFORGE.NS", "COLPAL.NS",
    "CONCOR.NS", "COROMANDEL.NS", "CROMPTON.NS", "CUB.NS", "CUMMINSIND.NS",
    "CUPID.NS", "DABUR.NS", "DALBHARAT.NS", "DATAPATTNS.NS", "DELHIVERY.NS",
    "DIVISLAB.NS", "DIXON.NS", "DLF.NS", "DMART.NS", "DRREDDY.NS",
    "EICHERMOT.NS", "ENRIN.NS", "ETERNAL.NS", "EXIDEIND.NS", "FEDERALBNK.NS",
    "FORCEMOT.NS", "FORTIS.NS", "GAIL.NS", "GLENMARK.NS", "GMRAIRPORT.NS",
    "GODFRYPHLP.NS", "GODREJCP.NS", "GODREJPROP.NS", "GRASIM.NS", "GROWW.NS",
    "GVT&D.NS", "HAL.NS", "HAVELLS.NS", "HBLENGINE.NS", "HCLTECH.NS",
    "HDFCAMC.NS", "HDFCBANK.NS", "HDFCLIFE.NS", "HEROMOTOCO.NS", "HINDALCO.NS",
    "HINDPETRO.NS", "HINDUNILVR.NS", "HINDZINC.NS", "HYUNDAI.NS", "ICICIBANK.NS",
    "ICICIGI.NS", "ICICIPRULI.NS", "IDEA.NS", "IDFCFIRSTB.NS", "INDHOTEL.NS",
    "INDIANB.NS", "INDIGO.NS", "INDUSINDBK.NS", "INDUSTOWER.NS", "INFY.NS",
    "INOXWIND.NS", "IOC.NS", "IRFC.NS", "ITC.NS", "JINDALSTEL.NS",
    "JIOFIN.NS", "JSWENERGY.NS", "JSWSTEEL.NS", "JUBLFOOD.NS", "KALYANKJIL.NS",
    "KARURVYSYA.NS", "KAYNES.NS", "KEI.NS", "KFINTECH.NS", "KOTAKBANK.NS",
    "KPITTECH.NS", "LAURUSLABS.NS", "LENSKART.NS", "LICHSGFIN.NS", "LICI.NS",
    "LLOYDSME.NS", "LODHA.NS", "LT.NS", "LTF.NS", "LTIM.NS",
    "LUPIN.NS", "M&M.NS", "MAHABANK.NS", "MANAPPURAM.NS", "MANKIND.NS",
    "MARICO.NS", "MARUTI.NS", "MAXHEALTH.NS", "MAZDOCK.NS", "MCX.NS",
    "MFSL.NS", "MOTHERSON.NS", "MOTILALOFS.NS", "MPHASIS.NS", "MUTHOOTFIN.NS",
    "NAM-INDIA.NS", "NATIONALUM.NS", "NAUKRI.NS", "NAVINFLUOR.NS", "NBCC.NS",
    "NESTLEIND.NS", "NHPC.NS", "NMDC.NS", "NTPC.NS", "NYKAA.NS",
    "OBEROIRLTY.NS", "OFSS.NS", "OIL.NS", "ONGC.NS", "PAGEIND.NS",
    "PATANJALI.NS", "PAYTM.NS", "PERSISTENT.NS", "PETRONET.NS", "PFC.NS",
    "PGEL.NS", "PHOENIXLTD.NS", "PIDILITIND.NS", "PIIND.NS", "PNB.NS",
    "PNBHOUSING.NS", "POLICYBZR.NS", "POLYCAB.NS", "POWERGRID.NS", "POWERINDIA.NS",
    "PREMIERENE.NS", "PRESTIGE.NS", "RBLBANK.NS", "RECLTD.NS", "RELIANCE.NS",
    "RVNL.NS", "SAIL.NS", "SAMMAANCAP.NS", "SBICARD.NS", "SBILIFE.NS",
    "SBIN.NS", "SHREECEM.NS", "SHRIRAMFIN.NS", "SIEMENS.NS", "SOLARINDS.NS",
    "SONACOMS.NS", "SRF.NS", "SUNPHARMA.NS", "SUPREMEIND.NS", "SUZLON.NS",
    "SWIGGY.NS", "SYRMA.NS", "TATACONSUM.NS", "TATAELXSI.NS", "TATAPOWER.NS",
    "TATASTEEL.NS", "TCS.NS", "TDPOWERSYS.NS", "TECHM.NS", "TIINDIA.NS",
    "TITAN.NS", "TMPV.NS", "TORNTPHARM.NS", "TRENT.NS", "TVSMOTOR.NS",
    "UJJIVANSFB.NS", "ULTRACEMCO.NS", "UNIONBANK.NS", "UNITDSPR.NS", "UNOMINDA.NS",
    "UPL.NS", "VBL.NS", "VEDL.NS", "VMM.NS", "VOLTAS.NS",
    "WAAREEENER.NS", "WIPRO.NS", "WOCKPHARMA.NS", "YESBANK.NS", "ZYDUSLIFE.NS",
]

# In-memory caches & run lock
_mem_cache: dict[str, tuple[float, Any]] = {}
_run_lock = asyncio.Lock()

COMMON_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.research360.in/future-and-options/option-chain",
}


# =====================================================================
# SQLITE PERSISTENCE (Replaces Google Sheets tabs)
# =====================================================================

def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


ALL_SCREENER_HEADERS: list[str] = [
    "Ticker", "Lot_Size", "Price", "Last_Updated",
    "SMA20", "SMA50", "SMA200", "Trend_Signal",
    "RS_Value", "RS_Rating", "RS_Signal",
    "Vol_Today", "Vol20", "RVOL",
    "Breakout_50D", "Accumulation",
    "Momentum_Score", "Volatility",
    "Active_Expiry", "Expiry_DTE",
    "Highest_CE_OI_Strike", "Highest_CE_OI_Value",
    "Highest_PE_OI_Strike", "Highest_PE_OI_Value",
    "Highest_CE_Vega_Strike", "Highest_CE_Vega_Value",
    "Highest_PE_Vega_Strike", "Highest_PE_Vega_Value",
    "Upside_To_Call_Wall_%", "OI_Vega_Setup",
    "Setup_Streak_Days", "Wall_Migration", "Sustained_Signal",
    "Snapshot_Date", "Data_Mode",
]


def init_screener_tables() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS signal_history (
                date TEXT NOT NULL,
                ticker TEXT NOT NULL,
                price REAL,
                trend_signal TEXT,
                rs_value REAL,
                momentum_score INTEGER,
                active_expiry TEXT,
                highest_ce_oi_strike REAL,
                highest_pe_oi_strike REAL,
                highest_ce_vega_strike REAL,
                oi_vega_setup TEXT,
                snapshot_type TEXT,
                full_row_json TEXT,
                PRIMARY KEY (date, ticker)
            )
            """
        )
        # Safe schema migration for existing DBs
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(signal_history)").fetchall()]
        if "full_row_json" not in cols:
            conn.execute("ALTER TABLE signal_history ADD COLUMN full_row_json TEXT")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS screener_latest (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                snapshot_date TEXT,
                snapshot_type TEXT,
                last_updated TEXT,
                row_count INTEGER,
                duration_sec REAL,
                rows_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _cached(key: str, producer):
    now = time.monotonic()
    hit = _mem_cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    val = producer()
    if val is not None:
        _mem_cache[key] = (now + CACHE_TTL_SEC, val)
    return val


# =====================================================================
# DATE / MATH / RANK UTILITIES (1:1 from Apps Script)
# =====================================================================

def _now_ist() -> dict[str, Any]:
    dt = datetime.now(IST_TZ)
    return {
        "date": dt.strftime("%Y-%m-%d"),
        "time": dt.strftime("%H:%M"),
        "minutes": dt.hour * 60 + dt.minute,
    }


def _ist_date_from_unix(unix_sec: int | float) -> str:
    return datetime.fromtimestamp(unix_sec, tz=IST_TZ).strftime("%Y-%m-%d")


def _diff_days(start_str: str, end_str: str) -> int:
    try:
        s = datetime.strptime(start_str[:10], "%Y-%m-%d").date()
        e = datetime.strptime(end_str[:10], "%Y-%m-%d").date()
        return (e - s).days
    except Exception:
        return -1


def _shift_date(date_str: str, delta_days: int) -> str:
    d = datetime.strptime(date_str[:10], "%Y-%m-%d").date() + timedelta(days=delta_days)
    return d.strftime("%Y-%m-%d")


def _avg(arr: list[float]) -> Optional[float]:
    if not arr:
        return None
    return round(sum(arr) / len(arr), 2)


def _rank(scores: dict[str, Optional[float]]) -> dict[str, int]:
    entries = sorted(
        [(k, v) for k, v in scores.items() if v is not None],
        key=lambda x: x[1],
    )
    total = len(entries)
    if total == 0:
        return {}
    return {sym: round(((i + 1) / total) * 99 + 1) for i, (sym, _) in enumerate(entries)}


# =====================================================================
# CLASSIFICATION & STREAK ALGOS (Exact Apps Script Logic)
# =====================================================================

def _is_bullish_actionable(setup: str, trend: str, score: int) -> bool:
    valid = {
        "OPEN_RUNWAY_PUT_DOMINANT",
        "OPEN_RUNWAY_BUY",
        "GAMMA_SQUEEZE_ABOVE_WALL",
    }
    return setup in valid and trend in ("GREEN", "YELLOW") and int(score) >= 3


def _compute_streak(
    prior_records: list[dict[str, Any]],
    today_setup: str,
    today_trend: str,
    today_score: int,
    trading_dates: list[str],
    snapshot_date: str,
) -> int:
    if not _is_bullish_actionable(today_setup, today_trend, today_score):
        return 0
    by_date = {r["date"]: r for r in prior_records}
    streak = 1
    try:
        idx = len(trading_dates) - 1 - trading_dates[::-1].index(snapshot_date)
    except ValueError:
        for rec in reversed(prior_records):
            if not _is_bullish_actionable(rec["oi_vega_setup"], rec["trend_signal"], rec["momentum_score"]):
                break
            streak += 1
        return streak

    for k in range(idx - 1, -1, -1):
        rec = by_date.get(trading_dates[k])
        if not rec or not _is_bullish_actionable(rec["oi_vega_setup"], rec["trend_signal"], rec["momentum_score"]):
            break
        streak += 1
    return streak


def _compute_wall_migration(
    prior_records: list[dict[str, Any]],
    active_expiry: str,
    ce_oi_strike: Any,
    pe_oi_strike: Any,
    trading_dates: list[str],
    snapshot_date: str,
) -> str:
    if not active_expiry or ce_oi_strike == "" or pe_oi_strike == "":
        return ""
    try:
        idx = len(trading_dates) - 1 - trading_dates[::-1].index(snapshot_date)
        cutoff = trading_dates[max(0, idx - WALL_MIGRATION_LOOKBACK_SESSIONS)]
        candidates = [r for r in prior_records if cutoff <= r["date"] < snapshot_date]
    except ValueError:
        candidates = prior_records[-WALL_MIGRATION_LOOKBACK_SESSIONS:]

    same_exp = [
        r for r in candidates
        if r["active_expiry"] == active_expiry
        and r["highest_ce_oi_strike"] is not None
        and r["highest_pe_oi_strike"] is not None
    ]
    if not same_exp:
        return "NEW_EXPIRY_BASELINE"

    base = same_exp[0]
    ce_shift = float(ce_oi_strike) - float(base["highest_ce_oi_strike"])
    pe_shift = float(pe_oi_strike) - float(base["highest_pe_oi_strike"])

    if ce_shift > 0 and pe_shift > 0: return "BOTH_STEPPING_UP"
    if ce_shift < 0 and pe_shift < 0: return "BOTH_STEPPING_DOWN"
    if pe_shift > 0 and ce_shift < 0: return "RANGE_NARROWING"
    if pe_shift < 0 and ce_shift > 0: return "RANGE_WIDENING"
    if pe_shift > 0: return "PUT_FLOOR_RISING"
    if ce_shift > 0: return "CALL_WALL_RISING"
    if pe_shift < 0: return "PUT_FLOOR_FALLING"
    if ce_shift < 0: return "CALL_WALL_LOWERED"
    return "STEADY"


def _classify_sustained(setup: str, trend: str, score: int, streak: int, migration: str) -> str:
    if setup == "BELOW_PUT_FLOOR_BEARISH":
        return "AVOID_BEARISH"
    if setup == "NEAR_CALL_WALL_WAIT_BREAKOUT":
        return "WAIT_NEAR_WALL"

    weak_walls = {"BOTH_STEPPING_DOWN", "PUT_FLOOR_FALLING", "CALL_WALL_LOWERED", "RANGE_NARROWING"}
    walls_weak = migration in weak_walls

    if streak >= 3 and score >= 4 and not walls_weak:
        return "A+_SUSTAINED"
    if streak >= 2 and walls_weak:
        return "SUSTAINED_WALLS_WEAKENING"
    if streak >= 2:
        return "SUSTAINED_2D+"
    if streak == 1:
        return "DAY_1_NEW"
    if trend in ("GREEN", "YELLOW") and score >= 3:
        return "WATCH"
    return ""


def _sustained_rank(label: str) -> int:
    return {
        "A+_SUSTAINED": 6,
        "SUSTAINED_2D+": 5,
        "SUSTAINED_WALLS_WEAKENING": 4,
        "DAY_1_NEW": 3,
        "WATCH": 2,
        "WAIT_NEAR_WALL": 1,
        "AVOID_BEARISH": -1,
    }.get(label, 0)


def _classify_oi_vega_setup(
    price: float,
    ce_oi_strike: Any,
    ce_oi_val: Any,
    pe_oi_strike: Any,
    pe_oi_val: Any,
    ce_vega_strike: Any,
    upside_pct: float,
    trend: str,
    score: int,
) -> str:
    if pe_oi_strike != "" and price < float(pe_oi_strike):
        return "BELOW_PUT_FLOOR_BEARISH"

    is_bullish = trend in ("GREEN", "YELLOW") and score >= 3
    if price > float(ce_oi_strike):
        if ce_vega_strike != "" and float(ce_vega_strike) >= float(ce_oi_strike) and is_bullish:
            return "GAMMA_SQUEEZE_ABOVE_WALL"
        return "ABOVE_CALL_WALL"

    if 0 <= upside_pct <= 2.0:
        return "NEAR_CALL_WALL_WAIT_BREAKOUT"

    if upside_pct >= 3.5:
        if is_bullish:
            if pe_oi_val != "" and ce_oi_val != "" and float(pe_oi_val) >= float(ce_oi_val):
                return "OPEN_RUNWAY_PUT_DOMINANT"
            return "OPEN_RUNWAY_BUY"
        return "OPEN_RUNWAY_WEAK_TREND"

    return "MODERATE_RUNWAY_2_TO_3.5%" if is_bullish else "NEUTRAL_RANGE"


# =====================================================================
# NETWORK FETCHERS: YAHOO FINANCE & RESEARCH360
# =====================================================================

def _http_get_json(url: str, headers: dict[str, str], timeout: float = 12.0) -> Any:
    req = Request(url, headers=headers, method="GET")
    with urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        return json.loads(resp.read().decode("utf-8"))


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float = 12.0) -> Any:
    data = json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=data,
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        return json.loads(resp.read().decode("utf-8"))


def _fetch_yahoo_one(symbol: str) -> tuple[str, Optional[dict[str, Any]]]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol)}?range=18mo&interval=1d"
    try:
        data = _http_get_json(url, {"User-Agent": "Mozilla/5.0"}, timeout=15.0)
        r = data["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        closes_raw = q.get("close") or []
        vols_raw = q.get("volume") or []
        ts_raw = r.get("timestamp") or []

        close, volume, dates = [], [], []
        for k, c in enumerate(closes_raw):
            if c is None:
                continue
            close.append(float(c))
            v = vols_raw[k] if k < len(vols_raw) and vols_raw[k] is not None else 0
            volume.append(float(v))
            t = ts_raw[k] if k < len(ts_raw) and ts_raw[k] is not None else None
            dates.append(_ist_date_from_unix(t) if t is not None else "")

        return symbol, {
            "close": close,
            "volume": volume,
            "dates": dates,
            "lastDate": dates[-1] if dates else "",
        }
    except Exception:
        return symbol, None


def _fetch_yahoo_batch(symbols: list[str], max_workers: int = 16) -> dict[str, Optional[dict[str, Any]]]:
    out: dict[str, Optional[dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_fetch_yahoo_one, s) for s in symbols]
        for f in as_completed(futs):
            sym, val = f.result()
            out[sym] = val
    return out


def _to_r360_symbol(yahoo_ticker: str) -> str:
    base = yahoo_ticker[:-3] if yahoo_ticker.upper().endswith(".NS") else yahoo_ticker
    return R360_SYMBOL_ALIASES.get(base, base)


def _get_r360_symbols() -> list[dict[str, Any]]:
    def prod():
        try:
            js = _http_post_json(
                f"{R360_BASE_URL}/api/research360/getdata",
                {"api_name": "DER_LIST_SYMBOLS", "parameters": {"instname": ""}},
                COMMON_HEADERS,
            )
            data = js.get("data") if isinstance(js, dict) else None
            return data if isinstance(data, list) and data else None
        except Exception as exc:
            logger.warning("R360 symbol list failed: %s", exc)
            return None
    return _cached("r360_symbols_v1", prod) or []


def _get_active_expiry_info(r360_sym: str, today_str: str) -> Optional[dict[str, Any]]:
    def prod():
        try:
            js = _http_post_json(
                f"{R360_BASE_URL}/api/research360/getdata",
                {"api_name": "DER_LIST_EXPDATES", "parameters": {"instname": "", "symbol": r360_sym}},
                COMMON_HEADERS,
            )
            data = js.get("data") if isinstance(js, dict) else None
            if not isinstance(data, list) or not data:
                return None
            return [str(x.get("expdate") or "").strip()[:10] for x in data if x and x.get("expdate")]
        except Exception:
            return None

    exp_dates = _cached(f"r360_exp_v1_{r360_sym}", prod) or []
    fallback_future = None
    for exp_date in exp_dates:
        dte = _diff_days(today_str, exp_date)
        if dte < 0:
            continue
        if fallback_future is None:
            fallback_future = {"expDate": exp_date, "dte": dte}
        if dte > ROLLOVER_DTE_THRESHOLD:
            return {"expDate": exp_date, "dte": dte}
    return fallback_future


def _parse_r360_oc(js: Any) -> dict[str, Any]:
    res = {
        "valid": False,
        "lotSize": None,
        "highestCEOIStrike": None,
        "highestCEOI": -1.0,
        "highestPEOIStrike": None,
        "highestPEOI": -1.0,
        "highestCEVegaStrike": None,
        "highestCEVega": float("-inf"),
        "highestPEVegaStrike": None,
        "highestPEVega": float("-inf"),
    }
    try:
        rows = js["result"]["body"]["tableDataV2"]
        if not isinstance(rows, list) or not rows:
            return res
        res["valid"] = True
        for row in rows:
            c_obj = row.get("c") or {}
            p_obj = row.get("p") or {}
            if res["lotSize"] is None:
                ls = c_obj.get("lot_size") or p_obj.get("lot_size")
                if ls and float(ls) > 0:
                    res["lotSize"] = int(float(ls))
            strike = row.get("strike")
            if strike is None:
                continue
            strike_f = float(strike)
            ce_oi = float(c_obj.get("open_interest") or 0)
            pe_oi = float(p_obj.get("open_interest") or 0)
            if ce_oi > res["highestCEOI"]:
                res["highestCEOI"] = ce_oi
                res["highestCEOIStrike"] = strike_f
            if pe_oi > res["highestPEOI"]:
                res["highestPEOI"] = pe_oi
                res["highestPEOIStrike"] = strike_f
            try:
                ce_v = float(c_obj["vega"]) if c_obj.get("vega") is not None else None
                if ce_v is not None and ce_v > res["highestCEVega"]:
                    res["highestCEVega"] = ce_v
                    res["highestCEVegaStrike"] = strike_f
            except (ValueError, TypeError):
                pass
            try:
                pe_v = float(p_obj["vega"]) if p_obj.get("vega") is not None else None
                if pe_v is not None and pe_v > res["highestPEVega"]:
                    res["highestPEVega"] = pe_v
                    res["highestPEVegaStrike"] = strike_f
            except (ValueError, TypeError):
                pass

        if res["highestCEOI"] <= 0 and res["highestPEOI"] <= 0:
            res["valid"] = False
    except Exception:
        res["valid"] = False
    return res


def _fetch_r360_one(ticker: str, default_exp: dict[str, Any], today_str: str) -> tuple[str, dict[str, Any]]:
    r360_sym = _to_r360_symbol(ticker)
    used_exp = default_exp
    url = f"{R360_BASE_URL}/api/fno/trendlyne?endpoint=option/chain&stockCode={quote(r360_sym)}&expDate={quote(default_exp['expDate'])}"
    parsed = _parse_r360_oc(None)
    try:
        js = _http_get_json(url, COMMON_HEADERS, timeout=12.0)
        parsed = _parse_r360_oc(js)
    except Exception:
        pass

    if not parsed["valid"]:
        specific = _get_active_expiry_info(r360_sym, today_str)
        if specific and specific["expDate"] != default_exp["expDate"]:
            used_exp = specific
            try:
                url2 = f"{R360_BASE_URL}/api/fno/trendlyne?endpoint=option/chain&stockCode={quote(r360_sym)}&expDate={quote(specific['expDate'])}"
                js2 = _http_get_json(url2, COMMON_HEADERS, timeout=12.0)
                parsed = _parse_r360_oc(js2)
            except Exception:
                pass

    parsed["activeExpiry"] = used_exp["expDate"] if parsed["valid"] else ""
    parsed["expiryDTE"] = used_exp["dte"] if parsed["valid"] else ""
    return ticker, parsed


def _fetch_r360_batch(tickers: list[str], today_str: str, max_workers: int = 12) -> dict[str, dict[str, Any]]:
    default_exp = _get_active_expiry_info("RELIANCE", today_str)
    if not default_exp or not default_exp.get("expDate"):
        logger.warning("Could not fetch default expiry from Research360")
        return {}
    out: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_fetch_r360_one, t, default_exp, today_str) for t in tickers]
        for f in as_completed(futs):
            sym, val = f.result()
            out[sym] = val
    return out


def _get_combined_tickers() -> list[str]:
    ticker_set = set(MANUAL_TICKERS)
    reverse_aliases = {v: k for k, v in R360_SYMBOL_ALIASES.items()}
    index_set = {"NIFTY50", "NIFTYBANK", "NIFTYFINSERVICE", "NFTMIDSELE", "NIFTYNXT50", "NIFTYFPI"}
    for item in _get_r360_symbols():
        sym = item.get("symbol") if isinstance(item, dict) else None
        if not sym or sym in index_set:
            continue
        base = reverse_aliases.get(sym, sym)
        ticker_set.add(f"{base}.NS")
    return sorted(ticker_set)


# =====================================================================
# HISTORY LOAD / SAVE (SQLite equivalent of Signal_History tab)
# =====================================================================

def _load_prior_history(snapshot_date: str) -> dict[str, list[dict[str, Any]]]:
    cutoff = _shift_date(snapshot_date, -HISTORY_RETENTION_DAYS)
    by_ticker: dict[str, list[dict[str, Any]]] = {}
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM signal_history
            WHERE date >= ? AND date < ?
            ORDER BY date ASC
            """,
            (cutoff, snapshot_date),
        ).fetchall()
        for r in rows:
            t = r["ticker"]
            by_ticker.setdefault(t, []).append(dict(r))
    return by_ticker


def _save_history_snapshot(snapshot_date: str, history_rows: list[tuple]) -> None:
    cutoff = _shift_date(snapshot_date, -HISTORY_RETENTION_DAYS)
    with _connect() as conn:
        conn.execute("DELETE FROM signal_history WHERE date < ? OR date = ?", (cutoff, snapshot_date))
        conn.executemany(
            """
            INSERT OR REPLACE INTO signal_history (
                date, ticker, price, trend_signal, rs_value, momentum_score,
                active_expiry, highest_ce_oi_strike, highest_pe_oi_strike,
                highest_ce_vega_strike, oi_vega_setup, snapshot_type, full_row_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            history_rows,
        )
        conn.commit()


# =====================================================================
# PUBLIC API
# =====================================================================

def _run_scan_sync() -> dict[str, Any]:
    init_screener_tables()
    t0 = time.monotonic()
    symbols = _get_combined_tickers()

    nifty_res = _fetch_yahoo_batch([NIFTY_SYMBOL], max_workers=1).get(NIFTY_SYMBOL)
    if not nifty_res or len(nifty_res["close"]) < 200 or not nifty_res["lastDate"]:
        raise RuntimeError("Could not load Nifty 50 history from Yahoo Finance.")

    trading_dates = nifty_res["dates"]
    snapshot_date = nifty_res["lastDate"]
    now = _now_ist()
    is_live = (
        snapshot_date == now["date"]
        and MARKET_OPEN_MIN <= now["minutes"] < EOD_FINAL_MIN
    )
    elapsed_min = min(SESSION_MINUTES, max(0, now["minutes"] - MARKET_OPEN_MIN))
    snapshot_type = "INTRADAY" if is_live else "EOD"

    history_map = _fetch_yahoo_batch(symbols, max_workers=16)
    prior_by_ticker = _load_prior_history(snapshot_date)
    oc_map = _fetch_r360_batch(symbols, now["date"], max_workers=12)

    nifty_close = nifty_res["close"][-1]
    nifty_sma50 = _avg(nifty_res["close"][-50:]) or nifty_close
    market_healthy = nifty_close > nifty_sma50

    rs_scores: dict[str, Optional[float]] = {}
    metrics: dict[str, dict[str, Any]] = {}
    today_history_rows: list[tuple] = []
    last_updated = f"{now['date']} {now['time']}"

    for symbol in symbols:
        hist = history_map.get(symbol)
        if not hist or len(hist["close"]) < 200:
            rs_scores[symbol] = None
            continue

        close = hist["close"]
        volume = hist["volume"]
        price = close[-1]
        is_stale = hist["lastDate"] != snapshot_date

        sma20 = _avg(close[-20:])
        sma50 = _avg(close[-50:])
        sma200 = _avg(close[-200:])

        r3 = price / close[-50]
        r6 = price / close[-120]
        r12 = price / close[-200]
        nr3 = nifty_close / nifty_res["close"][-50]
        nr6 = nifty_close / nifty_res["close"][-120]
        nr12 = nifty_close / nifty_res["close"][-200]
        rs_score = round((0.4 * (r3 / nr3)) + (0.3 * (r6 / nr6)) + (0.3 * (r12 / nr12)), 3)
        rs_scores[symbol] = rs_score

        vol_today = volume[-1]
        vol20 = _avg(volume[-21:-1])
        rvol: Any = ""
        if vol20:
            eff_vol = vol_today
            if is_live and not is_stale and elapsed_min >= RVOL_PACE_MIN_ELAPSED:
                eff_vol = vol_today * (SESSION_MINUTES / elapsed_min)
            rvol = round(eff_vol / vol20, 2)

        high50 = max(close[-51:-1])
        breakout = "YES" if price >= high50 else ""

        accumulation = ""
        if rvol != "" and rvol > 1.5 and sma20 is not None and price > sma20 and price > close[-2]:
            accumulation = "ACCUMULATION"

        range20 = (max(close[-20:]) - min(close[-20:])) / price
        volatility = round(range20 * 100, 1)

        trend = "RED"
        if not market_healthy:
            trend = "MARKET_WEAK"
        else:
            if sma50 is not None and sma200 is not None and price > sma50 and sma50 > sma200 and rs_score > 1.10:
                trend = "GREEN"
            elif sma200 is not None and price > sma200:
                trend = "YELLOW"
        if range20 > 0.35:
            trend = "HIGH_VOLATILITY"

        if rs_score >= 1.30:
            rs_signal = "LEADER"
        elif rs_score >= 1.10:
            rs_signal = "STRONG"
        elif rs_score >= 1.00:
            rs_signal = "NEUTRAL"
        else:
            rs_signal = "WEAK"

        score = 0
        if sma50 is not None and price > sma50: score += 1
        if sma50 is not None and sma200 is not None and sma50 > sma200: score += 1
        if rs_score > 1.10: score += 1
        if rvol != "" and rvol > 1.5: score += 1
        if breakout == "YES": score += 1

        opt = oc_map.get(symbol) or {}
        active_expiry = opt.get("activeExpiry") or ""
        expiry_dte = opt.get("expiryDTE") if opt.get("expiryDTE") is not None else ""
        ce_oi_strike = opt.get("highestCEOIStrike") if opt.get("highestCEOIStrike") is not None else ""
        ce_oi_val = opt.get("highestCEOI") if opt.get("highestCEOI") is not None and opt.get("highestCEOI", -1) >= 0 else ""
        pe_oi_strike = opt.get("highestPEOIStrike") if opt.get("highestPEOIStrike") is not None else ""
        pe_oi_val = opt.get("highestPEOI") if opt.get("highestPEOI") is not None and opt.get("highestPEOI", -1) >= 0 else ""
        ce_vega_strike = opt.get("highestCEVegaStrike") if opt.get("highestCEVegaStrike") is not None else ""
        ce_vega_val = opt.get("highestCEVega") if opt.get("highestCEVega") is not None and opt.get("highestCEVega") != float("-inf") else ""
        pe_vega_strike = opt.get("highestPEVegaStrike") if opt.get("highestPEVegaStrike") is not None else ""
        pe_vega_val = opt.get("highestPEVega") if opt.get("highestPEVega") is not None and opt.get("highestPEVega") != float("-inf") else ""

        upside_pct: Any = ""
        oi_vega_setup = ""
        if ce_oi_strike != "" and price > 0:
            upside_pct = round(((float(ce_oi_strike) - price) / price) * 100, 2)
            oi_vega_setup = _classify_oi_vega_setup(
                price, ce_oi_strike, ce_oi_val, pe_oi_strike, pe_oi_val,
                ce_vega_strike, upside_pct, trend, score,
            )

        prior_records = prior_by_ticker.get(symbol) or []
        streak_days = 0
        wall_migration = ""
        sustained_signal = ""
        if not is_stale:
            streak_days = _compute_streak(prior_records, oi_vega_setup, trend, score, trading_dates, snapshot_date)
            wall_migration = _compute_wall_migration(prior_records, active_expiry, ce_oi_strike, pe_oi_strike, trading_dates, snapshot_date)
            sustained_signal = _classify_sustained(oi_vega_setup, trend, score, streak_days, wall_migration)

            today_history_rows.append((
                snapshot_date,
                symbol,
                round(price, 2),
                trend,
                rs_score,
                score,
                active_expiry,
                ce_oi_strike if ce_oi_strike != "" else None,
                pe_oi_strike if pe_oi_strike != "" else None,
                ce_vega_strike if ce_vega_strike != "" else None,
                oi_vega_setup,
                snapshot_type,
                None,  # populated after RS_Rating is computed below
            ))

        metrics[symbol] = {
            "Ticker": symbol,
            "Lot_Size": opt.get("lotSize") if opt.get("lotSize") is not None else "",
            "Price": round(price, 2),
            "Last_Updated": last_updated,
            "SMA20": sma20,
            "SMA50": sma50,
            "SMA200": sma200,
            "Trend_Signal": trend,
            "RS_Value": rs_score,
            "RS_Signal": rs_signal,
            "Vol_Today": int(vol_today),
            "Vol20": int(vol20) if vol20 else "",
            "RVOL": rvol,
            "Breakout_50D": breakout,
            "Accumulation": accumulation,
            "Momentum_Score": score,
            "Volatility": volatility,
            "Active_Expiry": active_expiry,
            "Expiry_DTE": expiry_dte,
            "Highest_CE_OI_Strike": ce_oi_strike,
            "Highest_CE_OI_Value": ce_oi_val,
            "Highest_PE_OI_Strike": pe_oi_strike,
            "Highest_PE_OI_Value": pe_oi_val,
            "Highest_CE_Vega_Strike": ce_vega_strike,
            "Highest_CE_Vega_Value": round(ce_vega_val, 4) if ce_vega_val != "" else "",
            "Highest_PE_Vega_Strike": pe_vega_strike,
            "Highest_PE_Vega_Value": round(pe_vega_val, 4) if pe_vega_val != "" else "",
            "Upside_To_Call_Wall_%": upside_pct,
            "OI_Vega_Setup": oi_vega_setup,
            "Setup_Streak_Days": streak_days,
            "Wall_Migration": wall_migration,
            "Sustained_Signal": sustained_signal,
            "Snapshot_Date": hist["lastDate"] if is_stale else snapshot_date,
            "Data_Mode": "STALE" if is_stale else snapshot_type,
        }

    rs_rank = _rank(rs_scores)
    rows = []
    for sym, m in metrics.items():
        m["RS_Rating"] = rs_rank.get(sym, "")
        rows.append(m)

    # Sort: most sustained first (exact 1:1 from Apps Script)
    rows.sort(
        key=lambda r: (
            _sustained_rank(r["Sustained_Signal"]),
            int(r["Momentum_Score"] or 0),
            int(r["Setup_Streak_Days"] or 0),
            float(r["RS_Value"] or 0),
        ),
        reverse=True,
    )

    # Attach full 35-parameter JSON payload (now including RS_Rating) to each history row
    enriched_history_rows = [
        (*row[:-1], json.dumps(metrics[row[1]])) for row in today_history_rows if row[1] in metrics
    ]
    _save_history_snapshot(snapshot_date, enriched_history_rows)
    duration = round(time.monotonic() - t0, 1)

    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO screener_latest (id, snapshot_date, snapshot_type, last_updated, row_count, duration_sec, rows_json)
            VALUES (1, ?, ?, ?, ?, ?, ?)
            """,
            (snapshot_date, snapshot_type, last_updated, len(rows), duration, json.dumps(rows)),
        )
        conn.commit()

    return {
        "snapshot_date": snapshot_date,
        "snapshot_type": snapshot_type,
        "last_updated": last_updated,
        "row_count": len(rows),
        "duration_sec": duration,
        "market_healthy": market_healthy,
        "rows": rows,
    }


async def run_screener_scan() -> dict[str, Any]:
    if _run_lock.locked():
        raise RuntimeError("A scan is already in progress. Please wait.")
    async with _run_lock:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _run_scan_sync)


def get_latest_screener() -> dict[str, Any]:
    init_screener_tables()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM screener_latest WHERE id = 1").fetchone()
        if not row:
            return {
                "snapshot_date": None,
                "snapshot_type": None,
                "last_updated": None,
                "row_count": 0,
                "duration_sec": 0,
                "rows": [],
            }
        return {
            "snapshot_date": row["snapshot_date"],
            "snapshot_type": row["snapshot_type"],
            "last_updated": row["last_updated"],
            "row_count": row["row_count"],
            "duration_sec": row["duration_sec"],
            "rows": json.loads(row["rows_json"] or "[]"),
        }


def get_signal_history(ticker: Optional[str] = None, limit: int = 200) -> list[dict[str, Any]]:
    init_screener_tables()
    with _connect() as conn:
        if ticker:
            rows = conn.execute(
                "SELECT * FROM signal_history WHERE ticker = ? ORDER BY date DESC LIMIT ?",
                (ticker.strip(), limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM signal_history ORDER BY date DESC, ticker ASC LIMIT ?",
                (limit,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            raw_json = d.pop("full_row_json", None)
            if raw_json:
                try:
                    full = json.loads(raw_json)
                    full.setdefault("Snapshot_Date", d.get("date"))
                    full.setdefault("Ticker", d.get("ticker"))
                    full.setdefault("Data_Mode", d.get("snapshot_type"))
                    out.append(full)
                    continue
                except Exception:
                    pass
            # Fallback for legacy rows saved before full_row_json existed
            out.append({
                "Snapshot_Date": d.get("date"),
                "Ticker": d.get("ticker"),
                "Price": d.get("price"),
                "Trend_Signal": d.get("trend_signal"),
                "RS_Value": d.get("rs_value"),
                "Momentum_Score": d.get("momentum_score"),
                "Active_Expiry": d.get("active_expiry"),
                "Highest_CE_OI_Strike": d.get("highest_ce_oi_strike"),
                "Highest_PE_OI_Strike": d.get("highest_pe_oi_strike"),
                "Highest_CE_Vega_Strike": d.get("highest_ce_vega_strike"),
                "OI_Vega_Setup": d.get("oi_vega_setup"),
                "Data_Mode": d.get("snapshot_type"),
            })
        return out


def reset_signal_history() -> dict[str, Any]:
    init_screener_tables()
    with _connect() as conn:
        cur = conn.execute("DELETE FROM signal_history")
        conn.commit()
        return {"deleted_rows": cur.rowcount}

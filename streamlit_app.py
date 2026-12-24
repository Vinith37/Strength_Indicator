"""
NSE Pulse — Streamlit Cloud Entrypoint (Styled to match the Next.js dark UI)
Reuses backend/app/services/* directly (zero duplicated math):
  1. Strength Screener (Yahoo Finance + Research360 + SQLite Signal History + .xlsx export)
  2. F&O Chain & Strategy Builder (Live Option Chain + Greeks + Opstra-style Black-Scholes Payoff)
  3. Math & Algo Reference (Strength Screener & F&O Chain & Strategy)
"""

import asyncio
import sys
from html import escape
from io import BytesIO
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.black_scholes import analyze_strategy_payoff  # noqa: E402
from app.services.db import delete_strategy, init_db, list_strategies, upsert_strategy  # noqa: E402
from app.services.nse_service import nse_service  # noqa: E402
from app.services.strength_screener import (  # noqa: E402
    ALL_SCREENER_HEADERS,
    get_latest_screener,
    get_signal_history,
    reset_signal_history,
    run_screener_scan,
)

init_db()

st.set_page_config(
    page_title="NSE Pulse — Equity & F&O Analytics",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------
# Match Next.js Dark Navy Theme (#0b0e14 canvas, #111622 cards, #2563eb blue)
# ---------------------------------------------------------------------
st.markdown(
    """
<style>
  :root {
    --bg: #0b0e14;
    --panel: #111622;
    --panel-alt: #0f1420;
    --border: #222b3e;
    --blue: #2563eb;
    --blue-hover: #3b82f6;
    --text: #e6edf7;
    --muted: #8b98b2;
  }
  .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
    background-color: var(--bg) !important;
    color: var(--text) !important;
  }
  [data-testid="stHeader"] { height: 0 !important; visibility: hidden; }
  .block-container {
    padding: 0.75rem 1.25rem 2rem 1.25rem !important;
    max-width: 100% !important;
  }
  /* Top navbar */
  .nse-topbar {
    display: flex; align-items: center; justify-content: space-between;
    background: rgba(15, 20, 32, 0.96); border-bottom: 1px solid var(--border);
    border-radius: 10px; padding: 8px 16px; margin-bottom: 12px;
    font-variant-numeric: tabular-nums;
  }
  .nse-brand { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 14px; color: #f1f5f9; }
  .nse-brand-icon {
    width: 28px; height: 28px; border-radius: 7px;
    background: rgba(37, 99, 235, 0.2); border: 1px solid rgba(59, 130, 246, 0.35);
    display: flex; align-items: center; justify-content: center; color: #60a5fa; font-size: 14px;
  }
  .nse-tickers { display: flex; align-items: center; gap: 14px; font-size: 12px; color: #cbd5e1; }
  .nse-sep { width: 1px; height: 14px; background: var(--border); }
  .nse-pill-status {
    padding: 3px 10px; border-radius: 999px; font-size: 11px; font-weight: 600;
    border: 1px solid rgba(245, 158, 11, 0.35); background: rgba(245, 158, 11, 0.12); color: #fcd34d;
  }
  .nse-pill-live {
    border-color: rgba(16, 185, 129, 0.35) !important;
    background: rgba(16, 185, 129, 0.12) !important; color: #6ee7b7 !important;
  }
  /* Tabs as blue pills */
  [data-baseweb="tab-list"] {
    background: #161c2c !important; border: 1px solid var(--border) !important;
    border-radius: 9px !important; padding: 3px !important; gap: 4px !important;
    width: fit-content !important; margin-bottom: 12px !important;
  }
  [data-baseweb="tab-highlight"], [data-baseweb="tab-border"] { display: none !important; }
  [data-baseweb="tab"] {
    border-radius: 6px !important; padding: 5px 14px !important; font-size: 12px !important;
    font-weight: 500 !important; color: #94a3b8 !important; background: transparent !important;
    height: auto !important;
  }
  [aria-selected="true"] {
    background: var(--blue) !important; color: #ffffff !important;
  }
  /* Cards */
  .nse-card {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 12px; padding: 12px 16px; margin-bottom: 10px;
  }
  .nse-kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 10px; }
  .nse-kpi {
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 10px; padding: 10px 14px; font-variant-numeric: tabular-nums;
  }
  .nse-kpi-label { font-size: 10px; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; }
  .nse-kpi-val { font-size: 20px; font-weight: 700; margin-top: 2px; }
  /* Buttons */
  .stButton > button[kind="primary"] {
    background: var(--blue) !important; border: 1px solid #3b82f6 !important;
    color: #fff !important; border-radius: 8px !important; font-size: 12px !important; font-weight: 600 !important;
  }
  .stButton > button[kind="primary"]:hover { background: var(--blue-hover) !important; }
  .stButton > button[kind="secondary"], .stDownloadButton > button {
    background: #161c2c !important; border: 1px solid var(--border) !important;
    color: #cbd5e1 !important; border-radius: 8px !important; font-size: 12px !important; font-weight: 500 !important;
  }
  /* Radio filter pills */
  [data-testid="stRadio"] > div { flex-direction: row !important; flex-wrap: wrap !important; gap: 6px !important; }
  [data-testid="stRadio"] label {
    background: var(--panel) !important; border: 1px solid var(--border) !important;
    border-radius: 7px !important; padding: 3px 10px !important; font-size: 11px !important;
    color: #94a3b8 !important; cursor: pointer !important;
  }
  [data-testid="stRadio"] label[data-checked="true"], [data-testid="stRadio"] label:has(input:checked) {
    background: rgba(37, 99, 235, 0.2) !important; border-color: rgba(59, 130, 246, 0.5) !important;
    color: #bfdbfe !important;
  }
  [data-testid="stRadio"] label > div:first-child { display: none !important; }
  /* Inputs & Metrics */
  input, select, textarea { background: #0b0e14 !important; color: var(--text) !important; border-color: var(--border) !important; }
  [data-testid="stMetric"] {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px;
  }
  /* Custom HTML Screener Table matching Next.js 1:1 */
  .nse-table-wrap {
    overflow: auto; max-height: 540px; border: 1px solid var(--border);
    border-radius: 12px; background: var(--panel);
  }
  .nse-tbl { width: 100%; border-collapse: collapse; font-size: 11px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .nse-tbl thead th {
    position: sticky; top: 0; z-index: 2; background: var(--panel-alt);
    color: #94a3b8; font-size: 10px; text-transform: uppercase; letter-spacing: 0.04em;
    padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: right;
  }
  .nse-tbl thead th:first-child { left: 0; z-index: 3; text-align: left; border-right: 1px solid var(--border); }
  .nse-tbl thead th.c { text-align: center; }
  .nse-tbl tbody td { padding: 6px 10px; border-bottom: 1px solid #1a2234; color: #e2e8f0; text-align: right; }
  .nse-tbl tbody td:first-child {
    position: sticky; left: 0; z-index: 1; background: var(--panel);
    font-weight: 600; text-align: left; border-right: 1px solid var(--border); color: #f8fafc;
  }
  .nse-tbl tbody td.c { text-align: center; }
  .nse-tbl tbody tr:hover td { background: #172034 !important; }
  .bdg {
    display: inline-block; padding: 1px 7px; border-radius: 5px; font-size: 10px; font-weight: 600;
    border: 1px solid #28334a; background: #1a2234; color: #cbd5e1;
  }
  .bdg-g { background: rgba(16,185,129,0.15); border-color: rgba(16,185,129,0.35); color: #6ee7b7; }
  .bdg-b { background: rgba(59,130,246,0.15); border-color: rgba(59,130,246,0.35); color: #93c5fd; }
  .bdg-a { background: rgba(245,158,11,0.15); border-color: rgba(245,158,11,0.35); color: #fcd34d; }
  .bdg-r { background: rgba(239,68,68,0.15); border-color: rgba(239,68,68,0.35); color: #fca5a5; }
  .math-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 16px; margin-bottom: 12px;
  }
  .math-title { font-size: 13px; font-weight: 600; color: #f1f5f9; border-bottom: 1px solid #1c2438; padding-bottom: 6px; margin-bottom: 8px; }
  .math-code {
    background: #0b0e14; border: 1px solid #1e2638; border-radius: 8px; padding: 10px 12px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: #6ee7b7;
    white-space: pre-wrap; margin-top: 6px;
  }
</style>
""",
    unsafe_allow_html=True,
)


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        new_loop = asyncio.new_event_loop()
        try:
            return new_loop.run_until_complete(coro)
        finally:
            new_loop.close()
    return asyncio.run(coro)


def _build_xlsx(sheets: dict[str, list[dict]], preferred_headers: list[str] | None = None) -> bytes:
    wb = Workbook()
    first = True
    header_fill = PatternFill(start_color="0F1420", end_color="0F1420", fill_type="solid")
    header_font = Font(bold=True, color="E6EDF7")
    for title, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = title[:31]
        if not rows:
            ws.append(preferred_headers or ["No Data"])
            continue
        headers = preferred_headers or list(rows[0].keys())
        ws.append(headers)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
        for r in rows:
            ws.append([r.get(h, "") for h in headers])
        ws.freeze_panes = "A2"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _badge(val: str) -> str:
    if not val:
        return '<span style="color:#475569">—</span>'
    cls = ""
    if val in ("A+_SUSTAINED", "GREEN", "LEADER", "BOTH_STEPPING_UP", "YES", "ACCUMULATION"):
        cls = "bdg-g"
    elif val in ("SUSTAINED_2D+", "STRONG", "OPEN_RUNWAY_PUT_DOMINANT", "OPEN_RUNWAY_BUY", "GAMMA_SQUEEZE_ABOVE_WALL", "PUT_FLOOR_RISING", "CALL_WALL_RISING"):
        cls = "bdg-b"
    elif val in ("DAY_1_NEW", "YELLOW", "SUSTAINED_WALLS_WEAKENING", "WAIT_NEAR_WALL", "NEAR_CALL_WALL_WAIT_BREAKOUT"):
        cls = "bdg-a"
    elif val in ("AVOID_BEARISH", "RED", "BELOW_PUT_FLOOR_BEARISH", "BOTH_STEPPING_DOWN", "PUT_FLOOR_FALLING", "MARKET_WEAK", "WEAK"):
        cls = "bdg-r"
    return f'<span class="bdg {cls}">{escape(val)}</span>'


def _fmt_compact(val) -> str:
    if val == "" or val is None:
        return "—"
    try:
        v = float(val)
    except (ValueError, TypeError):
        return str(val)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    if abs(v) >= 1_000:
        return f"{v / 1_000:.1f}K"
    return f"{v:g}"


SCREENER_COLS = [
    ("Ticker", "TICKER", "l"),
    ("Sustained_Signal", "SUSTAINED SIGNAL", "c"),
    ("OI_Vega_Setup", "OI + VEGA SETUP", "c"),
    ("Setup_Streak_Days", "STREAK", "r"),
    ("Wall_Migration", "WALL MIGRATION", "c"),
    ("Momentum_Score", "SCORE", "r"),
    ("Trend_Signal", "TREND", "c"),
    ("Price", "PRICE", "r"),
    ("Lot_Size", "LOT", "r"),
    ("RS_Value", "RS VAL", "r"),
    ("RS_Rating", "RS RTG", "r"),
    ("RS_Signal", "RS SIG", "c"),
    ("RVOL", "RVOL", "r"),
    ("Breakout_50D", "50D BO", "c"),
    ("Accumulation", "ACCUM", "c"),
    ("Upside_To_Call_Wall_%", "UPSIDE %", "r"),
    ("Active_Expiry", "EXPIRY", "c"),
    ("Expiry_DTE", "DTE", "r"),
    ("Highest_CE_OI_Strike", "CE OI STRK", "r"),
    ("Highest_CE_OI_Value", "CE OI", "r"),
    ("Highest_PE_OI_Strike", "PE OI STRK", "r"),
    ("Highest_PE_OI_Value", "PE OI", "r"),
    ("Highest_CE_Vega_Strike", "CE VEGA STRK", "r"),
    ("Highest_CE_Vega_Value", "CE VEGA", "r"),
    ("Highest_PE_Vega_Strike", "PE VEGA STRK", "r"),
    ("Highest_PE_Vega_Value", "PE VEGA", "r"),
    ("SMA20", "SMA20", "r"),
    ("SMA50", "SMA50", "r"),
    ("SMA200", "SMA200", "r"),
    ("Vol_Today", "VOL TODAY", "r"),
    ("Vol20", "VOL20", "r"),
    ("Volatility", "VOL %", "r"),
    ("Snapshot_Date", "SNAP DATE", "c"),
    ("Data_Mode", "MODE", "c"),
]

BADGE_COLS = {
    "Sustained_Signal", "OI_Vega_Setup", "Trend_Signal",
    "RS_Signal", "Wall_Migration", "Breakout_50D", "Accumulation",
}

# Top Navbar matching Next.js 1:1
m_status = _run_async(nse_service.get_market_status())
n50 = m_status["nifty50"]
gn = m_status["gift_nifty"]
vix = m_status["india_vix"]
n50_col = "#34d399" if n50["change"] >= 0 else "#f87171"
gn_col = "#34d399" if gn["change"] >= 0 else "#f87171"
pill_cls = "nse-pill-status nse-pill-live" if m_status["is_open"] else "nse-pill-status"
pill_txt = "● NSE Live" if m_status["is_open"] else f"● {escape(m_status['status'])}"

st.markdown(
    f"""
<div class="nse-topbar">
  <div class="nse-brand">
    <div class="nse-brand-icon">∿</div>
    <span>NSE <span style="color:#60a5fa;">Pulse</span></span>
  </div>
  <div class="nse-tickers">
    <span><span style="color:#64748b;">NIFTY</span> <strong>{n50['last']:,.1f}</strong> <span style="color:{n50_col};">{n50['pct_change']:+.2f}%</span></span>
    <div class="nse-sep"></div>
    <span><span style="color:#64748b;">GIFT NIFTY</span> <strong>{gn['last']:,.0f}</strong> <span style="color:{gn_col};">{gn['pct_change']:+.2f}%</span></span>
    <div class="nse-sep"></div>
    <span><span style="color:#64748b;">VIX</span> <strong>{vix['last']:.2f}</strong></span>
    <span class="{pill_cls}">{pill_txt}</span>
  </div>
</div>
""",
    unsafe_allow_html=True,
)

tab_screener, tab_fno, tab_math = st.tabs(
    ["📊 Strength Screener", "🗂 F&O Chain & Strategy", "Σ Math & Algo"]
)

# =====================================================================
# TAB 1: STRENGTH SCREENER
# =====================================================================
with tab_screener:
    latest = get_latest_screener()
    rows = latest.get("rows", [])

    hc1, hc2, hc3, hc4 = st.columns([3.4, 1.0, 1.0, 1.1])
    with hc1:
        snap_info = (
            f"Snapshot <b>{latest['snapshot_date']}</b> "
            f"<span class='bdg bdg-b'>{latest['snapshot_type']}</span> "
            f"({len(rows)} stocks · {latest['duration_sec']}s)"
            if latest.get("snapshot_date")
            else "No snapshot stored yet — click Run Live Scan"
        )
        st.markdown(
            f"""<div class="nse-card" style="padding:10px 14px; margin-bottom:0;">
              <div style="font-size:13px;font-weight:600;color:#f1f5f9;">Strength Indicators + OI / Vega Screener</div>
              <div style="font-size:11px;color:#8b98b2;">Yahoo Finance 18mo daily bars · Research360 Option Chain (DTE rollover &le; 4d) · {snap_info}</div>
            </div>""",
            unsafe_allow_html=True,
        )
    with hc2:
        if rows:
            hist_all = get_signal_history(limit=5000)
            xlsx_bytes = _build_xlsx(
                {"Strength_Indicators": rows, "Signal_History": hist_all},
                preferred_headers=ALL_SCREENER_HEADERS,
            )
            st.download_button(
                "⬇ Export .xlsx",
                data=xlsx_bytes,
                file_name=f"strength_screener_{latest.get('snapshot_date') or 'latest'}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
    with hc3:
        if st.button("↻ Reset History", use_container_width=True):
            reset_signal_history()
            st.info("Signal History cleared.")
            st.rerun()
    with hc4:
        if st.button("▶ Run Live Scan", type="primary", use_container_width=True):
            with st.spinner("Scanning Yahoo Finance + Research360 (~30s)..."):
                try:
                    res = _run_async(run_screener_scan())
                    st.success(f"Done: {res['row_count']} stocks in {res['duration_sec']}s")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Scan failed: {exc}")

    if rows:
        df = pd.DataFrame(rows)
        a_plus = int((df["Sustained_Signal"] == "A+_SUSTAINED").sum())
        sust_2d = int((pd.to_numeric(df["Setup_Streak_Days"], errors="coerce").fillna(0) >= 2).sum())
        green_n = int((df["Trend_Signal"] == "GREEN").sum())
        bo_n = int((df["Breakout_50D"] == "YES").sum())

        st.markdown(
            f"""
<div class="nse-kpi-grid" style="margin-top:10px;">
  <div class="nse-kpi"><div class="nse-kpi-label">A+ Sustained</div><div class="nse-kpi-val" style="color:#34d399;">{a_plus}</div></div>
  <div class="nse-kpi"><div class="nse-kpi-label">Sustained 2D+</div><div class="nse-kpi-val" style="color:#60a5fa;">{sust_2d}</div></div>
  <div class="nse-kpi"><div class="nse-kpi-label">Green Trend</div><div class="nse-kpi-val" style="color:#f1f5f9;">{green_n}</div></div>
  <div class="nse-kpi"><div class="nse-kpi-label">50D Breakouts</div><div class="nse-kpi-val" style="color:#fbbf24;">{bo_n}</div></div>
</div>
""",
            unsafe_allow_html=True,
        )

        fc1, fc2 = st.columns([3, 1])
        with fc1:
            flt = st.radio(
                "Filter",
                ["All", "A+ Sustained", "Sustained 2D+", "Day 1 New", "Green Trend", "Breakout 50D", "Accumulation", "Open Runway"],
                horizontal=True,
                label_visibility="collapsed",
            )
        with fc2:
            q = st.text_input("Filter ticker", "", placeholder="Filter ticker...", label_visibility="collapsed").strip().upper()

        filtered = []
        for r in rows:
            t = str(r.get("Ticker", ""))
            if q and q not in t.upper():
                continue
            if flt == "A+ Sustained" and r.get("Sustained_Signal") != "A+_SUSTAINED":
                continue
            if flt == "Sustained 2D+" and r.get("Sustained_Signal") not in ("A+_SUSTAINED", "SUSTAINED_2D+"):
                continue
            if flt == "Day 1 New" and r.get("Sustained_Signal") != "DAY_1_NEW":
                continue
            if flt == "Green Trend" and r.get("Trend_Signal") != "GREEN":
                continue
            if flt == "Breakout 50D" and r.get("Breakout_50D") != "YES":
                continue
            if flt == "Accumulation" and r.get("Accumulation") != "ACCUMULATION":
                continue
            if flt == "Open Runway" and not str(r.get("OI_Vega_Setup", "")).startswith("OPEN_RUNWAY"):
                continue
            filtered.append(r)

        # Render exact Next.js HTML Table with colored pills & sticky Ticker column
        th_html = "".join(
            f'<th class="{"c" if al == "c" else ""}">{lbl}</th>' for _, lbl, al in SCREENER_COLS
        )
        body_rows = []
        for r in filtered:
            tds = []
            for key, _, al in SCREENER_COLS:
                val = r.get(key, "")
                if key == "Ticker":
                    clean = str(val).replace(".NS", "")
                    tds.append(f'<td>↗ {escape(clean)}</td>')
                elif key in BADGE_COLS:
                    tds.append(f'<td class="c">{_badge(str(val or ""))}</td>')
                elif key in ("Vol_Today", "Vol20", "Highest_CE_OI_Value", "Highest_PE_OI_Value"):
                    tds.append(f'<td>{_fmt_compact(val)}</td>')
                elif key in ("Price", "SMA20", "SMA50", "SMA200"):
                    disp = f"{float(val):.2f}" if val != "" and val is not None else "—"
                    tds.append(f"<td>{disp}</td>")
                elif key == "Upside_To_Call_Wall_%":
                    disp = f"{float(val):.2f}%" if val != "" and val is not None else "—"
                    tds.append(f"<td>{disp}</td>")
                else:
                    disp = escape(str(val)) if val != "" and val is not None else "—"
                    tds.append(f'<td class="{"c" if al == "c" else ""}">{disp}</td>')
            body_rows.append(f"<tr>{''.join(tds)}</tr>")

        st.markdown(
            f'<div class="nse-table-wrap"><table class="nse-tbl"><thead><tr>{th_html}</tr></thead><tbody>{"".join(body_rows)}</tbody></table></div>',
            unsafe_allow_html=True,
        )

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
        with st.expander("🕒 Individual Stock Signal History & .xlsx Download", expanded=False):
            tickers = sorted(df["Ticker"].dropna().unique().tolist())
            sel_ticker = st.selectbox("Select stock", tickers)
            if sel_ticker:
                hrows = get_signal_history(ticker=sel_ticker, limit=500)
                if hrows:
                    hdf = pd.DataFrame(hrows)
                    hcols = [c for c in ALL_SCREENER_HEADERS if c in hdf.columns]
                    st.dataframe(hdf[hcols], use_container_width=True, hide_index=True)
                    hx = _build_xlsx({sel_ticker.replace(".NS", ""): hrows}, preferred_headers=ALL_SCREENER_HEADERS)
                    st.download_button(
                        f"⬇ Download {sel_ticker} .xlsx",
                        data=hx,
                        file_name=f"{sel_ticker.replace('.NS', '')}_signal_history.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )

# =====================================================================
# TAB 2: F&O OPTION CHAIN & STRATEGY BUILDER
# =====================================================================
with tab_fno:
    if "fno_legs" not in st.session_state:
        st.session_state.fno_legs = []

    und_data = _run_async(nse_service.get_fno_underlyings())
    all_und = und_data["indices"] + und_data["stocks"]
    und_symbols = [u["symbol"] for u in all_und]

    top1, top2, top3 = st.columns([2, 1.5, 1])
    with top1:
        fno_sym = st.selectbox("Underlying (all F&O)", und_symbols, index=0)
    with top2:
        exp_info = _run_async(nse_service.get_fno_expiries(fno_sym))
        fno_exp = st.selectbox("Expiry", exp_info["expiries"], index=0)
    with top3:
        strike_range = st.selectbox("Strike Range", [8, 12, 15, 20], index=1)

    chain = _run_async(nse_service.get_option_chain(fno_sym, expiry=fno_exp, strike_range=strike_range))
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("Spot", f"{chain['spot']:,.2f}")
    m2.metric("Futures", f"{chain['futures_price']:,.2f}")
    m3.metric("ATM IV", f"{chain['atm_iv']:.1f}%")
    m4.metric("PCR", f"{chain['pcr']:.2f}")
    m5.metric("Max Pain", f"{chain['max_pain']:,.0f}")
    straddle = chain.get("atm_straddle")
    m6.metric("Straddle", f"₹{straddle:.1f}" if straddle else "—", f"±{chain.get('expected_move_pct', 0):.2f}%" if straddle else None)

    st.markdown("#### Strategy Builder")
    tpl_cols = st.columns(8)
    templates = [
        "Short Straddle", "Long Straddle", "Short Strangle", "Iron Condor",
        "Bull Call Spread", "Bear Put Spread", "Ratio Call Spread", "Covered Call",
    ]
    rows_oc = chain["rows"]
    atm_idx = next((i for i, r in enumerate(rows_oc) if r["is_atm"]), len(rows_oc) // 2)

    def _at(offset: int):
        return rows_oc[max(0, min(len(rows_oc) - 1, atm_idx + offset))]

    def _mk(action: str, opt: str, row: dict, lots: int = 1) -> dict:
        side = row["call"] if opt == "CE" else row["put"]
        return {
            "id": f"{action}-{opt}-{row['strike']}-{len(st.session_state.fno_legs)}",
            "action": action, "option_type": opt, "strike": float(row["strike"]),
            "expiry": chain["expiry"], "lots": lots, "lot_size": int(chain["lot_size"]),
            "entry_price": float(side["ltp"]), "exit_price": None, "iv": float(side["iv"]),
            "active": True, "closed": False,
        }

    for col, tpl in zip(tpl_cols, templates):
        if col.button(tpl, use_container_width=True):
            if tpl == "Short Straddle":
                st.session_state.fno_legs = [_mk("SELL", "CE", _at(0)), _mk("SELL", "PE", _at(0))]
            elif tpl == "Long Straddle":
                st.session_state.fno_legs = [_mk("BUY", "CE", _at(0)), _mk("BUY", "PE", _at(0))]
            elif tpl == "Short Strangle":
                st.session_state.fno_legs = [_mk("SELL", "CE", _at(2)), _mk("SELL", "PE", _at(-2))]
            elif tpl == "Iron Condor":
                st.session_state.fno_legs = [_mk("SELL", "CE", _at(2)), _mk("BUY", "CE", _at(4)), _mk("SELL", "PE", _at(-2)), _mk("BUY", "PE", _at(-4))]
            elif tpl == "Bull Call Spread":
                st.session_state.fno_legs = [_mk("BUY", "CE", _at(0)), _mk("SELL", "CE", _at(3))]
            elif tpl == "Bear Put Spread":
                st.session_state.fno_legs = [_mk("BUY", "PE", _at(0)), _mk("SELL", "PE", _at(-3))]
            elif tpl == "Ratio Call Spread":
                st.session_state.fno_legs = [_mk("BUY", "CE", _at(0), 1), _mk("SELL", "CE", _at(2), 2)]
            elif tpl == "Covered Call":
                st.session_state.fno_legs = [
                    {
                        "id": "cc-fut", "action": "BUY", "option_type": "FUT",
                        "strike": float(chain["futures_price"]), "expiry": chain["expiry"],
                        "lots": 1, "lot_size": int(chain["lot_size"]),
                        "entry_price": float(chain["futures_price"]), "exit_price": None,
                        "iv": 0.0, "active": True, "closed": False,
                    },
                    _mk("SELL", "CE", _at(2), 1),
                ]
            st.rerun()

    left_p, right_p = st.columns([1.05, 1.45])
    with left_p:
        if st.session_state.fno_legs:
            leg_df = pd.DataFrame(st.session_state.fno_legs)
            edited = st.data_editor(
                leg_df[["active", "action", "option_type", "strike", "expiry", "lots", "lot_size", "entry_price", "closed", "exit_price"]],
                use_container_width=True, hide_index=True, num_rows="dynamic", key="legs_editor",
            )
            updated_legs = []
            for idx, r in edited.iterrows():
                orig = st.session_state.fno_legs[idx] if idx < len(st.session_state.fno_legs) else {}
                updated_legs.append({
                    "id": orig.get("id", f"leg-{idx}"),
                    "action": str(r.get("action") or "SELL"),
                    "option_type": str(r.get("option_type") or "CE"),
                    "strike": float(r.get("strike") or chain["atm_strike"]),
                    "expiry": str(r.get("expiry") or fno_exp),
                    "lots": max(1, int(r.get("lots") or 1)),
                    "lot_size": max(1, int(r.get("lot_size") or chain["lot_size"])),
                    "entry_price": max(0.0, float(r.get("entry_price") or 0.0)),
                    "closed": bool(r.get("closed", False)),
                    "exit_price": float(r["exit_price"]) if pd.notna(r.get("exit_price")) else None,
                    "iv": float(orig.get("iv", chain["atm_iv"])),
                    "active": bool(r.get("active", True)),
                })
            st.session_state.fno_legs = updated_legs
            sc1, sc2, sc3 = st.columns([2, 1, 1])
            sname = sc1.text_input("Strategy name", f"{fno_sym} Strategy", label_visibility="collapsed")
            if sc2.button("Save", type="primary", use_container_width=True):
                upsert_strategy({"name": sname, "symbol": fno_sym, "expiry": fno_exp, "legs": updated_legs})
                st.success(f"Saved {sname}")
            if sc3.button("Clear", use_container_width=True):
                st.session_state.fno_legs = []
                st.rerun()
        else:
            st.info("Click a strategy template above to populate legs.")

        saved = list_strategies()
        if saved:
            st.caption("SAVED STRATEGIES")
            for s in saved[:8]:
                bc1, bc2 = st.columns([4, 1])
                if bc1.button(f"{s['name']} ({s['symbol']})", key=f"ld-{s['id']}", use_container_width=True):
                    st.session_state.fno_legs = s["legs"]
                    st.rerun()
                if bc2.button("✕", key=f"dl-{s['id']}", use_container_width=True):
                    delete_strategy(s["id"])
                    st.rerun()

    with right_p:
        sl1, sl2, sl3 = st.columns(3)
        t_spot = sl1.slider("Target Spot", float(chain["spot"] * 0.9), float(chain["spot"] * 1.1), float(chain["spot"]))
        t_dte = sl2.slider("Target DTE", 0.0, max(1.0, float(chain["days_to_expiry"])), float(chain["days_to_expiry"]), 0.5)
        iv_sh = sl3.slider("IV Shift (%)", -15.0, 15.0, 0.0, 0.5)

        payoff = analyze_strategy_payoff(
            spot=chain["spot"], legs=st.session_state.fno_legs,
            days_to_expiry=chain["days_to_expiry"], target_dte=t_dte,
            iv_shift_pct=iv_sh, target_spot=t_spot, lot_size=chain["lot_size"],
        )
        pk1, pk2, pk3, pk4 = st.columns(4)
        pk1.metric("Max Profit", "Unlimited" if payoff["is_unlimited_profit"] else f"₹{payoff['max_profit']:,.0f}", f"{payoff['roi_pct']}%" if payoff.get("roi_pct") is not None else None)
        pk2.metric("Max Loss", "Unlimited" if payoff["is_unlimited_loss"] else f"₹{payoff['max_loss']:,.0f}")
        pk3.metric("PoP", f"{payoff['pop_pct']:.1f}%")
        pk4.metric("Realized P&L", f"₹{payoff.get('realized_pnl', 0):,.0f}")

        if payoff["points"]:
            pdf = pd.DataFrame(payoff["points"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=pdf["spot"], y=pdf["expiry_pnl"], name="Expiry P&L", line=dict(color="#10b981", width=2.5), fill="tozeroy", fillcolor="rgba(16,185,129,0.14)"))
            fig.add_trace(go.Scatter(x=pdf["spot"], y=pdf["target_pnl"], name="T+0 / Target P&L", line=dict(color="#3b82f6", width=2, dash="dash")))
            fig.add_vline(x=chain["spot"], line_dash="dot", line_color="#f59e0b", annotation_text="Spot")
            fig.add_hline(y=0, line_color="#475569", line_width=1)
            fig.update_layout(template="plotly_dark", paper_bgcolor="#0b0e14", plot_bgcolor="#0b0e14", height=320, margin=dict(l=10, r=10, t=25, b=10))
            st.plotly_chart(fig, use_container_width=True)

    st.divider()
    oc_flat = [
        {
            "CE OI": r["call"]["oi"], "CE ChgOI": r["call"]["chg_oi"], "CE IV": r["call"]["iv"],
            "CE Δ": r["call"]["delta"], "CE LTP": r["call"]["ltp"], "Strike": r["strike"],
            "PE LTP": r["put"]["ltp"], "PE Δ": r["put"]["delta"], "PE IV": r["put"]["iv"],
            "PE ChgOI": r["put"]["chg_oi"], "PE OI": r["put"]["oi"],
        }
        for r in rows_oc
    ]
    st.dataframe(pd.DataFrame(oc_flat), use_container_width=True, hide_index=True, height=380)

# =====================================================================
# TAB 3: MATH & ALGO REFERENCE
# =====================================================================
with tab_math:
    m_sub1, m_sub2 = st.tabs(["Strength Screener", "F&O Chain & Strategy"])
    with m_sub1:
        st.markdown(
            """
<div class="math-card"><div class="math-title">1. Moving Averages &amp; Market Regime</div>
<div class="math-code">SMA(N) = mean(close[-N:])  for N ∈ {20, 50, 200}
market_healthy = (Nifty_Close > Nifty_SMA50)</div></div>
<div class="math-card"><div class="math-title">2. Relative Strength vs NIFTY 50 (^NSEI)</div>
<div class="math-code">RS_Value  = 0.4*(r3/nr3) + 0.3*(r6/nr6) + 0.3*(r12/nr12)
RS_Rating = round(((rank_index + 1) / total_stocks) * 99 + 1)   // 1..99</div></div>
<div class="math-card"><div class="math-title">3. RVOL (Pace-Adjusted), Breakout &amp; Momentum Score (0–5)</div>
<div class="math-code">Vol20 = mean(volume[-21:-1])
if is_live and elapsed_min >= 60: effective_vol = vol_today * (375 / elapsed_min)
RVOL = effective_vol / Vol20
Momentum_Score = (Price>SMA50) + (SMA50>SMA200) + (RS>1.10) + (RVOL>1.5) + (Breakout_50D)</div></div>
<div class="math-card"><div class="math-title">4. Expiry Rollover (DTE &gt; 4), OI/Vega Setup &amp; Sustained Sort</div>
<div class="math-code">Upside_To_Call_Wall_% = ((CE_OI_Strike - Price) / Price) * 100
Sort Key (desc): (Sustained_Rank, Momentum_Score, Setup_Streak_Days, RS_Value)</div></div>
""",
            unsafe_allow_html=True,
        )
    with m_sub2:
        st.markdown(
            """
<div class="math-card"><div class="math-title">1. Black-Scholes-Merton Pricing (r = 6.8% India T-Bill)</div>
<div class="math-code">d1 = [ln(S/K) + (r + 0.5·σ²)·T] / (σ·√T),   d2 = d1 - σ·√T
C  = S·N(d1) - K·e^(-rT)·N(d2),   P = K·e^(-rT)·N(-d2) - S·N(-d1)</div></div>
<div class="math-card"><div class="math-title">2. Multi-Expiry Payoff &amp; Closed-Leg Realized P&amp;L</div>
<div class="math-code">Closed Leg: Realized_PnL += sign × (exit_price - entry_price) × lots × lot_size
Shifts BOTH Expiry &amp; T+0 curves vertically; 0 Greeks, 0 margin.</div></div>
<div class="math-card"><div class="math-title">3. Analytical Lognormal-CDF PoP &amp; ±σ Expected-Move Bands</div>
<div class="math-code">μ = ln(S) + (r - 0.5·σ_avg²)·T,   sd = σ_avg·√T
PoP = Σ [F(b) - F(a)] across profitable breakeven intervals
σ_move = Spot × (ATM_IV / 100) × √(DTE / 365)</div></div>
""",
            unsafe_allow_html=True,
        )

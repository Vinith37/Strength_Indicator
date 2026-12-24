"""
NSE Pulse — Streamlit Cloud Entrypoint
Reuses backend/app/services/* directly (zero duplicated math):
  1. Strength Screener (Yahoo Finance + Research360 + SQLite Signal History + .xlsx export)
  2. F&O Chain & Strategy Builder (Live Option Chain + Greeks + Opstra-style Black-Scholes Payoff)
  3. Math & Algo Reference (Strength Screener & F&O Chain & Strategy)
"""

import asyncio
import sys
from io import BytesIO
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

# Make backend/app importable on Streamlit Cloud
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
    page_title="NSE Pulse — Strength Screener & F&O Analytics",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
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


# Header bar
m_status = _run_async(nse_service.get_market_status())
c1, c2, c3, c4 = st.columns([3, 1.4, 1.4, 1.2])
with c1:
    st.markdown("### 📈 **NSE Pulse** — Strength Screener & F&O Analytics")
with c2:
    n50 = m_status["nifty50"]
    st.metric("NIFTY 50", f"{n50['last']:,.2f}", f"{n50['pct_change']:+.2f}%")
with c3:
    gn = m_status["gift_nifty"]
    st.metric("GIFT NIFTY", f"{gn['last']:,.2f}", f"{gn['pct_change']:+.2f}%")
with c4:
    st.metric("INDIA VIX", f"{m_status['india_vix']['last']:.2f}", m_status["status"])

tab_screener, tab_fno, tab_math = st.tabs(
    ["Strength Screener", "F&O Chain & Strategy", "Math & Algo"]
)

# =====================================================================
# TAB 1: STRENGTH SCREENER
# =====================================================================
with tab_screener:
    latest = get_latest_screener()
    rows = latest.get("rows", [])

    col_a, col_b, col_c, col_d = st.columns([2.2, 1.2, 1.2, 1.2])
    with col_a:
        if latest.get("snapshot_date"):
            st.caption(
                f"Snapshot: **{latest['snapshot_date']}** ({latest['snapshot_type']}) · "
                f"**{len(rows)}** stocks · {latest['duration_sec']}s"
            )
        else:
            st.caption("No snapshot stored yet — click **Run Live Scan** to fetch live data.")
    with col_b:
        if st.button("▶ Run Live Scan", type="primary", use_container_width=True):
            with st.spinner("Scanning Yahoo Finance + Research360 (~30–45s)..."):
                try:
                    res = _run_async(run_screener_scan())
                    st.success(f"Scanned {res['row_count']} stocks in {res['duration_sec']}s")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Scan failed: {exc}")
    with col_c:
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
    with col_d:
        if st.button("🗑 Reset History", use_container_width=True):
            reset_signal_history()
            st.info("Signal History cleared.")
            st.rerun()

    if rows:
        df = pd.DataFrame(rows)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("A+ Sustained", int((df["Sustained_Signal"] == "A+_SUSTAINED").sum()))
        k2.metric("Sustained 2D+", int((pd.to_numeric(df["Setup_Streak_Days"], errors="coerce").fillna(0) >= 2).sum()))
        k3.metric("Green Trend", int((df["Trend_Signal"] == "GREEN").sum()))
        k4.metric("50D Breakouts", int((df["Breakout_50D"] == "YES").sum()))

        fc1, fc2 = st.columns([2, 1])
        with fc1:
            flt = st.radio(
                "Filter",
                ["All", "A+ Sustained", "Sustained 2D+", "Day 1 New", "Green Trend", "Breakout 50D", "Accumulation"],
                horizontal=True,
                label_visibility="collapsed",
            )
        with fc2:
            q = st.text_input("Search ticker", "", placeholder="Filter ticker...").strip().upper()

        fdf = df.copy()
        if q:
            fdf = fdf[fdf["Ticker"].str.upper().str.contains(q, na=False)]
        if flt == "A+ Sustained":
            fdf = fdf[fdf["Sustained_Signal"] == "A+_SUSTAINED"]
        elif flt == "Sustained 2D+":
            fdf = fdf[fdf["Sustained_Signal"].isin(["A+_SUSTAINED", "SUSTAINED_2D+"])]
        elif flt == "Day 1 New":
            fdf = fdf[fdf["Sustained_Signal"] == "DAY_1_NEW"]
        elif flt == "Green Trend":
            fdf = fdf[fdf["Trend_Signal"] == "GREEN"]
        elif flt == "Breakout 50D":
            fdf = fdf[fdf["Breakout_50D"] == "YES"]
        elif flt == "Accumulation":
            fdf = fdf[fdf["Accumulation"] == "ACCUMULATION"]

        ordered_cols = [c for c in ALL_SCREENER_HEADERS if c in fdf.columns]
        st.dataframe(fdf[ordered_cols], use_container_width=True, height=460, hide_index=True)

        st.divider()
        st.subheader("Individual Stock Signal History")
        tickers = sorted(df["Ticker"].dropna().unique().tolist())
        sel_ticker = st.selectbox("Select stock to inspect history", tickers)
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
            else:
                st.caption("No historical snapshots stored for this stock yet.")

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

    # Strategy Builder Controls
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
            "action": action,
            "option_type": opt,
            "strike": float(row["strike"]),
            "expiry": chain["expiry"],
            "lots": lots,
            "lot_size": int(chain["lot_size"]),
            "entry_price": float(side["ltp"]),
            "exit_price": None,
            "iv": float(side["iv"]),
            "active": True,
            "closed": False,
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
                        "id": "cc-fut",
                        "action": "BUY",
                        "option_type": "FUT",
                        "strike": float(chain["futures_price"]),
                        "expiry": chain["expiry"],
                        "lots": 1,
                        "lot_size": int(chain["lot_size"]),
                        "entry_price": float(chain["futures_price"]),
                        "exit_price": None,
                        "iv": 0.0,
                        "active": True,
                        "closed": False,
                    },
                    _mk("SELL", "CE", _at(2), 1),
                ]
            st.rerun()

    # Manual Add Position
    with st.expander("➕ Add Position Manually", expanded=False):
        ap1, ap2, ap3, ap4, ap5, ap6, ap7 = st.columns([1.2, 1.2, 1.2, 1, 1, 1.2, 1.2])
        seg = ap1.selectbox("Segment", ["Options", "Futures"])
        act = ap2.selectbox("Side", ["SELL", "BUY"])
        strike_opts = [r["strike"] for r in rows_oc]
        stk = ap3.selectbox("Strike", strike_opts, index=min(atm_idx, len(strike_opts) - 1))
        otype = ap4.selectbox("Type", ["CE", "PE"])
        lots_in = ap5.number_input("Lots", min_value=1, value=1)
        lsize_in = ap6.number_input("Lot Size", min_value=1, value=int(chain["lot_size"]))
        if ap7.button("Add", type="primary", use_container_width=True):
            if seg == "Futures":
                st.session_state.fno_legs.append({
                    "id": f"fut-{len(st.session_state.fno_legs)}",
                    "action": act,
                    "option_type": "FUT",
                    "strike": float(chain["futures_price"]),
                    "expiry": fno_exp,
                    "lots": int(lots_in),
                    "lot_size": int(lsize_in),
                    "entry_price": float(chain["futures_price"]),
                    "exit_price": None,
                    "iv": 0.0,
                    "active": True,
                    "closed": False,
                })
            else:
                row = next(r for r in rows_oc if r["strike"] == stk)
                side = row["call"] if otype == "CE" else row["put"]
                st.session_state.fno_legs.append({
                    "id": f"{act}-{otype}-{stk}-{len(st.session_state.fno_legs)}",
                    "action": act,
                    "option_type": otype,
                    "strike": float(stk),
                    "expiry": fno_exp,
                    "lots": int(lots_in),
                    "lot_size": int(lsize_in),
                    "entry_price": float(side["ltp"]),
                    "exit_price": None,
                    "iv": float(side["iv"]),
                    "active": True,
                    "closed": False,
                })
            st.rerun()

    left_p, right_p = st.columns([1.05, 1.45])
    with left_p:
        if st.session_state.fno_legs:
            st.caption("Edit lots, lot size, entry/exit price, active, or closed status directly:")
            leg_df = pd.DataFrame(st.session_state.fno_legs)
            edited = st.data_editor(
                leg_df[["active", "action", "option_type", "strike", "expiry", "lots", "lot_size", "entry_price", "closed", "exit_price"]],
                use_container_width=True,
                hide_index=True,
                num_rows="dynamic",
                key="legs_editor",
            )
            # Sync edits back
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
            if sc2.button("Save", use_container_width=True):
                upsert_strategy({"name": sname, "symbol": fno_sym, "expiry": fno_exp, "legs": updated_legs})
                st.success(f"Saved {sname}")
            if sc3.button("Clear", use_container_width=True):
                st.session_state.fno_legs = []
                st.rerun()
        else:
            st.info("Click a strategy template above or use **Add Position Manually**.")

        saved = list_strategies()
        if saved:
            st.markdown("**Saved Strategies**")
            for s in saved[:8]:
                bc1, bc2 = st.columns([4, 1])
                if bc1.button(f"Load: {s['name']} ({s['symbol']})", key=f"ld-{s['id']}", use_container_width=True):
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
            spot=chain["spot"],
            legs=st.session_state.fno_legs,
            days_to_expiry=chain["days_to_expiry"],
            target_dte=t_dte,
            iv_shift_pct=iv_sh,
            target_spot=t_spot,
            lot_size=chain["lot_size"],
        )

        pk1, pk2, pk3, pk4 = st.columns(4)
        pk1.metric("Max Profit", "Unlimited" if payoff["is_unlimited_profit"] else f"₹{payoff['max_profit']:,.0f}", f"{payoff['roi_pct']}%" if payoff.get("roi_pct") is not None else None)
        pk2.metric("Max Loss", "Unlimited" if payoff["is_unlimited_loss"] else f"₹{payoff['max_loss']:,.0f}")
        pk3.metric("PoP", f"{payoff['pop_pct']:.1f}%")
        pk4.metric("Realized P&L", f"₹{payoff.get('realized_pnl', 0):,.0f}")

        if payoff["points"]:
            pdf = pd.DataFrame(payoff["points"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=pdf["spot"], y=pdf["expiry_pnl"], name="Expiry P&L", line=dict(color="#10b981", width=2.5), fill="tozeroy", fillcolor="rgba(16,185,129,0.12)"))
            fig.add_trace(go.Scatter(x=pdf["spot"], y=pdf["target_pnl"], name="T+0 / Target P&L", line=dict(color="#3b82f6", width=2, dash="dash")))
            fig.add_vline(x=chain["spot"], line_dash="dot", line_color="#f59e0b", annotation_text="Spot")
            fig.add_hline(y=0, line_color="#475569", line_width=1)
            fig.update_layout(template="plotly_dark", height=320, margin=dict(l=10, r=10, t=25, b=10), xaxis_title="Spot Price", yaxis_title="P&L (₹)")
            st.plotly_chart(fig, use_container_width=True)

            g = payoff["net_greeks"]
            st.caption(f"**Breakevens:** {payoff['breakevens']} · **Δ** {g['delta']} · **Θ** {g['theta']} · **Γ** {g['gamma']} · **ν** {g['vega']} · **Est. Margin** ₹{payoff['estimated_margin']:,.0f}")

    st.divider()
    st.markdown(f"#### Live Option Chain — {fno_sym} ({chain['expiry']})")
    oc_flat = []
    for r in rows_oc:
        oc_flat.append({
            "CE OI": r["call"]["oi"], "CE ChgOI": r["call"]["chg_oi"], "CE IV": r["call"]["iv"],
            "CE Δ": r["call"]["delta"], "CE LTP": r["call"]["ltp"],
            "Strike": r["strike"],
            "PE LTP": r["put"]["ltp"], "PE Δ": r["put"]["delta"], "PE IV": r["put"]["iv"],
            "PE ChgOI": r["put"]["chg_oi"], "PE OI": r["put"]["oi"],
        })
    st.dataframe(pd.DataFrame(oc_flat), use_container_width=True, hide_index=True, height=380)

# =====================================================================
# TAB 3: MATH & ALGO REFERENCE
# =====================================================================
with tab_math:
    m_sub1, m_sub2 = st.tabs(["Strength Screener", "F&O Chain & Strategy"])
    with m_sub1:
        st.markdown("""
- **Moving Averages & Regime:** `SMA20`, `SMA50`, `SMA200`; `market_healthy = Nifty_Close > Nifty_SMA50`
- **Relative Strength vs `^NSEI`:** `RS_Value = 0.4*(r3/nr3) + 0.3*(r6/nr6) + 0.3*(r12/nr12)` · `RS_Rating` percentile `1..99`
- **RVOL (Pace-Adjusted):** `Vol20 = mean(volume[-21:-1])`; during live hours after 60m elapsed, `effective_vol = vol_today * (375 / elapsed_min)`
- **Breakout & Accumulation:** `Breakout_50D` if `Price >= max(close[-51:-1])`; `ACCUMULATION` if `RVOL > 1.5` & `Price > SMA20` & `Price > close[-2]`
- **Trend & Momentum Score (0–5):** `+1` each for `Price > SMA50`, `SMA50 > SMA200`, `RS > 1.10`, `RVOL > 1.5`, `Breakout_50D`
- **Expiry Rollover (`DTE > 4`) & OI/Vega Setup:** `Upside_To_Call_Wall_% = ((CE_OI_Strike - Price) / Price) * 100`
- **Signal History Streak & Wall Migration:** Strictly consecutive NSE trading sessions; 5-session lookback on same `Active_Expiry`
- **Sort Key (desc):** `(Sustained_Rank, Momentum_Score, Setup_Streak_Days, RS_Value)`
        """)
    with m_sub2:
        st.markdown("""
- **Black-Scholes-Merton (`r = 6.8%`):** `d1 = [ln(S/K) + (r + 0.5σ²)T] / (σ√T)`, `d2 = d1 - σ√T`
- **Greeks:** Additive across open legs (`Δ = +1.0` for `FUT/Equity`, `0` for closed legs)
- **Multi-Expiry Payoff:** Each leg computes its own remaining DTE from its `expiry` date relative to nearest open expiry
- **Closed-Leg Realized P&L:** `sign × (exit_price - entry_price) × lots × lot_size` shifts both Expiry & T+0 curves vertically
- **Analytical PoP:** Integrates lognormal CDF `N((ln(x)-μ)/sd)` across profitable intervals between exact breakevens
- **Option Chain Metrics:** `PCR = Put_OI/Call_OI`, `Max Pain`, `ATM Straddle`, `Expected Move %`, `S/R` walls, `±1σ/±2σ` bands
        """)

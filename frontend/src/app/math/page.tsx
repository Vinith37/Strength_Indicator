"use client";

import React, { useState } from "react";
import { BarChart3, Compass, Layers, Sigma } from "lucide-react";

function Card({
  title,
  badge,
  children,
}: {
  title: string;
  badge?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-xl border border-[#222b3e] bg-[#111622] p-4 space-y-2.5">
      <div className="flex items-center justify-between gap-2 border-b border-[#1c2438] pb-2">
        <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
        {badge && (
          <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[10px] font-medium text-blue-300">
            {badge}
          </span>
        )}
      </div>
      <div className="space-y-2 text-xs leading-relaxed text-slate-300">{children}</div>
    </section>
  );
}

function Formula({ children }: { children: React.ReactNode }) {
  return (
    <pre className="overflow-x-auto rounded-lg border border-[#1e2638] bg-[#0b0e14] px-3 py-2 font-mono text-[11px] text-emerald-300 leading-relaxed">
      {children}
    </pre>
  );
}

export default function MathAlgoPage() {
  const [tab, setTab] = useState<"screener" | "fno" | "rrg">("screener");

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-4 p-4 lg:p-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#222b3e] bg-[#111622] px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <Sigma className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-slate-100">Math &amp; Algorithms Reference</h1>
            <p className="text-xs text-slate-400">
              Exact formulas, thresholds, and quantitative models powering both workspaces.
            </p>
          </div>
        </div>

        {/* Sub-division switcher */}
        <div className="flex items-center gap-1 rounded-lg border border-[#222b3e] bg-[#0b0e14] p-1">
          <button
            onClick={() => setTab("screener")}
            className={`flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-medium transition ${
              tab === "screener"
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:bg-[#1c2438] hover:text-slate-100"
            }`}
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Strength Screener
          </button>
          <button
            onClick={() => setTab("fno")}
            className={`flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-medium transition ${
              tab === "fno"
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:bg-[#1c2438] hover:text-slate-100"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            F&amp;O Chain &amp; Strategy
          </button>
          <button
            onClick={() => setTab("rrg")}
            className={`flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-medium transition ${
              tab === "rrg"
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:bg-[#1c2438] hover:text-slate-100"
            }`}
          >
            <Compass className="h-3.5 w-3.5" />
            Sector Rotation
          </button>
        </div>
      </div>

      {tab === "screener" ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card title="1. Moving Averages &amp; Market Regime" badge="Yahoo 18mo Daily">
            <p>
              Daily bars are fetched from Yahoo Finance (<code>range=18mo, interval=1d</code>) with{" "}
              <code>close</code>, <code>volume</code>, and IST <code>date</code> aligned by index so
              null closes never shift volume or calendar dates.
            </p>
            <Formula>{`SMA(N) = (C[t] + C[t-1] + ... + C[t-N+1]) / N   for N ∈ {20, 50, 200}

market_healthy = (Nifty_Close > Nifty_SMA50)`}</Formula>
          </Card>

          <Card title="2. Relative Strength vs NIFTY 50" badge="RS_Value / Rating">
            <p>
              Weighted multi-horizon performance ratio against <code>^NSEI</code> across ~3M (50D),
              ~6M (120D), and ~12M (200D) lookbacks, then percentile-ranked across all scanned stocks.
            </p>
            <Formula>{`r3  = Price / Close[-50],   nr3  = Nifty / Nifty[-50]
r6  = Price / Close[-120],  nr6  = Nifty / Nifty[-120]
r12 = Price / Close[-200],  nr12 = Nifty / Nifty[-200]

RS_Value  = 0.4*(r3/nr3) + 0.3*(r6/nr6) + 0.3*(r12/nr12)
RS_Rating = round(((rank_index + 1) / total_stocks) * 99 + 1)   // 1..99`}</Formula>
            <p className="text-slate-400">
              <code>LEADER</code> &ge; 1.30 · <code>STRONG</code> &ge; 1.10 ·{" "}
              <code>NEUTRAL</code> &ge; 1.00 · <code>WEAK</code> &lt; 1.00
            </p>
          </Card>

          <Card title="3. Relative Volume (RVOL) &amp; Pace Adjustment" badge="Live / EOD">
            <p>
              Compares today&apos;s volume against the <strong>previous 20 sessions</strong>{" "}
              (excluding today). During live NSE hours (09:15–15:35 IST) after 60 minutes elapsed,
              intraday volume is linearly projected to a full 375-minute session.
            </p>
            <Formula>{`Vol20 = mean(volume[-21:-1])
if is_live and not is_stale and elapsed_min >= 60:
    effective_vol = vol_today * (375 / elapsed_min)
RVOL = effective_vol / Vol20`}</Formula>
          </Card>

          <Card title="4. Breakout, Accumulation &amp; Volatility" badge="Price Action">
            <Formula>{`Breakout_50D = "YES" if Price >= max(close[-51:-1]) else ""

Accumulation = "ACCUMULATION" if (RVOL > 1.5 and Price > SMA20 and Price > close[-2])

range20    = (max(close[-20:]) - min(close[-20:])) / Price
Volatility = round(range20 * 100, 1)   // %`}</Formula>
          </Card>

          <Card title="5. Trend Signal &amp; Momentum Score (0–5)" badge="Composite">
            <Formula>{`Trend_Signal:
  if not market_healthy                                  → "MARKET_WEAK"
  elif Price > SMA50 and SMA50 > SMA200 and RS > 1.10    → "GREEN"
  elif Price > SMA200                                    → "YELLOW"
  else                                                   → "RED"
  if range20 > 0.35 (override)                           → "HIGH_VOLATILITY"

Momentum_Score (+1 each, max 5):
  [1] Price > SMA50      [2] SMA50 > SMA200
  [3] RS_Value > 1.10    [4] RVOL > 1.5      [5] Breakout_50D == "YES"`}</Formula>
          </Card>

          <Card title="6. Expiry Rollover &amp; OI / Vega Setup" badge="Option D">
            <p>
              Selects the first expiry where <code>DTE &gt; 4</code> calendar days (auto-rollover
              before expiry week distortions). Extracts highest CE/PE OI &amp; Vega strikes.
            </p>
            <Formula>{`Upside_To_Call_Wall_% = ((CE_OI_Strike - Price) / Price) * 100

if Price < PE_OI_Strike                         → BELOW_PUT_FLOOR_BEARISH
elif Price > CE_OI_Strike:
    if CE_Vega_Strike >= CE_OI_Strike & bullish → GAMMA_SQUEEZE_ABOVE_WALL
    else                                        → ABOVE_CALL_WALL
elif 0 <= Upside_% <= 2.0                       → NEAR_CALL_WALL_WAIT_BREAKOUT
elif Upside_% >= 3.5 & bullish:
    if PE_OI_Val >= CE_OI_Val                   → OPEN_RUNWAY_PUT_DOMINANT
    else                                        → OPEN_RUNWAY_BUY
elif 2.0 < Upside_% < 3.5 & bullish             → MODERATE_RUNWAY_2_TO_3.5%`}</Formula>
          </Card>

          <Card title="7. Signal History Streak &amp; Wall Migration" badge="Option C · 60D SQLite">
            <p>
              One idempotent snapshot per <strong>real NSE trading date</strong> (last{" "}
              <code>^NSEI</code> bar) is saved in <code>signal_history</code> with all 35
              parameters.
            </p>
            <Formula>{`Actionable Bullish Day:
  setup ∈ {OPEN_RUNWAY_PUT_DOMINANT, OPEN_RUNWAY_BUY, GAMMA_SQUEEZE_ABOVE_WALL}
  AND trend ∈ {GREEN, YELLOW} AND Momentum_Score >= 3

Setup_Streak_Days = consecutive NSE trading sessions qualifying (stops on missed day)

Wall_Migration (5-session lookback, SAME Active_Expiry):
  ce_shift = CE_OI_Strike - baseline_CE,  pe_shift = PE_OI_Strike - baseline_PE
  (+ , +) BOTH_STEPPING_UP    |  (- , -) BOTH_STEPPING_DOWN
  (+ , -) RANGE_WIDENING      |  (- , +) RANGE_NARROWING
  (0 , +) PUT_FLOOR_RISING    |  (+ , 0) CALL_WALL_RISING`}</Formula>
          </Card>

          <Card title="8. Sustained Signal &amp; Sort Priority" badge="Ranking">
            <Formula>{`if setup == BELOW_PUT_FLOOR_BEARISH            → AVOID_BEARISH   (rank -1)
if setup == NEAR_CALL_WALL_WAIT_BREAKOUT       → WAIT_NEAR_WALL  (rank  1)
if streak >= 3 and score >= 4 and !walls_weak  → A+_SUSTAINED    (rank  6)
if streak >= 2 and walls_weak                  → SUSTAINED_WALLS_WEAKENING (4)
if streak >= 2                                 → SUSTAINED_2D+   (rank  5)
if streak == 1                                 → DAY_1_NEW       (rank  3)
if trend ∈ {GREEN, YELLOW} and score >= 3      → WATCH           (rank  2)

Sort key (descending):
  (Sustained_Rank, Momentum_Score, Setup_Streak_Days, RS_Value)`}</Formula>
          </Card>
        </div>
      ) : tab === "fno" ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card title="1. Black-Scholes-Merton Pricing Model" badge="r = 6.8% India T-Bill">
            <p>
              Used for T+0 / Target Date simulation curves, longer-dated legs in multi-expiry
              strategies, and fallback Greeks whenever live exchange values are missing.
            </p>
            <Formula>{`d1 = [ln(S / K) + (r + 0.5·σ²)·T] / (σ·√T)
d2 = d1 - σ·√T

Call Price: C = S·N(d1) - K·e^(-rT)·N(d2)
Put  Price: P = K·e^(-rT)·N(-d2) - S·N(-d1)

T = DTE / 365,   σ = IV% / 100`}</Formula>
          </Card>

          <Card title="2. Option Greeks (Single Leg &amp; Portfolio)" badge="Additive">
            <Formula>{`Delta (Δ):   Call = N(d1),           Put = N(d1) - 1
Gamma (Γ):   n(d1) / (S · σ · √T)
Vega  (ν):   S · n(d1) · √T / 100    (per 1% IV change)
Theta (Θ):   Call = [-S·n(d1)·σ/(2√T) - r·K·e^(-rT)·N(d2)] / 365
             Put  = [-S·n(d1)·σ/(2√T) + r·K·e^(-rT)·N(-d2)] / 365

Futures / Equity leg: Δ = +1.0,  Γ = 0,  Θ = 0,  ν = 0
Portfolio Greek = Σ (sign · Greek_leg · lots · lot_size)`}</Formula>
          </Card>

          <Card title="3. Multi-Expiry Payoff &amp; Realized P&amp;L" badge="Opstra Logic">
            <p>
              Each leg tracks its own <code>expiry</code>, <code>lots</code>,{" "}
              <code>lot_size</code>, <code>entry_price</code>, and optional{" "}
              <code>exit_price</code>. Closed legs lock in realized P&amp;L with zero Greeks.
            </p>
            <Formula>{`sign = +1 (BUY),  -1 (SELL)
qty  = lots × lot_size

Closed Leg:
  Realized_PnL += sign × (exit_price - entry_price) × qty
  (shifts BOTH Expiry & T+0 curves vertically; 0 Greeks, 0 margin)

Open Leg (Multi-Expiry):
  nearest_dte     = min(dte_leg for open legs)
  rem_at_nearest  = max(0, dte_leg - nearest_dte)
  rem_at_eval     = max(0, dte_leg - elapsed_days)
  - If rem_at_nearest == 0 → intrinsic value at nearest expiry
  - If rem_at_nearest >  0 → Black-Scholes remaining time value`}</Formula>
          </Card>

          <Card title="4. Analytical Probability of Profit (PoP)" badge="Lognormal CDF">
            <p>
              Partitions <code>(0, ∞)</code> at exact linear-interpolated breakeven points and
              integrates the lognormal terminal price distribution across every profitable interval.
            </p>
            <Formula>{`μ  = ln(S) + (r - 0.5·σ_avg²)·T
sd = σ_avg · √T
F(x) = N((ln(x) - μ) / sd)

For each interval [a, b] between breakevens:
  if Expiry_PnL(midpoint) > 0:
      PoP += F(b) - F(a)

PoP_% = PoP × 100`}</Formula>
          </Card>

          <Card title="5. Tail-Risk, R:R, Margin &amp; ROI%" badge="Risk Engine">
            <Formula>{`upper_slope = net_call_qty + net_fut_qty
lower_slope = net_fut_qty  - net_put_qty

Unlimited Profit if upper_slope > 0
Unlimited Loss   if upper_slope < 0 or lower_slope > 0
Risk / Reward    = |Max_Profit / Max_Loss|   (when both bounded)

Estimated Margin (simplified SPAN-like):
  - Option buying only: sum of long premiums
  - Hedged short:       5.5% of short notional + 20% long premium
  - Naked short:       12.5% of short notional + 20% long premium

ROI_% = (Max_Profit / Estimated_Margin) × 100`}</Formula>
          </Card>

          <Card title="6. Option Chain Metrics &amp; ±σ Bands" badge="Live NSE Chain">
            <Formula>{`PCR            = Total_Put_OI / Total_Call_OI
Max Pain       = argmin_K Σ [max(0, K-S_i)·CE_OI_i + max(0, S_i-K)·PE_OI_i]
ATM Straddle   = ATM_CE_LTP + ATM_PE_LTP
Expected Move  = (ATM_Straddle / Spot) × 100   (%)
Support (S)    = Strike with max Put OI
Resistance (R) = Strike with max Call OI

1σ Move Band (Payoff Chart):
  σ_move = Spot × (ATM_IV / 100) × √(DTE / 365)
  ±1σ = Spot ± σ_move    |    ±2σ = Spot ± 2·σ_move`}</Formula>
          </Card>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card title="1. Raw Relative Strength &amp; Date Alignment" badge="NseKit Live">
            <p>
              Each NSE sectoral index is strictly aligned on <strong>common trading dates</strong>{" "}
              with the benchmark (<code>NIFTY 50</code>), ordered oldest → newest. Minimum bars
              required: <code>m + k + m + tail_len</code> (default <code>14+10+14+8 = 46</code>).
            </p>
            <Formula>{`RS[t] = asset_close[t] / benchmark_close[t]`}</Formula>
          </Card>

          <Card title="2. JdK RS-Ratio (Normalized Around 100)" badge="EMA(m=14)">
            <p>
              Smooths raw RS with an Exponential Moving Average, then normalizes against its own{" "}
              <code>m</code>-period Simple Moving Average centered around <code>100</code>.
            </p>
            <Formula>{`alpha       = 2 / (m + 1)
EMA_RS[t]   = alpha * RS[t] + (1 - alpha) * EMA_RS[t-1]
RS_Ratio[t] = 100 * (EMA_RS[t] / SMA(EMA_RS[t-m+1 .. t], m))

> 100 : Relative uptrend vs NIFTY 50
< 100 : Relative downtrend vs NIFTY 50`}</Formula>
          </Card>

          <Card title="3. JdK RS-Momentum (Acceleration)" badge="ROC(k=10)">
            <p>
              Measures the rate of change of <code>RS_Ratio</code> over lookback <code>k</code>,
              smooths via EMA(<code>m</code>), and scales around <code>100</code>.
            </p>
            <Formula>{`ROC[t]         = (RS_Ratio[t] - RS_Ratio[t-k]) / RS_Ratio[t-k]
EMA_ROC[t]     = EMA(ROC, m)[t]
RS_Momentum[t] = 100 + 100 * EMA_ROC[t]

> 100 : Relative strength accelerating upward
< 100 : Relative strength decelerating / falling`}</Formula>
          </Card>

          <Card title="4. Quadrant Classification &amp; Clockwise Rotation" badge="(100, 100) Origin">
            <Formula>{`LEADING   (Top-Right)    : RS_Ratio >  100  AND  RS_Momentum >  100
WEAKENING (Bottom-Right) : RS_Ratio >  100  AND  RS_Momentum <= 100
LAGGING   (Bottom-Left)  : RS_Ratio <= 100  AND  RS_Momentum <= 100
IMPROVING (Top-Left)     : RS_Ratio <= 100  AND  RS_Momentum >  100

Typical rotation cycle:
  LAGGING → IMPROVING → LEADING → WEAKENING → LAGGING`}</Formula>
          </Card>

          <Card title="5. Heading Direction &amp; Vector Distance" badge="Delta Step">
            <Formula>{`Δ_ratio = RS_Ratio[t]    - RS_Ratio[t-1]
Δ_mom   = RS_Momentum[t] - RS_Momentum[t-1]

(+, +) → ↗ ACCELERATING     (+, -) → → DECELERATING
(-, +) → ↗ RECOVERING       (-, -) → ↘ WEAKENING

Distance = √((RS_Ratio - 100)² + (RS_Momentum - 100)²)`}</Formula>
          </Card>

          <Card title="6. Tail Trajectory &amp; Universe" badge="16 NSE Sectors">
            <p>
              Plots the latest <code>tail_len</code> (default <code>8</code>) chronological points{" "}
              <code>[(RS_Ratio, RS_Momentum, step)]</code> from tail → head across 16 NSE sectoral
              indices: Bank, IT, Auto, Pharma, FMCG, Metal, Realty, Energy, PSU Bank, Infra, Media,
              Fin Service, Healthcare, Oil &amp; Gas, Consumer Durables, and Commodities.
            </p>
            <Formula>{`Sort Order (desc): (RS_Ratio, RS_Momentum)`}</Formula>
          </Card>
        </div>
      )}
    </div>
  );
}

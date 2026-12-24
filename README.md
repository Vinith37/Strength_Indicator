# NSE Pulse — Equity & F&O Analytics Platform

A modular full-stack web application backed by **NseKit-MCP** (`NseKit` Python library) providing:

1. **Equity Data & Custom Indicator Dashboard** (`/equity`) — TradingView `lightweight-charts` candlestick/line/area charts, volume histogram, synchronized oscillator sub-pane, 5-level market depth & delivery %, SQLite watchlist, built-in indicators (`SMA`, `EMA`, `RSI`, `MACD`, `Bollinger Bands`, `Supertrend`, `VWAP`), and a **Monaco Code Editor** for custom JavaScript indicators.
2. **F&O Live Option Chain & Strategy Builder** (`/fno`) — Calls | Strike (ATM highlighted) | Puts table with OI wall bars, Greeks (`Delta`, `Gamma`, `Theta`, `Vega`), PCR, Max Pain, hover **B / S** buttons, one-click Strategy Templates, SQLite strategy persistence, and live **Black-Scholes** T+0 / Expiry payoff curves with what-if sliders (`Target Spot`, `Target DTE`, `IV Shift %`).

---

## Architecture

```text
├── NseKit-MCP/     # Cloned upstream reference repo
├── backend/        # FastAPI bridge over NseKit with 0.35s rate limiter, TTL cache, SQLite, Black-Scholes & mock fallback
└── frontend/       # Next.js (App Router, TypeScript, Tailwind CSS, lightweight-charts, Recharts, Monaco)
```

---

## Quick Start

### 1. Backend (FastAPI + NseKit)

```bash
cd backend
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python fastapi "uvicorn[standard]" pydantic pandas numpy scipy nsekit
.venv/bin/uvicorn app.main:app --reload --port 8000
```

> **Tip:** To force offline fallback data outside NSE market hours (9:15 AM – 3:30 PM IST), prefix with `FORCE_MOCK=true`:
> ```bash
> FORCE_MOCK=true .venv/bin/uvicorn app.main:app --reload --port 8000
> ```

### 2. Frontend (Next.js)

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

---

## Key Backend Endpoints

- `GET /api/health` — Service health & fallback status
- `GET /api/market/status` — Live market status, NIFTY 50, GIFT NIFTY, India VIX (10s TTL cache)
- `GET /api/equity/quote/{symbol}` — Live price, 5-level market depth, VWAP, delivery % (10s TTL)
- `GET /api/equity/history/{symbol}?timeframe=1D` — OHLCV candles + Pandas/NumPy indicators (10m TTL)
- `GET/POST/DELETE /api/equity/watchlist` — Persistent SQLite watchlist
- `GET/POST/PUT/DELETE /api/indicators` — Persistent custom indicator scripts
- `GET /api/fno/option-chain/{symbol}?expiry=...&strike_range=12` — Option chain + Greeks + PCR + Max Pain (12s TTL)
- `POST /api/payoff` — Black-Scholes expiry & T+0 payoff curve, Breakevens, PoP, Net Greeks, Est. Margin
- `GET/POST/DELETE /api/strategies` — Persistent saved option strategies

import type {
  CustomIndicator,
  EquityHistoryResponse,
  EquityQuote,
  MarketStatus,
  OptionChainResponse,
  PayoffAnalysis,
  SavedStrategy,
  StrategyLeg,
  SymbolSearchItem,
  WatchlistEntry,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getMarketStatus: () => request<MarketStatus>("/api/market/status"),

  searchSymbols: (q = "") =>
    request<SymbolSearchItem[]>(`/api/equity/search?q=${encodeURIComponent(q)}`),

  getEquityQuote: (symbol: string) =>
    request<EquityQuote>(`/api/equity/quote/${encodeURIComponent(symbol)}`),

  getEquityHistory: (symbol: string, timeframe = "1D") =>
    request<EquityHistoryResponse>(
      `/api/equity/history/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(timeframe)}`
    ),

  getWatchlist: () => request<WatchlistEntry[]>("/api/equity/watchlist"),

  addWatchlist: (symbol: string) =>
    request<{ symbols: string[] }>("/api/equity/watchlist", {
      method: "POST",
      body: JSON.stringify({ symbol }),
    }),

  removeWatchlist: (symbol: string) =>
    request<{ symbols: string[] }>(`/api/equity/watchlist/${encodeURIComponent(symbol)}`, {
      method: "DELETE",
    }),

  getIndicators: () => request<CustomIndicator[]>("/api/indicators"),

  saveIndicator: (payload: Partial<CustomIndicator> & { name: string; code: string }) =>
    payload.id
      ? request<CustomIndicator>(`/api/indicators/${encodeURIComponent(payload.id)}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        })
      : request<CustomIndicator>("/api/indicators", {
          method: "POST",
          body: JSON.stringify(payload),
        }),

  deleteIndicator: (id: string) =>
    request<{ deleted: boolean }>(`/api/indicators/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  getUnderlyings: () =>
    request<{
      indices: { symbol: string; lot_size: number }[];
      stocks: { symbol: string; lot_size: number }[];
    }>("/api/fno/underlyings"),

  getOptionChain: (symbol: string, expiry?: string, strikeRange = 15) => {
    const params = new URLSearchParams({ strike_range: String(strikeRange) });
    if (expiry) params.set("expiry", expiry);
    return request<OptionChainResponse>(
      `/api/fno/option-chain/${encodeURIComponent(symbol)}?${params.toString()}`
    );
  },

  calculatePayoff: (body: {
    symbol: string;
    spot: number;
    legs: StrategyLeg[];
    days_to_expiry: number;
    target_dte: number;
    iv_shift_pct: number;
    target_spot: number;
    lot_size: number;
  }) =>
    request<PayoffAnalysis>("/api/payoff", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  getStrategies: () => request<SavedStrategy[]>("/api/strategies"),

  saveStrategy: (body: {
    id?: string;
    name: string;
    symbol: string;
    expiry?: string;
    legs: StrategyLeg[];
  }) =>
    request<SavedStrategy>("/api/strategies", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteStrategy: (id: string) =>
    request<{ deleted: boolean }>(`/api/strategies/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  getScreenerLatest: () =>
    request<{
      snapshot_date: string | null;
      snapshot_type: string | null;
      last_updated: string | null;
      row_count: number;
      duration_sec: number;
      market_healthy?: boolean;
      rows: Record<string, string | number>[];
    }>("/api/screener/latest"),

  runScreenerScan: () =>
    request<{
      snapshot_date: string;
      snapshot_type: string;
      last_updated: string;
      row_count: number;
      duration_sec: number;
      market_healthy?: boolean;
      rows: Record<string, string | number>[];
    }>("/api/screener/run", { method: "POST" }),

  getSignalHistory: (ticker?: string) =>
    request<Record<string, string | number | null>[]>(
      `/api/screener/history${ticker ? `?ticker=${encodeURIComponent(ticker)}` : ""}`
    ),

  resetSignalHistory: () =>
    request<{ deleted_rows: number }>("/api/screener/history", { method: "DELETE" }),

  getScreenerExportUrl: () => `${API_BASE}/api/screener/export.xlsx`,

  getTickerHistoryExportUrl: (ticker: string) =>
    `${API_BASE}/api/screener/history/export.xlsx?ticker=${encodeURIComponent(ticker)}`,

  getSectorRRG: (params: {
    benchmark?: string;
    period?: string;
    m?: number;
    k?: number;
    tail_len?: number;
  } = {}) => {
    const qs = new URLSearchParams({
      benchmark: params.benchmark || "NIFTY 50",
      period: params.period || "1Y",
      m: String(params.m ?? 14),
      k: String(params.k ?? 10),
      tail_len: String(params.tail_len ?? 8),
    });
    return request<{
      benchmark: string;
      period: string;
      m: number;
      k: number;
      tail_len: number;
      as_of: string | null;
      bars: number;
      cached?: boolean;
      warning?: string;
      sectors: {
        symbol: string;
        last_close: number;
        ret_1m_pct: number | null;
        bars: number;
        rs_ratio: number;
        rs_momentum: number;
        rs_ratio_delta: number;
        rs_momentum_delta: number;
        quadrant: "LEADING" | "WEAKENING" | "LAGGING" | "IMPROVING";
        direction: string;
        distance: number;
        tail_points: { rs_ratio: number | null; rs_momentum: number | null; step: number }[];
      }[];
    }>(`/api/rrg/sectors?${qs.toString()}`);
  },
};

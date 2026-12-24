export interface MarketTicker {
  last: number;
  change: number;
  pct_change: number;
}

export interface MarketStatus {
  is_open: boolean;
  status: string;
  timestamp: string;
  nifty50: MarketTicker;
  banknifty: MarketTicker;
  gift_nifty: MarketTicker;
  india_vix: MarketTicker;
  advances: number;
  declines: number;
  source: "live" | "mock";
  cached?: boolean;
  warning?: string;
}

export interface DepthLevel {
  price: number;
  quantity: number;
  orders: number;
}

export interface EquityQuote {
  symbol: string;
  name: string;
  sector: string;
  ltp: number;
  prev_close: number;
  open: number;
  high: number;
  low: number;
  vwap: number;
  change: number;
  pct_change: number;
  volume: number;
  delivery_qty: number;
  delivery_pct: number;
  week_52_high: number;
  week_52_low: number;
  depth: {
    bids: DepthLevel[];
    asks: DepthLevel[];
    total_buy_qty: number;
    total_sell_qty: number;
  };
  source: "live" | "mock";
  cached?: boolean;
  warning?: string;
}

export interface WatchlistEntry {
  symbol: string;
  name: string;
  ltp: number;
  change: number;
  pct_change: number;
  source: "live" | "mock";
}

export interface SymbolSearchItem {
  symbol: string;
  name: string;
  sector: string;
  ltp: number;
  pct_change: number;
  is_fno: boolean;
}

export interface Candle {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface LinePoint {
  time: string;
  value: number;
}

export interface EquityHistoryResponse {
  symbol: string;
  timeframe: string;
  candles: Candle[];
  indicators: {
    sma20: LinePoint[];
    sma50: LinePoint[];
    ema9: LinePoint[];
    ema21: LinePoint[];
    rsi14: LinePoint[];
    macd: {
      line: LinePoint[];
      signal: LinePoint[];
      histogram: LinePoint[];
    };
    bollinger: {
      upper: LinePoint[];
      middle: LinePoint[];
      lower: LinePoint[];
    };
    supertrend: LinePoint[];
    vwap: LinePoint[];
  };
  source: "live" | "mock";
  cached?: boolean;
  warning?: string;
}

export interface CustomIndicator {
  id: string;
  name: string;
  pane_type: "overlay" | "oscillator";
  color: string;
  code: string;
  params: Record<string, number>;
  visible: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface OptionSideData {
  oi: number;
  chg_oi: number;
  volume: number;
  iv: number;
  ltp: number;
  net_chg: number;
  delta: number;
  gamma: number;
  theta: number;
  vega: number;
}

export interface OptionChainRow {
  strike: number;
  is_atm: boolean;
  call: OptionSideData;
  put: OptionSideData;
}

export interface OptionChainResponse {
  symbol: string;
  expiry: string;
  expiries: string[];
  days_to_expiry: number;
  spot: number;
  futures_price: number;
  atm_strike: number;
  atm_straddle?: number;
  expected_move_pct?: number;
  resistance_strike?: number;
  support_strike?: number;
  strike_step: number;
  lot_size: number;
  atm_iv: number;
  pcr: number;
  max_pain: number;
  total_ce_oi: number;
  total_pe_oi: number;
  rows: OptionChainRow[];
  source: "live" | "mock";
  cached?: boolean;
  warning?: string;
}

export interface StrategyLeg {
  id: string;
  action: "BUY" | "SELL";
  option_type: "CE" | "PE" | "FUT";
  strike: number;
  expiry?: string;
  lots: number;
  lot_size: number;
  entry_price: number;
  exit_price?: number;
  iv: number;
  active: boolean;
  closed?: boolean;
}

export interface PayoffPoint {
  spot: number;
  expiry_pnl: number;
  target_pnl: number;
}

export interface PayoffAnalysis {
  spot: number;
  target_spot: number;
  days_to_expiry: number;
  target_dte: number;
  iv_shift_pct: number;
  points: PayoffPoint[];
  max_profit: number | null;
  max_loss: number | null;
  is_unlimited_profit: boolean;
  is_unlimited_loss: boolean;
  risk_reward: number | null;
  breakevens: number[];
  pop_pct: number;
  net_greeks: {
    delta: number;
    gamma: number;
    theta: number;
    vega: number;
  };
  estimated_margin: number;
  roi_pct?: number | null;
  target_pnl: number;
  realized_pnl?: number;
  net_premium: number;
}

export interface SavedStrategy {
  id: string;
  name: string;
  symbol: string;
  expiry?: string;
  legs: StrategyLeg[];
  created_at?: string;
  updated_at?: string;
}

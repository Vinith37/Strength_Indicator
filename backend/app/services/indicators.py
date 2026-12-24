from typing import Any
import numpy as np
import pandas as pd


def compute_indicators(candles: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute built-in technical indicators with Pandas/NumPy."""
    if not candles:
        return {}

    df = pd.DataFrame(candles)
    for col in ("open", "high", "low", "close", "volume"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").ffill().fillna(0.0)

    times = df["time"].tolist()
    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    def pack(series: pd.Series) -> list[dict[str, Any]]:
        out = []
        for t, v in zip(times, series.tolist()):
            if v is not None and not (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
                out.append({"time": t, "value": round(float(v), 2)})
        return out

    # SMA / EMA
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()

    # RSI 14
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi14 = (100 - (100 / (1 + rs))).fillna(50.0)

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_signal

    # Bollinger Bands (20, 2)
    bb_mid = sma20
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + 2 * bb_std
    bb_lower = bb_mid - 2 * bb_std

    # VWAP (cumulative over provided series)
    tp = (high + low + close) / 3.0
    cum_vol = volume.cumsum().replace(0, np.nan)
    vwap = (tp * volume).cumsum() / cum_vol

    # Supertrend (10, 3)
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    atr = tr.rolling(10).mean()
    hl2 = (high + low) / 2.0
    upper_band = hl2 + 3.0 * atr
    lower_band = hl2 - 3.0 * atr
    st = np.full(len(df), np.nan)
    direction = 1
    for i in range(10, len(df)):
        if i == 10:
            st[i] = upper_band.iloc[i]
            continue
        if close.iloc[i] > st[i - 1]:
            direction = 1
            st[i] = max(lower_band.iloc[i], st[i - 1]) if close.iloc[i - 1] > st[i - 1] else lower_band.iloc[i]
        else:
            direction = -1
            st[i] = min(upper_band.iloc[i], st[i - 1]) if close.iloc[i - 1] < st[i - 1] else upper_band.iloc[i]
    supertrend = pd.Series(st, index=df.index)

    return {
        "sma20": pack(sma20),
        "sma50": pack(sma50),
        "ema9": pack(ema9),
        "ema21": pack(ema21),
        "rsi14": pack(rsi14),
        "macd": {
            "line": pack(macd_line),
            "signal": pack(macd_signal),
            "histogram": pack(macd_hist),
        },
        "bollinger": {
            "upper": pack(bb_upper),
            "middle": pack(bb_mid),
            "lower": pack(bb_lower),
        },
        "supertrend": pack(supertrend),
        "vwap": pack(vwap),
    }

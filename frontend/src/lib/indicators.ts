import type { Candle, LinePoint } from "./types";

type NullableSeries = (number | null)[];

export function sma(values: number[], period: number): NullableSeries {
  const n = Math.max(1, Math.floor(period));
  const out: NullableSeries = new Array(values.length).fill(null);
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= n) sum -= values[i - n];
    if (i >= n - 1) out[i] = sum / n;
  }
  return out;
}

export function ema(values: number[], period: number): NullableSeries {
  const n = Math.max(1, Math.floor(period));
  const out: NullableSeries = new Array(values.length).fill(null);
  if (values.length === 0) return out;
  const k = 2 / (n + 1);
  let prev = values[0];
  out[0] = prev;
  for (let i = 1; i < values.length; i++) {
    prev = values[i] * k + prev * (1 - k);
    out[i] = i >= n - 1 ? prev : prev;
  }
  return out;
}

export function stdev(values: number[], period: number): NullableSeries {
  const n = Math.max(2, Math.floor(period));
  const means = sma(values, n);
  const out: NullableSeries = new Array(values.length).fill(null);
  for (let i = n - 1; i < values.length; i++) {
    const m = means[i];
    if (m == null) continue;
    let variance = 0;
    for (let j = i - n + 1; j <= i; j++) {
      variance += (values[j] - m) ** 2;
    }
    out[i] = Math.sqrt(variance / n);
  }
  return out;
}

export function rsi(values: number[], period = 14): NullableSeries {
  const n = Math.max(1, Math.floor(period));
  const out: NullableSeries = new Array(values.length).fill(null);
  if (values.length <= n) return out;
  let gainSum = 0;
  let lossSum = 0;
  for (let i = 1; i <= n; i++) {
    const d = values[i] - values[i - 1];
    if (d >= 0) gainSum += d;
    else lossSum -= d;
  }
  let avgGain = gainSum / n;
  let avgLoss = lossSum / n;
  out[n] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
  for (let i = n + 1; i < values.length; i++) {
    const d = values[i] - values[i - 1];
    avgGain = (avgGain * (n - 1) + (d > 0 ? d : 0)) / n;
    avgLoss = (avgLoss * (n - 1) + (d < 0 ? -d : 0)) / n;
    out[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
  }
  return out;
}

export function crossover(a: NullableSeries, b: NullableSeries): NullableSeries {
  const out: NullableSeries = new Array(a.length).fill(0);
  for (let i = 1; i < a.length; i++) {
    if (a[i] != null && b[i] != null && a[i - 1] != null && b[i - 1] != null) {
      out[i] = a[i]! > b[i]! && a[i - 1]! <= b[i - 1]! ? 1 : 0;
    }
  }
  return out;
}

export function crossunder(a: NullableSeries, b: NullableSeries): NullableSeries {
  const out: NullableSeries = new Array(a.length).fill(0);
  for (let i = 1; i < a.length; i++) {
    if (a[i] != null && b[i] != null && a[i - 1] != null && b[i - 1] != null) {
      out[i] = a[i]! < b[i]! && a[i - 1]! >= b[i - 1]! ? 1 : 0;
    }
  }
  return out;
}

export function runCustomIndicator(
  code: string,
  candles: Candle[],
  params: Record<string, number> = {}
): { points: LinePoint[]; error: string | null } {
  if (!candles.length) return { points: [], error: null };
  try {
    const open = candles.map((c) => c.open);
    const high = candles.map((c) => c.high);
    const low = candles.map((c) => c.low);
    const close = candles.map((c) => c.close);
    const volume = candles.map((c) => c.volume);

    // Strictly scoped execution without window/fetch/document references
    const fn = new Function(
      "open",
      "high",
      "low",
      "close",
      "volume",
      "params",
      "sma",
      "ema",
      "rsi",
      "stdev",
      "crossover",
      "crossunder",
      `"use strict";\n${code}`
    );

    const raw = fn(
      open,
      high,
      low,
      close,
      volume,
      params,
      sma,
      ema,
      rsi,
      stdev,
      crossover,
      crossunder
    );

    if (!Array.isArray(raw)) {
      return {
        points: [],
        error: "Indicator script must return an array of numbers (same length as candles).",
      };
    }

    const points: LinePoint[] = [];
    const len = Math.min(raw.length, candles.length);
    for (let i = 0; i < len; i++) {
      const v = raw[i];
      if (typeof v === "number" && Number.isFinite(v)) {
        points.push({ time: candles[i].time, value: Number(v.toFixed(4)) });
      }
    }
    return { points, error: null };
  } catch (err) {
    return {
      points: [],
      error: err instanceof Error ? err.message : "Indicator execution failed",
    };
  }
}

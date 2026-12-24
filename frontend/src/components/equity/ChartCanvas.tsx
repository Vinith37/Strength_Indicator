"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ColorType,
  CrosshairMode,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";
import type { Candle, CustomIndicator, EquityHistoryResponse, LinePoint } from "@/lib/types";
import { runCustomIndicator } from "@/lib/indicators";
import { computeStageAnalysis, StageZonesPrimitive } from "./stageAnalysis";

export type ChartType = "candles" | "line" | "area";

export interface BuiltInToggles {
  sma20: boolean;
  sma50: boolean;
  ema9: boolean;
  ema21: boolean;
  bollinger: boolean;
  supertrend: boolean;
  vwap: boolean;
  rsi14: boolean;
  macd: boolean;
  stageAnalysis: boolean;
}

export interface StageParams {
  maPeriod: number;
  flatThresholdPct: number;
}

interface Props {
  data: EquityHistoryResponse | null;
  chartType: ChartType;
  toggles: BuiltInToggles;
  stageParams: StageParams;
  customIndicators: CustomIndicator[];
  loading: boolean;
}

function toLineData(points: LinePoint[]) {
  return points.map((p) => ({ time: p.time as Time, value: p.value }));
}

export function ChartCanvas({ data, chartType, toggles, stageParams, customIndicators, loading }: Props) {
  const mainContainerRef = useRef<HTMLDivElement>(null);
  const oscContainerRef = useRef<HTMLDivElement>(null);
  const [legend, setLegend] = useState<{
    time: string;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
  } | null>(null);

  const customComputed = useMemo(() => {
    const candles = data?.candles || [];
    return customIndicators
      .filter((ci) => ci.visible)
      .map((ci) => {
        const res = runCustomIndicator(ci.code, candles, ci.params);
        return { indicator: ci, points: res.points, error: res.error };
      });
  }, [data?.candles, customIndicators]);

  const hasOscillator =
    toggles.rsi14 ||
    toggles.macd ||
    customComputed.some((c) => c.indicator.pane_type === "oscillator" && c.points.length > 0);

  useEffect(() => {
    if (!mainContainerRef.current || !data || data.candles.length === 0) return;

    const mainEl = mainContainerRef.current;
    const oscEl = oscContainerRef.current;
    const candles: Candle[] = data.candles;
    const latest = candles[candles.length - 1];
    setLegend(latest);

    const commonLayout = {
      background: { type: ColorType.Solid, color: "#0b0e14" },
      textColor: "#8b98b2",
      fontSize: 11,
    };

    const mainChart: IChartApi = createChart(mainEl, {
      layout: commonLayout,
      grid: {
        vertLines: { color: "#151b28" },
        horzLines: { color: "#151b28" },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#222b3e" },
      timeScale: { borderColor: "#222b3e", timeVisible: false },
      width: mainEl.clientWidth,
      height: mainEl.clientHeight,
    });

    // Main price series
    let mainSeries: ISeriesApi<"Candlestick"> | ISeriesApi<"Line"> | ISeriesApi<"Area">;
    if (chartType === "candles") {
      mainSeries = mainChart.addCandlestickSeries({
        upColor: "#10b981",
        downColor: "#ef4444",
        borderVisible: false,
        wickUpColor: "#10b981",
        wickDownColor: "#ef4444",
      });
      mainSeries.setData(
        candles.map((c) => ({
          time: c.time as Time,
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        }))
      );
    } else if (chartType === "line") {
      mainSeries = mainChart.addLineSeries({ color: "#3b82f6", lineWidth: 2 });
      mainSeries.setData(candles.map((c) => ({ time: c.time as Time, value: c.close })));
    } else {
      mainSeries = mainChart.addAreaSeries({
        lineColor: "#3b82f6",
        topColor: "rgba(59, 130, 246, 0.28)",
        bottomColor: "rgba(59, 130, 246, 0.0)",
        lineWidth: 2,
      });
      mainSeries.setData(candles.map((c) => ({ time: c.time as Time, value: c.close })));
    }

    // Volume histogram
    const volumeSeries = mainChart.addHistogramSeries({
      priceFormat: { type: "volume" },
      priceScaleId: "",
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
    });
    volumeSeries.setData(
      candles.map((c) => ({
        time: c.time as Time,
        value: c.volume,
        color: c.close >= c.open ? "rgba(16, 185, 129, 0.28)" : "rgba(239, 68, 68, 0.28)",
      }))
    );

    // Built-in overlays
    const ind = data.indicators;
    const addOverlay = (pts: LinePoint[], color: string, title: string, lineWidth: 1 | 2 = 2) => {
      if (!pts?.length) return;
      const s = mainChart.addLineSeries({
        color,
        lineWidth,
        title,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      s.setData(toLineData(pts));
    };

    if (toggles.sma20) addOverlay(ind.sma20, "#f59e0b", "SMA 20");
    if (toggles.sma50) addOverlay(ind.sma50, "#a855f7", "SMA 50");
    if (toggles.ema9) addOverlay(ind.ema9, "#38bdf8", "EMA 9", 1);
    if (toggles.ema21) addOverlay(ind.ema21, "#fb7185", "EMA 21", 1);
    if (toggles.vwap) addOverlay(ind.vwap, "#eab308", "VWAP", 2);
    if (toggles.supertrend) addOverlay(ind.supertrend, "#22d3ee", "Supertrend", 2);
    if (toggles.bollinger) {
      addOverlay(ind.bollinger.upper, "rgba(148, 163, 184, 0.7)", "BB Upper", 1);
      addOverlay(ind.bollinger.middle, "rgba(148, 163, 184, 0.5)", "BB Mid", 1);
      addOverlay(ind.bollinger.lower, "rgba(148, 163, 184, 0.7)", "BB Lower", 1);
    }

    // Weinstein Stage Analysis (baseline MA + background zones + top stage banners)
    let stagePrimitive: StageZonesPrimitive | null = null;
    if (toggles.stageAnalysis) {
      const stageBars = candles.map((c) => ({
        time: c.time as Time,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
        volume: c.volume,
      }));
      const maP = Math.max(10, Math.min(400, stageParams.maPeriod));
      const sa = computeStageAnalysis(stageBars, maP, stageParams.flatThresholdPct);
      if (sa.segments.length > 0) {
        stagePrimitive = new StageZonesPrimitive(sa.segments);
        mainSeries.attachPrimitive(stagePrimitive);
      }
      if (sa.maLine.length > 0) {
        const baseMa = mainChart.addLineSeries({
          color: "#f97316",
          lineWidth: 2,
          title: `Stage MA ${maP}`,
          priceLineVisible: false,
          lastValueVisible: false,
        });
        baseMa.setData(sa.maLine);
      }
      if (sa.fastMaLine.length > 0) {
        const fastMa = mainChart.addLineSeries({
          color: "#38bdf8",
          lineWidth: 1,
          title: `Stage MA ${Math.max(10, Math.round(maP / 3))}`,
          priceLineVisible: false,
          lastValueVisible: false,
        });
        fastMa.setData(sa.fastMaLine);
      }
    }

    // Custom overlays
    for (const item of customComputed) {
      if (item.indicator.pane_type === "overlay" && item.points.length > 0) {
        addOverlay(item.points, item.indicator.color, item.indicator.name, 2);
      }
    }

    mainChart.timeScale().fitContent();
    if (stagePrimitive) {
      requestAnimationFrame(() => {
        stagePrimitive?.updateAllViews();
      });
    }

    // Crosshair OHLCV legend
    const byTime = new Map(candles.map((c) => [c.time, c]));
    mainChart.subscribeCrosshairMove((param) => {
      if (!param.time) {
        setLegend(latest);
        return;
      }
      const bar = byTime.get(String(param.time));
      if (bar) setLegend(bar);
    });

    // Optional synchronized oscillator sub-pane
    let oscChart: IChartApi | null = null;
    if (hasOscillator && oscEl) {
      oscChart = createChart(oscEl, {
        layout: commonLayout,
        grid: {
          vertLines: { color: "#151b28" },
          horzLines: { color: "#151b28" },
        },
        crosshair: { mode: CrosshairMode.Normal },
        rightPriceScale: { borderColor: "#222b3e" },
        timeScale: { borderColor: "#222b3e", timeVisible: false },
        width: oscEl.clientWidth,
        height: oscEl.clientHeight,
      });

      if (toggles.rsi14 && ind.rsi14?.length) {
        const rsiSeries = oscChart.addLineSeries({
          color: "#a855f7",
          lineWidth: 2,
          title: "RSI 14",
        });
        rsiSeries.setData(toLineData(ind.rsi14));
      }

      if (toggles.macd && ind.macd?.line?.length) {
        const hist = oscChart.addHistogramSeries({ title: "MACD Hist" });
        hist.setData(
          ind.macd.histogram.map((p) => ({
            time: p.time as Time,
            value: p.value,
            color: p.value >= 0 ? "rgba(16, 185, 129, 0.5)" : "rgba(239, 68, 68, 0.5)",
          }))
        );
        const macdLine = oscChart.addLineSeries({ color: "#3b82f6", lineWidth: 2, title: "MACD" });
        macdLine.setData(toLineData(ind.macd.line));
        const sigLine = oscChart.addLineSeries({ color: "#f97316", lineWidth: 1, title: "Signal" });
        sigLine.setData(toLineData(ind.macd.signal));
      }

      for (const item of customComputed) {
        if (item.indicator.pane_type === "oscillator" && item.points.length > 0) {
          const cs = oscChart.addLineSeries({
            color: item.indicator.color,
            lineWidth: 2,
            title: item.indicator.name,
          });
          cs.setData(toLineData(item.points));
        }
      }

      oscChart.timeScale().fitContent();

      // Synchronize visible range between main and oscillator charts
      let syncing = false;
      mainChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncing || !range || !oscChart) return;
        syncing = true;
        oscChart.timeScale().setVisibleLogicalRange(range);
        syncing = false;
      });
      oscChart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
        if (syncing || !range) return;
        syncing = true;
        mainChart.timeScale().setVisibleLogicalRange(range);
        syncing = false;
      });
    }

    const handleResize = () => {
      if (mainContainerRef.current) {
        mainChart.applyOptions({
          width: mainContainerRef.current.clientWidth,
          height: mainContainerRef.current.clientHeight,
        });
      }
      if (oscChart && oscContainerRef.current) {
        oscChart.applyOptions({
          width: oscContainerRef.current.clientWidth,
          height: oscContainerRef.current.clientHeight,
        });
      }
    };
    const ro = new ResizeObserver(handleResize);
    ro.observe(mainEl);
    if (oscEl) ro.observe(oscEl);

    return () => {
      ro.disconnect();
      mainChart.remove();
      oscChart?.remove();
    };
  }, [data, chartType, toggles, stageParams, customComputed, hasOscillator]);

  const errors = customComputed.filter((c) => c.error);

  return (
    <div className="relative flex flex-1 flex-col bg-[#0b0e14] min-h-0">
      {/* OHLCV Legend Overlay */}
      {legend && data && (
        <div className="pointer-events-none absolute left-3 top-2 z-10 flex flex-wrap items-center gap-3 rounded-md bg-[#0b0e14]/80 px-2 py-1 text-[11px] tabular-nums backdrop-blur">
          <span className="font-semibold text-slate-200">{data.symbol}</span>
          <span className="text-slate-500">{legend.time}</span>
          <span>
            <span className="text-slate-500">O </span>
            <span className="text-slate-200">{legend.open.toFixed(2)}</span>
          </span>
          <span>
            <span className="text-slate-500">H </span>
            <span className="text-emerald-400">{legend.high.toFixed(2)}</span>
          </span>
          <span>
            <span className="text-slate-500">L </span>
            <span className="text-red-400">{legend.low.toFixed(2)}</span>
          </span>
          <span>
            <span className="text-slate-500">C </span>
            <span className={legend.close >= legend.open ? "text-emerald-400" : "text-red-400"}>
              {legend.close.toFixed(2)}
            </span>
          </span>
          <span>
            <span className="text-slate-500">Vol </span>
            <span className="text-slate-300">{(legend.volume / 1_000_000).toFixed(2)}M</span>
          </span>
          {data.source === "mock" && (
            <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300 border border-amber-500/25">
              Fallback
            </span>
          )}
        </div>
      )}

      {errors.length > 0 && (
        <div className="absolute right-3 top-2 z-10 rounded border border-red-500/30 bg-red-950/90 px-2.5 py-1 text-[11px] text-red-200">
          Indicator error: {errors[0].indicator.name} — {errors[0].error}
        </div>
      )}

      {loading && (
        <div className="absolute inset-0 z-20 flex items-center justify-center bg-[#0b0e14]/70 backdrop-blur-xs">
          <div className="flex items-center gap-2 rounded-lg border border-[#222b3e] bg-[#111622] px-4 py-2 text-xs text-slate-300">
            <span className="h-2 w-2 rounded-full bg-blue-400 animate-ping" />
            Loading market data...
          </div>
        </div>
      )}

      <div ref={mainContainerRef} className={hasOscillator ? "flex-[7] min-h-[280px] w-full" : "flex-1 min-h-[420px] w-full"} />

      {hasOscillator && (
        <div className="flex-[3] min-h-[140px] border-t border-[#222b3e] relative">
          <div className="pointer-events-none absolute left-3 top-1.5 z-10 text-[10px] uppercase tracking-wider text-slate-500">
            Oscillator Pane
          </div>
          <div ref={oscContainerRef} className="h-full w-full" />
        </div>
      )}
    </div>
  );
}

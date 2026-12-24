import type {
  IChartApi,
  ISeriesPrimitive,
  ISeriesPrimitivePaneView,
  ISeriesPrimitivePaneRenderer,
  Logical,
  SeriesAttachedParameter,
  Time,
} from "lightweight-charts";

export type StageNumber = 1 | 2 | 3 | 4;

export interface CandleBar {
  time: Time;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface StageSegment {
  stage: StageNumber;
  startIndex: number;
  endIndex: number;
}

const STAGE_STYLES: Record<
  StageNumber,
  { bg: string; banner: string; text: string; label: string }
> = {
  1: { bg: "rgba(56, 189, 248, 0.14)", banner: "#29b6f6", text: "#0f172a", label: "STAGE 1" },
  2: { bg: "rgba(74, 222, 128, 0.14)", banner: "#43e025", text: "#0f172a", label: "STAGE 2" },
  3: { bg: "rgba(250, 204, 21, 0.16)", banner: "#f5b301", text: "#0f172a", label: "STAGE 3" },
  4: { bg: "rgba(248, 113, 113, 0.15)", banner: "#d31414", text: "#ffffff", label: "STAGE 4" },
};

/**
 * Computes Stan Weinstein Stages (1-4) and the baseline SMA (150D or 30W).
 */
export function computeStageAnalysis(
  bars: CandleBar[],
  maPeriod = 150,
  flatThresholdPct = 0.25
): {
  maLine: { time: Time; value: number }[];
  fastMaLine: { time: Time; value: number }[];
  segments: StageSegment[];
} {
  const closes = bars.map((b) => b.close);
  const calcSma = (arr: number[], period: number): (number | null)[] => {
    const out: (number | null)[] = new Array(arr.length).fill(null);
    let sum = 0;
    for (let i = 0; i < arr.length; i++) {
      sum += arr[i];
      if (i >= period) sum -= arr[i - period];
      if (i >= period - 1) out[i] = sum / period;
    }
    return out;
  };

  const ma = calcSma(closes, maPeriod);
  const fastPeriod = Math.max(10, Math.round(maPeriod / 3));
  const fastMa = calcSma(closes, fastPeriod);
  const lookback = Math.max(3, Math.round(maPeriod / 15));

  const stages: (StageNumber | null)[] = new Array(bars.length).fill(null);
  let prevStage: StageNumber = 1;

  for (let i = lookback; i < bars.length; i++) {
    const curr = ma[i];
    const prev = ma[i - lookback];
    if (curr == null || prev == null || prev === 0) continue;

    const slopePct = ((curr - prev) / prev) * 100;
    const isRising = slopePct > flatThresholdPct;
    const isFalling = slopePct < -flatThresholdPct;
    const isAbove = closes[i] > curr;

    let stage: StageNumber;
    if (isAbove && isRising) stage = 2;
    else if (!isAbove && isFalling) stage = 4;
    else if (prevStage === 2 || prevStage === 3) stage = 3;
    else stage = 1;

    stages[i] = stage;
    prevStage = stage;
  }

  const segments: StageSegment[] = [];
  for (let i = 0; i < stages.length; i++) {
    const s = stages[i];
    if (!s) continue;
    const last = segments[segments.length - 1];
    if (last && last.stage === s && last.endIndex === i - 1) {
      last.endIndex = i;
    } else {
      segments.push({ stage: s, startIndex: i, endIndex: i });
    }
  }

  const maLine = bars
    .map((b, i) => (ma[i] != null ? { time: b.time, value: ma[i]! } : null))
    .filter((p): p is { time: Time; value: number } => p !== null);

  const fastMaLine = bars
    .map((b, i) => (fastMa[i] != null ? { time: b.time, value: fastMa[i]! } : null))
    .filter((p): p is { time: Time; value: number } => p !== null);

  return { maLine, fastMaLine, segments };
}

/**
 * Lightweight Charts Series Primitive for Stage Shading + Top Banner Labels
 */
export class StageZonesPrimitive implements ISeriesPrimitive<Time> {
  private _chart: IChartApi | null = null;
  private _segments: StageSegment[] = [];
  private _requestUpdate?: () => void;

  constructor(segments: StageSegment[]) {
    this._segments = segments;
  }

  setSegments(segments: StageSegment[]) {
    this._segments = segments;
    this._requestUpdate?.();
  }

  attached(param: SeriesAttachedParameter<Time>) {
    this._chart = param.chart;
    this._requestUpdate = param.requestUpdate;
    this._requestUpdate?.();
  }

  updateAllViews() {
    // Coords are computed dynamically from logicalToCoordinate in draw()
  }

  detached() {
    this._chart = null;
    this._requestUpdate = undefined;
  }

  paneViews(): readonly ISeriesPrimitivePaneView[] {
    const getCoords = (seg: StageSegment, width: number) => {
      if (!this._chart) return null;
      const ts = this._chart.timeScale();
      const rawX1 = ts.logicalToCoordinate((seg.startIndex - 0.5) as Logical);
      const rawX2 = ts.logicalToCoordinate((seg.endIndex + 0.5) as Logical);
      if (rawX1 === null && rawX2 === null) return null;

      const x1 = Math.max(0, rawX1 ?? 0);
      const x2 = Math.min(width, rawX2 ?? width);
      if (x2 <= 0 || x1 >= width || x2 <= x1) return null;
      return { x1, x2 };
    };

    const bgView: ISeriesPrimitivePaneView = {
      zOrder: () => "bottom",
      renderer: (): ISeriesPrimitivePaneRenderer => ({
        draw: (target) => {
          target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
            for (const seg of this._segments) {
              const coords = getCoords(seg, mediaSize.width);
              if (!coords) continue;
              ctx.fillStyle = STAGE_STYLES[seg.stage].bg;
              ctx.fillRect(coords.x1, 0, coords.x2 - coords.x1, mediaSize.height);
            }
          });
        },
      }),
    };

    const bannerView: ISeriesPrimitivePaneView = {
      zOrder: () => "top",
      renderer: (): ISeriesPrimitivePaneRenderer => ({
        draw: (target) => {
          target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
            const bannerHeight = 20;
            const bannerTop = 28;
            ctx.font = "700 10px Inter, system-ui, sans-serif";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";

            for (const seg of this._segments) {
              const coords = getCoords(seg, mediaSize.width);
              if (!coords) continue;
              const segWidth = coords.x2 - coords.x1;
              const style = STAGE_STYLES[seg.stage];

              ctx.fillStyle = style.banner;
              ctx.fillRect(coords.x1, bannerTop, segWidth, bannerHeight);

              if (segWidth > 54) {
                ctx.fillStyle = style.text;
                ctx.fillText(style.label, coords.x1 + segWidth / 2, bannerTop + bannerHeight / 2);
              }
            }
          });
        },
      }),
    };

    return [bgView, bannerView];
  }
}

"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Compass, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/common/ToastProvider";

interface SectorRRG {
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
}

const QUAD_COLOR: Record<string, string> = {
  LEADING: "#10b981",
  WEAKENING: "#f59e0b",
  LAGGING: "#ef4444",
  IMPROVING: "#3b82f6",
};

const QUAD_BADGE: Record<string, string> = {
  LEADING: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  WEAKENING: "bg-amber-500/15 text-amber-300 border-amber-500/35",
  LAGGING: "bg-red-500/15 text-red-300 border-red-500/35",
  IMPROVING: "bg-blue-500/15 text-blue-300 border-blue-500/35",
};

function shortName(sym: string) {
  return sym.replace(/^NIFTY\s+/i, "").replace("CONSUMER DURABLES", "CONS DUR").replace("FIN SERVICE", "FINSERV");
}

export default function SectorRotationPage() {
  const { pushToast } = useToast();
  const [period, setPeriod] = useState("1Y");
  const [m, setM] = useState(14);
  const [k, setK] = useState(10);
  const [tailLen, setTailLen] = useState(8);
  const [loading, setLoading] = useState(true);
  const [asOf, setAsOf] = useState<string | null>(null);
  const [sectors, setSectors] = useState<SectorRRG[]>([]);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [hovered, setHovered] = useState<SectorRRG | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getSectorRRG({ benchmark: "NIFTY 50", period, m, k, tail_len: tailLen });
      setSectors(res.sectors || []);
      setAsOf(res.as_of);
      if (res.warning) pushToast(res.warning, "warning");
    } catch {
      pushToast("Failed to load Sector Rotation RRG from NseKit", "error");
    } finally {
      setLoading(false);
    }
  }, [period, m, k, tailLen, pushToast]);

  useEffect(() => {
    load();
  }, [load]);

  const visibleSectors = useMemo(
    () => sectors.filter((s) => !hidden.has(s.symbol)),
    [sectors, hidden]
  );

  // Symmetric SVG coordinate bounds centered around (100, 100)
  const chartBounds = useMemo(() => {
    let maxDevX = 3.0;
    let maxDevY = 2.5;
    for (const s of visibleSectors) {
      for (const pt of s.tail_points) {
        if (pt.rs_ratio != null) maxDevX = Math.max(maxDevX, Math.abs(pt.rs_ratio - 100));
        if (pt.rs_momentum != null) maxDevY = Math.max(maxDevY, Math.abs(pt.rs_momentum - 100));
      }
    }
    const padX = Math.ceil((maxDevX * 1.18) * 10) / 10;
    const padY = Math.ceil((maxDevY * 1.18) * 10) / 10;
    return {
      minX: 100 - padX,
      maxX: 100 + padX,
      minY: 100 - padY,
      maxY: 100 + padY,
    };
  }, [visibleSectors]);

  const W = 820;
  const H = 500;
  const PAD = 48;
  const mapX = (x: number) =>
    PAD + ((x - chartBounds.minX) / (chartBounds.maxX - chartBounds.minX)) * (W - PAD * 2);
  const mapY = (y: number) =>
    H - PAD - ((y - chartBounds.minY) / (chartBounds.maxY - chartBounds.minY)) * (H - PAD * 2);
  const cx = mapX(100);
  const cy = mapY(100);

  const toggleSector = (sym: string) => {
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(sym)) next.delete(sym);
      else next.add(sym);
      return next;
    });
  };

  const counts = useMemo(() => {
    const c = { LEADING: 0, WEAKENING: 0, LAGGING: 0, IMPROVING: 0 };
    for (const s of sectors) c[s.quadrant] += 1;
    return c;
  }, [sectors]);

  return (
    <div className="mx-auto flex max-w-[1680px] flex-col gap-3 p-3 lg:p-4">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#222b3e] bg-[#111622] px-4 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-600/15 text-blue-400">
            <Compass className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold text-slate-100">
              Sector Rotation — Relative Rotation Graph (RRG)
            </h1>
            <p className="text-[11px] text-slate-400">
              JdK Enhanced EMA vs <strong>NIFTY 50</strong> · Powered by NseKit live index history
              {asOf ? ` · As of ${asOf}` : ""}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className="rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-slate-200 outline-none focus:border-blue-500"
          >
            <option value="6M">6M</option>
            <option value="1Y">1Y</option>
            <option value="2Y">2Y</option>
          </select>

          <label className="flex items-center gap-1.5 rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1 text-slate-400 tabular-nums">
            EMA(m)
            <input
              type="number"
              min={5}
              max={40}
              value={m}
              onChange={(e) => setM(Math.max(5, Math.min(40, Number(e.target.value) || 14)))}
              className="w-10 bg-transparent text-center font-semibold text-slate-100 outline-none"
            />
          </label>

          <label className="flex items-center gap-1.5 rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1 text-slate-400 tabular-nums">
            ROC(k)
            <input
              type="number"
              min={3}
              max={30}
              value={k}
              onChange={(e) => setK(Math.max(3, Math.min(30, Number(e.target.value) || 10)))}
              className="w-10 bg-transparent text-center font-semibold text-slate-100 outline-none"
            />
          </label>

          <label className="flex items-center gap-1.5 rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1 text-slate-400 tabular-nums">
            Tail
            <input
              type="number"
              min={2}
              max={20}
              value={tailLen}
              onChange={(e) => setTailLen(Math.max(2, Math.min(20, Number(e.target.value) || 8)))}
              className="w-10 bg-transparent text-center font-semibold text-slate-100 outline-none"
            />
          </label>

          <button
            onClick={load}
            disabled={loading}
            className="flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-500 disabled:opacity-60 transition"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Quadrant Summary KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs tabular-nums">
        <div className="rounded-lg border border-emerald-500/25 bg-[#111622] px-3.5 py-2">
          <div className="text-[10px] uppercase tracking-wider text-emerald-400">Leading (Top-Right)</div>
          <div className="text-lg font-bold text-emerald-300">{counts.LEADING}</div>
        </div>
        <div className="rounded-lg border border-amber-500/25 bg-[#111622] px-3.5 py-2">
          <div className="text-[10px] uppercase tracking-wider text-amber-400">Weakening (Bottom-Right)</div>
          <div className="text-lg font-bold text-amber-300">{counts.WEAKENING}</div>
        </div>
        <div className="rounded-lg border border-red-500/25 bg-[#111622] px-3.5 py-2">
          <div className="text-[10px] uppercase tracking-wider text-red-400">Lagging (Bottom-Left)</div>
          <div className="text-lg font-bold text-red-300">{counts.LAGGING}</div>
        </div>
        <div className="rounded-lg border border-blue-500/25 bg-[#111622] px-3.5 py-2">
          <div className="text-[10px] uppercase tracking-wider text-blue-400">Improving (Top-Left)</div>
          <div className="text-lg font-bold text-blue-300">{counts.IMPROVING}</div>
        </div>
      </div>

      {/* Chart + Sector Toggle Panel */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-3">
        <div className="xl:col-span-9 relative rounded-xl border border-[#222b3e] bg-[#111622] p-3 overflow-x-auto">
          {loading && sectors.length === 0 ? (
            <div className="flex h-[500px] items-center justify-center text-xs text-slate-400">
              <RefreshCw className="mr-2 h-4 w-4 animate-spin text-blue-400" />
              Fetching live NSE sectoral indices via NseKit (~10s first load)...
            </div>
          ) : (
            <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[680px] h-auto select-none">
              {/* Quadrant Shading */}
              <rect x={cx} y={PAD} width={W - PAD - cx} height={cy - PAD} fill="#10b981" fillOpacity={0.07} />
              <rect x={cx} y={cy} width={W - PAD - cx} height={H - PAD - cy} fill="#f59e0b" fillOpacity={0.07} />
              <rect x={PAD} y={cy} width={cx - PAD} height={H - PAD - cy} fill="#ef4444" fillOpacity={0.07} />
              <rect x={PAD} y={PAD} width={cx - PAD} height={cy - PAD} fill="#3b82f6" fillOpacity={0.07} />

              {/* Outer border */}
              <rect x={PAD} y={PAD} width={W - PAD * 2} height={H - PAD * 2} fill="none" stroke="#222b3e" strokeWidth={1} />

              {/* Center crosshairs at (100, 100) */}
              <line x1={cx} y1={PAD} x2={cx} y2={H - PAD} stroke="#475569" strokeDasharray="4 4" strokeWidth={1.2} />
              <line x1={PAD} y1={cy} x2={W - PAD} y2={cy} stroke="#475569" strokeDasharray="4 4" strokeWidth={1.2} />

              {/* Quadrant labels */}
              <text x={W - PAD - 10} y={PAD + 18} textAnchor="end" fill="#34d399" fontSize="11" fontWeight="700" opacity={0.85}>
                LEADING
              </text>
              <text x={W - PAD - 10} y={H - PAD - 10} textAnchor="end" fill="#fbbf24" fontSize="11" fontWeight="700" opacity={0.85}>
                WEAKENING
              </text>
              <text x={PAD + 10} y={H - PAD - 10} textAnchor="start" fill="#f87171" fontSize="11" fontWeight="700" opacity={0.85}>
                LAGGING
              </text>
              <text x={PAD + 10} y={PAD + 18} textAnchor="start" fill="#60a5fa" fontSize="11" fontWeight="700" opacity={0.85}>
                IMPROVING
              </text>

              {/* Axis labels */}
              <text x={W / 2} y={H - 14} textAnchor="middle" fill="#8b98b2" fontSize="11">
                JdK RS-Ratio (Relative Uptrend vs NIFTY 50)
              </text>
              <text
                x={16}
                y={H / 2}
                textAnchor="middle"
                fill="#8b98b2"
                fontSize="11"
                transform={`rotate(-90 16 ${H / 2})`}
              >
                JdK RS-Momentum (Acceleration)
              </text>

              {/* Axis ticks */}
              <text x={cx} y={H - PAD + 14} textAnchor="middle" fill="#64748b" fontSize="10">100.0</text>
              <text x={PAD + 2} y={H - PAD + 14} textAnchor="start" fill="#64748b" fontSize="10">{chartBounds.minX.toFixed(1)}</text>
              <text x={W - PAD - 2} y={H - PAD + 14} textAnchor="end" fill="#64748b" fontSize="10">{chartBounds.maxX.toFixed(1)}</text>
              <text x={PAD - 6} y={cy + 3} textAnchor="end" fill="#64748b" fontSize="10">100.0</text>

              {/* Sector Tails & Heads */}
              {visibleSectors.map((sec) => {
                const col = QUAD_COLOR[sec.quadrant] || "#94a3b8";
                const validPts = sec.tail_points.filter(
                  (pt) => pt.rs_ratio != null && pt.rs_momentum != null
                ) as { rs_ratio: number; rs_momentum: number; step: number }[];
                if (validPts.length === 0) return null;

                const polyPoints = validPts
                  .map((pt) => `${mapX(pt.rs_ratio).toFixed(1)},${mapY(pt.rs_momentum).toFixed(1)}`)
                  .join(" ");
                const head = validPts[validPts.length - 1];
                const hx = mapX(head.rs_ratio);
                const hy = mapY(head.rs_momentum);
                const isActive = hovered?.symbol === sec.symbol;
                const dimmed = hovered !== null && !isActive;

                return (
                  <g
                    key={sec.symbol}
                    opacity={dimmed ? 0.25 : 1}
                    style={{ cursor: "pointer", transition: "opacity 150ms" }}
                    onMouseEnter={() => setHovered(sec)}
                    onMouseLeave={() => setHovered(null)}
                  >
                    <polyline
                      points={polyPoints}
                      fill="none"
                      stroke={col}
                      strokeWidth={isActive ? 2.6 : 1.7}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      opacity={0.85}
                    />
                    {validPts.slice(0, -1).map((pt, idx) => (
                      <circle
                        key={idx}
                        cx={mapX(pt.rs_ratio)}
                        cy={mapY(pt.rs_momentum)}
                        r={2.2 + (idx / validPts.length) * 1.4}
                        fill={col}
                        opacity={0.45 + (idx / validPts.length) * 0.4}
                      />
                    ))}
                    <circle cx={hx} cy={hy} r={isActive ? 7.5 : 5.5} fill={col} stroke="#0b0e14" strokeWidth={1.6} />
                    <text
                      x={hx + 9}
                      y={hy + 3.5}
                      fill="#f1f5f9"
                      fontSize={isActive ? "11" : "9.5"}
                      fontWeight={isActive ? "700" : "600"}
                    >
                      {shortName(sec.symbol)}
                    </text>
                  </g>
                );
              })}
            </svg>
          )}

          {/* Hover Tooltip */}
          {hovered && (
            <div className="pointer-events-none absolute right-5 top-5 rounded-lg border border-[#2a354d] bg-[#0b0e14]/95 px-3 py-2 text-[11px] shadow-xl tabular-nums">
              <div className="font-semibold text-slate-100">{hovered.symbol}</div>
              <div className="mt-1 space-y-0.5 text-slate-300">
                <div>RS-Ratio: <strong>{hovered.rs_ratio}</strong> ({hovered.rs_ratio_delta >= 0 ? "+" : ""}{hovered.rs_ratio_delta})</div>
                <div>RS-Mom: <strong>{hovered.rs_momentum}</strong> ({hovered.rs_momentum_delta >= 0 ? "+" : ""}{hovered.rs_momentum_delta})</div>
                <div>Heading: <strong>{hovered.direction}</strong></div>
                <div>Distance: <strong>{hovered.distance}</strong></div>
              </div>
            </div>
          )}
        </div>

        {/* Toggleable Sector List */}
        <div className="xl:col-span-3 flex flex-col gap-2 rounded-xl border border-[#222b3e] bg-[#111622] p-3 max-h-[540px] overflow-y-auto">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <span>Sectors ({visibleSectors.length}/{sectors.length})</span>
            <button
              onClick={() => setHidden(new Set())}
              className="text-[10px] text-blue-400 hover:underline normal-case"
            >
              Show all
            </button>
          </div>
          {sectors.map((s) => {
            const isHidden = hidden.has(s.symbol);
            return (
              <button
                key={s.symbol}
                onClick={() => toggleSector(s.symbol)}
                onMouseEnter={() => setHovered(s)}
                onMouseLeave={() => setHovered(null)}
                className={`flex items-center justify-between rounded-md border px-2.5 py-1.5 text-left text-[11px] transition ${
                  isHidden
                    ? "border-[#1c2438] bg-[#0b0e14] opacity-40"
                    : "border-[#222b3e] bg-[#161c2c] hover:border-blue-500/40"
                }`}
              >
                <div className="flex items-center gap-2 truncate">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: QUAD_COLOR[s.quadrant] }}
                  />
                  <span className="font-medium text-slate-200 truncate">{shortName(s.symbol)}</span>
                </div>
                <span className={`rounded border px-1.5 py-0.5 text-[9px] font-semibold ${QUAD_BADGE[s.quadrant]}`}>
                  {s.quadrant}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Data Table */}
      <div className="overflow-x-auto rounded-xl border border-[#222b3e] bg-[#111622]">
        <table className="w-full text-[11px] tabular-nums whitespace-nowrap">
          <thead className="bg-[#0f1420] border-b border-[#222b3e] text-[10px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-3 py-2 text-left">Sector Index</th>
              <th className="px-3 py-2 text-center">Quadrant</th>
              <th className="px-3 py-2 text-center">Heading</th>
              <th className="px-3 py-2 text-right">Last Close</th>
              <th className="px-3 py-2 text-right">1M %</th>
              <th className="px-3 py-2 text-right">RS-Ratio</th>
              <th className="px-3 py-2 text-right">Δ Ratio</th>
              <th className="px-3 py-2 text-right">RS-Mom</th>
              <th className="px-3 py-2 text-right">Δ Mom</th>
              <th className="px-3 py-2 text-right">Distance</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1a2234]">
            {sectors.map((s) => (
              <tr
                key={s.symbol}
                className="hover:bg-[#172034] transition"
                onMouseEnter={() => setHovered(s)}
                onMouseLeave={() => setHovered(null)}
              >
                <td className="px-3 py-2 font-semibold text-slate-100">{s.symbol}</td>
                <td className="px-3 py-2 text-center">
                  <span className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${QUAD_BADGE[s.quadrant]}`}>
                    {s.quadrant}
                  </span>
                </td>
                <td className="px-3 py-2 text-center text-slate-300">{s.direction}</td>
                <td className="px-3 py-2 text-right text-slate-200">{s.last_close.toLocaleString("en-IN")}</td>
                <td className={`px-3 py-2 text-right font-medium ${(s.ret_1m_pct ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {s.ret_1m_pct != null ? `${s.ret_1m_pct >= 0 ? "+" : ""}${s.ret_1m_pct.toFixed(2)}%` : "—"}
                </td>
                <td className="px-3 py-2 text-right font-semibold text-slate-100">{s.rs_ratio.toFixed(2)}</td>
                <td className={`px-3 py-2 text-right ${s.rs_ratio_delta >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {s.rs_ratio_delta >= 0 ? "+" : ""}{s.rs_ratio_delta.toFixed(3)}
                </td>
                <td className="px-3 py-2 text-right font-semibold text-slate-100">{s.rs_momentum.toFixed(2)}</td>
                <td className={`px-3 py-2 text-right ${s.rs_momentum_delta >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {s.rs_momentum_delta >= 0 ? "+" : ""}{s.rs_momentum_delta.toFixed(3)}
                </td>
                <td className="px-3 py-2 text-right text-slate-300">{s.distance.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

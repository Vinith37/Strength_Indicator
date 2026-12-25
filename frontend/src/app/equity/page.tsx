"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Play,
  RotateCcw,
  Search,
  ArrowUpDown,
  History,
  X,
  ExternalLink,
  RefreshCw,
  Download,
  Copy,
  Check,
} from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/common/ToastProvider";

type ScreenerRow = Record<string, string | number>;

const FILTERS = [
  { id: "ALL", label: "All" },
  { id: "A+_SUSTAINED", label: "A+ Sustained" },
  { id: "SUSTAINED_2D+", label: "Sustained 2D+" },
  { id: "DAY_1_NEW", label: "Day 1 New" },
  { id: "GREEN", label: "Green Trend" },
  { id: "BREAKOUT", label: "Breakout 50D" },
  { id: "ACCUMULATION", label: "Accumulation" },
  { id: "OPEN_RUNWAY", label: "Open Runway" },
] as const;

const COLUMNS: { key: string; label: string; align?: "left" | "right" | "center" }[] = [
  { key: "Ticker", label: "Ticker", align: "left" },
  { key: "Sustained_Signal", label: "Sustained Signal", align: "center" },
  { key: "OI_Vega_Setup", label: "OI + Vega Setup", align: "center" },
  { key: "Setup_Streak_Days", label: "Streak", align: "right" },
  { key: "Wall_Migration", label: "Wall Migration", align: "center" },
  { key: "Momentum_Score", label: "Score", align: "right" },
  { key: "Trend_Signal", label: "Trend", align: "center" },
  { key: "Price", label: "Price", align: "right" },
  { key: "Lot_Size", label: "Lot", align: "right" },
  { key: "RS_Value", label: "RS Val", align: "right" },
  { key: "RS_Rating", label: "RS Rtg", align: "right" },
  { key: "RS_Signal", label: "RS Sig", align: "center" },
  { key: "RVOL", label: "RVOL", align: "right" },
  { key: "Breakout_50D", label: "50D BO", align: "center" },
  { key: "Accumulation", label: "Accum", align: "center" },
  { key: "Upside_To_Call_Wall_%", label: "Upside %", align: "right" },
  { key: "Active_Expiry", label: "Expiry", align: "center" },
  { key: "Expiry_DTE", label: "DTE", align: "right" },
  { key: "Highest_CE_OI_Strike", label: "CE OI Strk", align: "right" },
  { key: "Highest_CE_OI_Value", label: "CE OI", align: "right" },
  { key: "Highest_PE_OI_Strike", label: "PE OI Strk", align: "right" },
  { key: "Highest_PE_OI_Value", label: "PE OI", align: "right" },
  { key: "Highest_CE_Vega_Strike", label: "CE Vega Strk", align: "right" },
  { key: "Highest_CE_Vega_Value", label: "CE Vega", align: "right" },
  { key: "Highest_PE_Vega_Strike", label: "PE Vega Strk", align: "right" },
  { key: "Highest_PE_Vega_Value", label: "PE Vega", align: "right" },
  { key: "SMA20", label: "SMA20", align: "right" },
  { key: "SMA50", label: "SMA50", align: "right" },
  { key: "SMA200", label: "SMA200", align: "right" },
  { key: "Vol_Today", label: "Vol Today", align: "right" },
  { key: "Vol20", label: "Vol20", align: "right" },
  { key: "Volatility", label: "Vol %", align: "right" },
  { key: "Snapshot_Date", label: "Snap Date", align: "center" },
  { key: "Data_Mode", label: "Mode", align: "center" },
];

function fmtCompact(n: unknown) {
  const v = Number(n);
  if (n === "" || n == null || isNaN(v)) return "—";
  if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (Math.abs(v) >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return String(v);
}

function badgeClass(val: string) {
  if (val === "A+_SUSTAINED" || val === "GREEN" || val === "LEADER" || val === "BOTH_STEPPING_UP" || val === "YES" || val === "ACCUMULATION")
    return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
  if (val === "SUSTAINED_2D+" || val === "STRONG" || val === "OPEN_RUNWAY_PUT_DOMINANT" || val === "OPEN_RUNWAY_BUY" || val === "GAMMA_SQUEEZE_ABOVE_WALL" || val === "PUT_FLOOR_RISING" || val === "CALL_WALL_RISING")
    return "bg-blue-500/15 text-blue-300 border-blue-500/30";
  if (val === "DAY_1_NEW" || val === "YELLOW" || val === "SUSTAINED_WALLS_WEAKENING" || val === "WAIT_NEAR_WALL" || val === "NEAR_CALL_WALL_WAIT_BREAKOUT")
    return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  if (val === "AVOID_BEARISH" || val === "RED" || val === "BELOW_PUT_FLOOR_BEARISH" || val === "BOTH_STEPPING_DOWN" || val === "PUT_FLOOR_FALLING" || val === "MARKET_WEAK" || val === "WEAK")
    return "bg-red-500/15 text-red-300 border-red-500/30";
  return "bg-[#1a2234] text-slate-300 border-[#28334a]";
}

export default function StrengthScreenerPage() {
  const { pushToast } = useToast();
  const [rows, setRows] = useState<ScreenerRow[]>([]);
  const [meta, setMeta] = useState<{
    snapshot_date: string | null;
    snapshot_type: string | null;
    last_updated: string | null;
    duration_sec: number;
  }>({ snapshot_date: null, snapshot_type: null, last_updated: null, duration_sec: 0 });
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);

  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<string>("ALL");
  const [sortKey, setSortKey] = useState<string>("");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  // Slide-over Signal History drawer
  const [histTicker, setHistTicker] = useState<string | null>(null);
  const [histRows, setHistRows] = useState<Record<string, string | number | null>[]>([]);
  const [histLoading, setHistLoading] = useState(false);
  const [copiedTicker, setCopiedTicker] = useState<string | null>(null);
  const [copiedHeader, setCopiedHeader] = useState(false);

  const handleCopyHeader = async () => {
    const tsv = COLUMNS.map((c) => c.label).join("\t");
    try {
      await navigator.clipboard.writeText(tsv);
      setCopiedHeader(true);
      pushToast("Copied header row (TSV for Excel / Sheets)", "success");
      setTimeout(() => setCopiedHeader(false), 1800);
    } catch {
      pushToast("Clipboard copy failed", "error");
    }
  };

  const handleCopyRow = async (row: ScreenerRow) => {
    const values = COLUMNS.map((c) => {
      const v = row[c.key];
      return v === "" || v == null ? "" : String(v);
    });
    const tsv = values.join("\t");
    try {
      await navigator.clipboard.writeText(tsv);
      const t = String(row.Ticker || "");
      setCopiedTicker(t);
      pushToast(`Copied ${t.replace(/\.NS$/i, "")} row values`, "success");
      setTimeout(() => setCopiedTicker((curr) => (curr === t ? null : curr)), 1800);
    } catch {
      pushToast("Clipboard copy failed", "error");
    }
  };

  useEffect(() => {
    api
      .getScreenerLatest()
      .then((res) => {
        setRows(res.rows || []);
        setMeta({
          snapshot_date: res.snapshot_date,
          snapshot_type: res.snapshot_type,
          last_updated: res.last_updated,
          duration_sec: res.duration_sec,
        });
      })
      .catch(() => pushToast("Could not load screener data", "error"))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRunScan = async () => {
    setScanning(true);
    pushToast("Running live Yahoo + Research360 scan (~20–45s)...", "info");
    try {
      const res = await api.runScreenerScan();
      setRows(res.rows || []);
      setMeta({
        snapshot_date: res.snapshot_date,
        snapshot_type: res.snapshot_type,
        last_updated: res.last_updated,
        duration_sec: res.duration_sec,
      });
      pushToast(`Scan complete: ${res.row_count} stocks in ${res.duration_sec}s`, "success");
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Scan failed", "error");
    } finally {
      setScanning(false);
    }
  };

  const handleResetHistory = async () => {
    if (!confirm("Clear all stored snapshots in Signal History?")) return;
    try {
      const res = await api.resetSignalHistory();
      pushToast(`Cleared ${res.deleted_rows} historical rows`, "info");
    } catch {
      pushToast("Failed to reset Signal History", "error");
    }
  };

  const openHistory = async (ticker: string) => {
    setHistTicker(ticker);
    setHistLoading(true);
    try {
      const data = await api.getSignalHistory(ticker);
      setHistRows(data);
    } catch {
      pushToast(`Failed to load history for ${ticker}`, "error");
    } finally {
      setHistLoading(false);
    }
  };

  const toggleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  const filtered = useMemo(() => {
    const q = query.trim().toUpperCase();
    let list = rows.filter((r) => {
      if (q && !String(r.Ticker || "").toUpperCase().includes(q)) return false;
      if (filter === "A+_SUSTAINED") return r.Sustained_Signal === "A+_SUSTAINED";
      if (filter === "SUSTAINED_2D+") return r.Sustained_Signal === "SUSTAINED_2D+" || r.Sustained_Signal === "A+_SUSTAINED";
      if (filter === "DAY_1_NEW") return r.Sustained_Signal === "DAY_1_NEW";
      if (filter === "GREEN") return r.Trend_Signal === "GREEN";
      if (filter === "BREAKOUT") return r.Breakout_50D === "YES";
      if (filter === "ACCUMULATION") return r.Accumulation === "ACCUMULATION";
      if (filter === "OPEN_RUNWAY") return String(r.OI_Vega_Setup || "").startsWith("OPEN_RUNWAY");
      return true;
    });

    if (sortKey) {
      list = [...list].sort((a, b) => {
        const av = a[sortKey];
        const bv = b[sortKey];
        const an = Number(av);
        const bn = Number(bv);
        let cmp = 0;
        if (av !== "" && bv !== "" && !isNaN(an) && !isNaN(bn)) {
          cmp = an - bn;
        } else {
          cmp = String(av ?? "").localeCompare(String(bv ?? ""));
        }
        return sortDir === "desc" ? -cmp : cmp;
      });
    }
    return list;
  }, [rows, query, filter, sortKey, sortDir]);

  const stats = useMemo(() => {
    let aPlus = 0, sustained = 0, green = 0, breakout = 0;
    for (const r of rows) {
      if (r.Sustained_Signal === "A+_SUSTAINED") aPlus++;
      if (Number(r.Setup_Streak_Days || 0) >= 2) sustained++;
      if (r.Trend_Signal === "GREEN") green++;
      if (r.Breakout_50D === "YES") breakout++;
    }
    return { aPlus, sustained, green, breakout };
  }, [rows]);

  return (
    <div className="flex flex-col gap-3 p-3 lg:p-4 max-w-[1800px] mx-auto">
      {/* Header / Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#222b3e] bg-[#111622] px-4 py-3">
        <div>
          <h1 className="text-sm font-semibold text-slate-100">
            Strength Indicators + OI / Vega Screener
          </h1>
          <p className="text-[11px] text-slate-400">
            Yahoo Finance 18mo daily bars · Research360 Option Chain (DTE rollover &le; 4d) · Signal History streaks
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {meta.snapshot_date && (
            <div className="flex items-center gap-2 rounded-lg border border-[#222b3e] bg-[#0b0e14] px-3 py-1.5 text-[11px] tabular-nums">
              <span className="text-slate-500">Snapshot</span>
              <span className="font-semibold text-slate-200">{meta.snapshot_date}</span>
              <span className="rounded bg-blue-500/15 px-1.5 py-0.5 text-[10px] text-blue-300 border border-blue-500/25">
                {meta.snapshot_type}
              </span>
              <span className="text-slate-500">({rows.length} stocks · {meta.duration_sec}s)</span>
            </div>
          )}

          <a
            href={api.getScreenerExportUrl()}
            download
            className="flex items-center gap-1.5 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-1.5 font-medium text-emerald-300 hover:bg-emerald-500/20 transition"
            title="Download Strength_Indicators + Signal_History as Excel (.xlsx)"
          >
            <Download className="h-3.5 w-3.5" />
            Export .xlsx
          </a>

          <button
            onClick={handleResetHistory}
            className="flex items-center gap-1.5 rounded-lg border border-[#222b3e] bg-[#161c2c] px-3 py-1.5 text-slate-300 hover:border-red-500/40 hover:text-red-300 transition"
            title="Clear Signal_History table"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset History
          </button>

          <button
            onClick={handleRunScan}
            disabled={scanning}
            className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 font-semibold text-white hover:bg-blue-500 disabled:opacity-60 transition"
          >
            {scanning ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {scanning ? "Scanning..." : "Run Live Scan"}
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs tabular-nums">
        <div className="rounded-lg border border-[#222b3e] bg-[#111622] px-3.5 py-2.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-500">A+ Sustained</div>
          <div className="mt-0.5 text-lg font-bold text-emerald-400">{stats.aPlus}</div>
        </div>
        <div className="rounded-lg border border-[#222b3e] bg-[#111622] px-3.5 py-2.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-500">Sustained 2D+</div>
          <div className="mt-0.5 text-lg font-bold text-blue-400">{stats.sustained}</div>
        </div>
        <div className="rounded-lg border border-[#222b3e] bg-[#111622] px-3.5 py-2.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-500">Green Trend</div>
          <div className="mt-0.5 text-lg font-bold text-slate-100">{stats.green}</div>
        </div>
        <div className="rounded-lg border border-[#222b3e] bg-[#111622] px-3.5 py-2.5">
          <div className="text-[10px] uppercase tracking-wider text-slate-500">50D Breakouts</div>
          <div className="mt-0.5 text-lg font-bold text-amber-400">{stats.breakout}</div>
        </div>
      </div>

      {/* Search & Filter Pills */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              onClick={() => setFilter(f.id)}
              className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                filter === f.id
                  ? "border-blue-500/50 bg-blue-600/20 text-blue-200"
                  : "border-[#222b3e] bg-[#111622] text-slate-400 hover:text-slate-100"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="relative w-64">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter ticker..."
            className="w-full rounded-md border border-[#222b3e] bg-[#111622] pl-8 pr-3 py-1.5 text-xs text-slate-100 outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Data Table */}
      <div className="overflow-auto max-h-[calc(100vh-19rem)] rounded-xl border border-[#222b3e] bg-[#111622]">
        {loading ? (
          <div className="flex h-64 items-center justify-center text-xs text-slate-400">
            Loading screener snapshot...
          </div>
        ) : rows.length === 0 ? (
          <div className="flex h-64 flex-col items-center justify-center gap-3 text-center px-4">
            <p className="text-sm font-medium text-slate-200">No screener snapshot yet</p>
            <p className="text-xs text-slate-400 max-w-md">
              Click <strong>Run Live Scan</strong> to fetch 18-month Yahoo Finance history and Research360 Option Chains for all 225+ F&amp;O stocks and persist today&apos;s snapshot in Signal History.
            </p>
            <button
              onClick={handleRunScan}
              disabled={scanning}
              className="flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" /> Run First Scan
            </button>
          </div>
        ) : (
          <table className="w-full border-collapse text-[11px] tabular-nums whitespace-nowrap">
            <thead className="sticky top-0 z-10 bg-[#0f1420] text-[10px] uppercase tracking-wider text-slate-400">
              <tr className="border-b border-[#222b3e]">
                {COLUMNS.map((col, idx) => (
                  <th
                    key={col.key}
                    onClick={() => toggleSort(col.key)}
                    className={`cursor-pointer select-none px-2.5 py-2 hover:text-slate-100 transition ${
                      col.align === "right" ? "text-right" : col.align === "center" ? "text-center" : "text-left"
                    } ${idx === 0 ? "sticky left-0 z-20 bg-[#0f1420] border-r border-[#222b3e]" : ""}`}
                  >
                    <span className="inline-flex items-center gap-1">
                      {col.label}
                      {sortKey === col.key && <ArrowUpDown className="h-2.5 w-2.5 text-blue-400" />}
                    </span>
                  </th>
                ))}
                <th className="sticky right-0 z-20 bg-[#0f1420] border-l border-[#222b3e] px-2.5 py-2 text-center">
                  <button
                    onClick={handleCopyHeader}
                    className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-medium normal-case transition ${
                      copiedHeader
                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                        : "border-[#2a354d] bg-[#161c2c] text-slate-300 hover:border-blue-500/40 hover:text-blue-200"
                    }`}
                    title="Copy header row only (TSV)"
                  >
                    {copiedHeader ? (
                      <>
                        <Check className="h-3 w-3" /> Header
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" /> Header
                      </>
                    )}
                  </button>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1a2234]">
              {filtered.map((row) => {
                const symClean = String(row.Ticker || "").replace(/\.NS$/i, "");
                return (
                  <tr key={String(row.Ticker)} className="hover:bg-[#172034] transition">
                    {COLUMNS.map((col, idx) => {
                      const val = row[col.key];
                      const strVal = String(val ?? "");

                      if (idx === 0) {
                        return (
                          <td
                            key={col.key}
                            className="sticky left-0 z-10 border-r border-[#222b3e] bg-[#111622] px-2.5 py-1.5 font-semibold"
                          >
                            <div className="flex items-center gap-1.5">
                              <Link
                                href={`/fno?symbol=${encodeURIComponent(symClean)}`}
                                className="rounded p-0.5 text-blue-400/80 hover:bg-blue-500/15 hover:text-blue-300 transition"
                                title={`Open ${symClean} in F&O Option Chain & Strategy Builder`}
                              >
                                <ExternalLink className="h-3 w-3" />
                              </Link>
                              <button
                                onClick={() => openHistory(String(row.Ticker))}
                                className="text-slate-100 hover:text-blue-400 transition"
                                title="View Signal History"
                              >
                                {symClean}
                              </button>
                            </div>
                          </td>
                        );
                      }

                      if (
                        col.key === "Sustained_Signal" ||
                        col.key === "OI_Vega_Setup" ||
                        col.key === "Trend_Signal" ||
                        col.key === "RS_Signal" ||
                        col.key === "Wall_Migration" ||
                        col.key === "Breakout_50D" ||
                        col.key === "Accumulation"
                      ) {
                        return (
                          <td key={col.key} className="px-2 py-1.5 text-center">
                            {strVal ? (
                              <span
                                className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-medium ${badgeClass(strVal)}`}
                              >
                                {strVal}
                              </span>
                            ) : (
                              <span className="text-slate-600">—</span>
                            )}
                          </td>
                        );
                      }

                      let display = strVal === "" ? "—" : strVal;
                      if (col.key === "Vol_Today" || col.key === "Vol20" || col.key === "Highest_CE_OI_Value" || col.key === "Highest_PE_OI_Value") {
                        display = fmtCompact(val);
                      } else if (col.key === "Price" || col.key === "SMA20" || col.key === "SMA50" || col.key === "SMA200") {
                        display = val !== "" && val != null ? Number(val).toFixed(2) : "—";
                      } else if (col.key === "Upside_To_Call_Wall_%") {
                        display = val !== "" && val != null ? `${Number(val).toFixed(2)}%` : "—";
                      }

                      const colorClass =
                        col.key === "Upside_To_Call_Wall_%" && val !== ""
                          ? Number(val) >= 3.5
                            ? "text-emerald-400 font-semibold"
                            : Number(val) < 0
                            ? "text-red-400"
                            : "text-amber-300"
                          : col.key === "Setup_Streak_Days" && Number(val) >= 2
                          ? "text-emerald-400 font-bold"
                          : "text-slate-200";

                      return (
                        <td
                          key={col.key}
                          className={`px-2.5 py-1.5 ${
                            col.align === "right" ? "text-right" : col.align === "center" ? "text-center" : "text-left"
                          } ${colorClass}`}
                        >
                          {display}
                        </td>
                      );
                    })}
                    <td className="sticky right-0 z-10 border-l border-[#222b3e] bg-[#111622] px-2.5 py-1.5 text-center">
                      <button
                        onClick={() => handleCopyRow(row)}
                        className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-medium transition ${
                          copiedTicker === String(row.Ticker)
                            ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                            : "border-[#2a354d] bg-[#161c2c] text-slate-300 hover:border-blue-500/40 hover:text-blue-200"
                        }`}
                        title="Copy entire row (TSV for Excel / Google Sheets)"
                      >
                        {copiedTicker === String(row.Ticker) ? (
                          <>
                            <Check className="h-3 w-3" /> Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" /> Copy
                          </>
                        )}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Signal History Slide-Over */}
      {histTicker && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/55 backdrop-blur-xs" onClick={() => setHistTicker(null)}>
          <div
            className="flex h-full w-full max-w-2xl flex-col border-l border-[#222b3e] bg-[#111622] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[#222b3e] px-4 py-3">
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-blue-400" />
                <h2 className="text-sm font-semibold text-slate-100">
                  Signal History — {histTicker}
                </h2>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={api.getTickerHistoryExportUrl(histTicker)}
                  download
                  className="flex items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20 transition"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download .xlsx
                </a>
                <button onClick={() => setHistTicker(null)} className="rounded p-1 text-slate-400 hover:bg-[#1c2438] hover:text-white">
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 overflow-auto p-4">
              {histLoading ? (
                <div className="py-10 text-center text-xs text-slate-400">Loading history...</div>
              ) : histRows.length === 0 ? (
                <div className="py-10 text-center text-xs text-slate-500">No historical snapshots stored yet.</div>
              ) : (
                <table className="w-full text-[11px] tabular-nums whitespace-nowrap">
                  <thead className="sticky top-0 bg-[#0f1420] border-b border-[#222b3e] text-[10px] uppercase text-slate-400">
                    <tr>
                      <th className="sticky left-0 z-10 bg-[#0f1420] px-2 py-1.5 text-left border-r border-[#222b3e]">Snap Date</th>
                      {COLUMNS.slice(1).map((col) => (
                        <th
                          key={col.key}
                          className={`px-2 py-1.5 ${
                            col.align === "right" ? "text-right" : col.align === "center" ? "text-center" : "text-left"
                          }`}
                        >
                          {col.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1a2234]">
                    {histRows.map((h, i) => (
                      <tr key={i} className="hover:bg-[#172034]">
                        <td className="sticky left-0 z-10 bg-[#111622] border-r border-[#222b3e] px-2 py-1.5 font-medium text-slate-200">
                          {String(h.Snapshot_Date ?? h.date ?? "—")}
                        </td>
                        {COLUMNS.slice(1).map((col) => {
                          const v = h[col.key];
                          const s = v === "" || v == null ? "—" : String(v);
                          let disp = s;
                          if (col.key === "Vol_Today" || col.key === "Vol20" || col.key === "Highest_CE_OI_Value" || col.key === "Highest_PE_OI_Value") {
                            disp = fmtCompact(v);
                          } else if (col.key === "Price" || col.key === "SMA20" || col.key === "SMA50" || col.key === "SMA200") {
                            disp = v !== "" && v != null ? Number(v).toFixed(2) : "—";
                          } else if (col.key === "Upside_To_Call_Wall_%") {
                            disp = v !== "" && v != null ? `${Number(v).toFixed(2)}%` : "—";
                          }
                          return (
                            <td
                              key={col.key}
                              className={`px-2 py-1.5 ${
                                col.align === "right" ? "text-right" : col.align === "center" ? "text-center" : "text-left"
                              } text-slate-300`}
                            >
                              {disp}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

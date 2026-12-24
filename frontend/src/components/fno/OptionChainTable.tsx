"use client";

import React, { useMemo } from "react";
import type { OptionChainRow } from "@/lib/types";

interface Props {
  rows: OptionChainRow[];
  onAddLeg: (action: "BUY" | "SELL", optionType: "CE" | "PE", row: OptionChainRow) => void;
  showGreeks: boolean;
}

function fmtOI(n: number) {
  if (Math.abs(n) >= 100000) return `${(n / 100000).toFixed(1)}L`;
  if (Math.abs(n) >= 1000) return `${(n / 1000).toFixed(1)}K`;
  return String(n);
}

export function OptionChainTable({ rows, onAddLeg, showGreeks }: Props) {
  const maxCallOI = useMemo(() => Math.max(1, ...rows.map((r) => r.call.oi)), [rows]);
  const maxPutOI = useMemo(() => Math.max(1, ...rows.map((r) => r.put.oi)), [rows]);

  return (
    <div className="overflow-x-auto rounded-lg border border-[#222b3e] bg-[#111622]">
      <table className="w-full border-collapse text-[11px] tabular-nums">
        <thead className="sticky top-0 z-10 bg-[#0f1420] text-[10px] uppercase tracking-wider text-slate-400">
          <tr>
            <th colSpan={showGreeks ? 9 : 6} className="border-b border-r border-[#222b3e] py-1.5 text-center text-emerald-400">
              Calls (CE)
            </th>
            <th className="border-b border-r border-[#222b3e] py-1.5 text-center text-slate-200">Strike</th>
            <th colSpan={showGreeks ? 9 : 6} className="border-b border-[#222b3e] py-1.5 text-center text-red-400">
              Puts (PE)
            </th>
          </tr>
          <tr className="border-b border-[#222b3e]">
            <th className="px-2 py-1.5 text-right">OI</th>
            <th className="px-2 py-1.5 text-right">Chg OI</th>
            <th className="px-2 py-1.5 text-right">Vol</th>
            <th className="px-2 py-1.5 text-right">IV</th>
            {showGreeks && (
              <>
                <th className="px-1.5 py-1.5 text-right">Δ</th>
                <th className="px-1.5 py-1.5 text-right">Θ</th>
                <th className="px-1.5 py-1.5 text-right">ν / γ</th>
              </>
            )}
            <th className="px-2 py-1.5 text-right">Chg</th>
            <th className="border-r border-[#222b3e] px-2 py-1.5 text-right">LTP</th>

            <th className="border-r border-[#222b3e] bg-[#161c2c] px-2.5 py-1.5 text-center text-slate-100">
              Strike
            </th>

            <th className="px-2 py-1.5 text-left">LTP</th>
            <th className="px-2 py-1.5 text-left">Chg</th>
            {showGreeks && (
              <>
                <th className="px-1.5 py-1.5 text-left">Δ</th>
                <th className="px-1.5 py-1.5 text-left">Θ</th>
                <th className="px-1.5 py-1.5 text-left">ν / γ</th>
              </>
            )}
            <th className="px-2 py-1.5 text-left">IV</th>
            <th className="px-2 py-1.5 text-left">Vol</th>
            <th className="px-2 py-1.5 text-left">Chg OI</th>
            <th className="px-2 py-1.5 text-left">OI</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const cePct = (row.call.oi / maxCallOI) * 100;
            const pePct = (row.put.oi / maxPutOI) * 100;
            return (
              <tr
                key={row.strike}
                className={`group border-b border-[#1c2438] transition hover:bg-[#1a2236] ${
                  row.is_atm ? "bg-blue-950/35" : ""
                }`}
              >
                {/* CALL SIDE */}
                <td className="relative px-2 py-1.5 text-right overflow-hidden min-w-[64px]">
                  <div
                    className="pointer-events-none absolute inset-y-0.5 right-0 rounded-l bg-emerald-500/18"
                    style={{ width: `${cePct}%` }}
                  />
                  <span className="relative text-slate-200">{fmtOI(row.call.oi)}</span>
                </td>
                <td className={`px-2 py-1.5 text-right ${row.call.chg_oi >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {row.call.chg_oi >= 0 ? "+" : ""}
                  {fmtOI(row.call.chg_oi)}
                </td>
                <td className="px-2 py-1.5 text-right text-slate-400">{fmtOI(row.call.volume)}</td>
                <td className="px-2 py-1.5 text-right text-slate-300">{row.call.iv.toFixed(1)}</td>
                {showGreeks && (
                  <>
                    <td className="px-1.5 py-1.5 text-right text-slate-300">{row.call.delta.toFixed(2)}</td>
                    <td className="px-1.5 py-1.5 text-right text-slate-400">{row.call.theta.toFixed(1)}</td>
                    <td className="px-1.5 py-1.5 text-right text-slate-500">
                      {row.call.vega.toFixed(1)}/{row.call.gamma.toFixed(4)}
                    </td>
                  </>
                )}
                <td className={`px-2 py-1.5 text-right ${row.call.net_chg >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {row.call.net_chg >= 0 ? "+" : ""}
                  {row.call.net_chg.toFixed(1)}
                </td>
                <td className="relative border-r border-[#222b3e] px-2 py-1.5 text-right font-semibold text-slate-100 min-w-[92px]">
                  <span className="group-hover:opacity-20 transition">{row.call.ltp.toFixed(2)}</span>
                  <div className="absolute right-1 top-1/2 -translate-y-1/2 hidden items-center gap-1 group-hover:flex">
                    <button
                      onClick={() => onAddLeg("BUY", "CE", row)}
                      className="rounded bg-emerald-600 px-1.5 py-0.5 text-[10px] font-bold text-white hover:bg-emerald-500"
                      title="Buy Call"
                    >
                      B
                    </button>
                    <button
                      onClick={() => onAddLeg("SELL", "CE", row)}
                      className="rounded bg-red-600 px-1.5 py-0.5 text-[10px] font-bold text-white hover:bg-red-500"
                      title="Sell Call"
                    >
                      S
                    </button>
                  </div>
                </td>

                {/* STRIKE */}
                <td
                  className={`border-r border-[#222b3e] px-2.5 py-1.5 text-center font-bold ${
                    row.is_atm ? "bg-blue-600/25 text-blue-200" : "bg-[#161c2c] text-slate-200"
                  }`}
                >
                  {row.strike.toLocaleString("en-IN")}
                  {row.is_atm && (
                    <span className="ml-1 rounded bg-blue-500/30 px-1 text-[9px] font-semibold text-blue-200">
                      ATM
                    </span>
                  )}
                </td>

                {/* PUT SIDE */}
                <td className="relative px-2 py-1.5 text-left font-semibold text-slate-100 min-w-[92px]">
                  <span className="group-hover:opacity-20 transition">{row.put.ltp.toFixed(2)}</span>
                  <div className="absolute left-1 top-1/2 -translate-y-1/2 hidden items-center gap-1 group-hover:flex">
                    <button
                      onClick={() => onAddLeg("BUY", "PE", row)}
                      className="rounded bg-emerald-600 px-1.5 py-0.5 text-[10px] font-bold text-white hover:bg-emerald-500"
                      title="Buy Put"
                    >
                      B
                    </button>
                    <button
                      onClick={() => onAddLeg("SELL", "PE", row)}
                      className="rounded bg-red-600 px-1.5 py-0.5 text-[10px] font-bold text-white hover:bg-red-500"
                      title="Sell Put"
                    >
                      S
                    </button>
                  </div>
                </td>
                <td className={`px-2 py-1.5 text-left ${row.put.net_chg >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {row.put.net_chg >= 0 ? "+" : ""}
                  {row.put.net_chg.toFixed(1)}
                </td>
                {showGreeks && (
                  <>
                    <td className="px-1.5 py-1.5 text-left text-slate-300">{row.put.delta.toFixed(2)}</td>
                    <td className="px-1.5 py-1.5 text-left text-slate-400">{row.put.theta.toFixed(1)}</td>
                    <td className="px-1.5 py-1.5 text-left text-slate-500">
                      {row.put.vega.toFixed(1)}/{row.put.gamma.toFixed(4)}
                    </td>
                  </>
                )}
                <td className="px-2 py-1.5 text-left text-slate-300">{row.put.iv.toFixed(1)}</td>
                <td className="px-2 py-1.5 text-left text-slate-400">{fmtOI(row.put.volume)}</td>
                <td className={`px-2 py-1.5 text-left ${row.put.chg_oi >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {row.put.chg_oi >= 0 ? "+" : ""}
                  {fmtOI(row.put.chg_oi)}
                </td>
                <td className="relative px-2 py-1.5 text-left overflow-hidden min-w-[64px]">
                  <div
                    className="pointer-events-none absolute inset-y-0.5 left-0 rounded-r bg-red-500/18"
                    style={{ width: `${pePct}%` }}
                  />
                  <span className="relative text-slate-200">{fmtOI(row.put.oi)}</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

"use client";

import React from "react";
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ReferenceArea,
} from "recharts";
import type { PayoffAnalysis } from "@/lib/types";

interface Props {
  payoff: PayoffAnalysis | null;
  atmIv?: number;
}

function fmtINR(v: number) {
  const abs = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (abs >= 100000) return `${sign}₹${(abs / 100000).toFixed(2)}L`;
  if (abs >= 1000) return `${sign}₹${(abs / 1000).toFixed(1)}K`;
  return `${sign}₹${abs.toFixed(0)}`;
}

export function PayoffChart({ payoff, atmIv = 14 }: Props) {
  if (!payoff || payoff.points.length === 0) {
    return (
      <div className="flex h-[280px] items-center justify-center rounded-lg border border-dashed border-[#2a354d] bg-[#0b0e14] text-xs text-slate-500">
        Add legs from the Option Chain or pick a Strategy Template to view the payoff diagram.
      </div>
    );
  }

  // Split expiry P&L into positive (green) and negative (red) series for shading
  const chartData = payoff.points.map((p) => ({
    spot: p.spot,
    expiry_pos: p.expiry_pnl >= 0 ? p.expiry_pnl : 0,
    expiry_neg: p.expiry_pnl < 0 ? p.expiry_pnl : 0,
    expiry_pnl: p.expiry_pnl,
    target_pnl: p.target_pnl,
  }));

  // 1σ and 2σ expected move bands (from ATM IV and DTE)
  const ivDec = Math.max(0.05, atmIv > 1.5 ? atmIv / 100 : atmIv);
  const sigmaMove =
    payoff.days_to_expiry > 0
      ? payoff.spot * ivDec * Math.sqrt(payoff.days_to_expiry / 365)
      : 0;
  const xMin = chartData[0]?.spot ?? payoff.spot;
  const xMax = chartData[chartData.length - 1]?.spot ?? payoff.spot;
  const sd1Lo = Math.max(xMin, payoff.spot - sigmaMove);
  const sd1Hi = Math.min(xMax, payoff.spot + sigmaMove);
  const sd2Lo = Math.max(xMin, payoff.spot - 2 * sigmaMove);
  const sd2Hi = Math.min(xMax, payoff.spot + 2 * sigmaMove);

  return (
    <div className="h-[290px] w-full rounded-lg border border-[#222b3e] bg-[#0b0e14] p-2">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={chartData} margin={{ top: 14, right: 16, left: 4, bottom: 4 }}>
          {sigmaMove > 0 && (
            <>
              <ReferenceArea x1={sd2Lo} x2={sd2Hi} fill="#64748b" fillOpacity={0.08} />
              <ReferenceArea x1={sd1Lo} x2={sd1Hi} fill="#10b981" fillOpacity={0.07} />
            </>
          )}
          <CartesianGrid stroke="#182032" strokeDasharray="3 3" />
          <XAxis
            dataKey="spot"
            type="number"
            domain={["dataMin", "dataMax"]}
            tick={{ fill: "#8b98b2", fontSize: 10 }}
            tickFormatter={(v) => Math.round(v).toLocaleString("en-IN")}
          />
          <YAxis
            tick={{ fill: "#8b98b2", fontSize: 10 }}
            tickFormatter={(v) => fmtINR(v)}
            width={64}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#111622",
              borderColor: "#2a354d",
              borderRadius: "8px",
              fontSize: "11px",
              color: "#e6edf7",
            }}
            labelFormatter={(v) => `Spot: ${Number(v).toLocaleString("en-IN")}`}
            formatter={(value: number, name: string) => {
              if (name === "expiry_pnl") return [fmtINR(value), "Expiry P&L"];
              if (name === "target_pnl") return [fmtINR(value), "T+0 / Target P&L"];
              return null;
            }}
          />
          <ReferenceLine y={0} stroke="#475569" strokeWidth={1.2} />
          <ReferenceLine
            x={payoff.spot}
            stroke="#f59e0b"
            strokeDasharray="4 4"
            label={{ value: `${payoff.spot}`, fill: "#f59e0b", fontSize: 10, position: "top" }}
          />
          {sigmaMove > 0 && (
            <>
              <ReferenceLine
                x={sd1Lo}
                stroke="#334155"
                strokeDasharray="2 4"
                label={{ value: "-1σ", fill: "#64748b", fontSize: 9, position: "top" }}
              />
              <ReferenceLine
                x={sd1Hi}
                stroke="#334155"
                strokeDasharray="2 4"
                label={{ value: "+1σ", fill: "#64748b", fontSize: 9, position: "top" }}
              />
            </>
          )}
          {payoff.breakevens.map((be, i) => (
            <ReferenceLine
              key={i}
              x={be}
              stroke="#94a3b8"
              strokeDasharray="2 3"
              label={{ value: `BE`, fill: "#cbd5e1", fontSize: 9, position: "insideBottom" }}
            />
          ))}

          <Area
            type="monotone"
            dataKey="expiry_pos"
            stroke="none"
            fill="#10b981"
            fillOpacity={0.22}
            isAnimationActive={false}
          />
          <Area
            type="monotone"
            dataKey="expiry_neg"
            stroke="none"
            fill="#ef4444"
            fillOpacity={0.22}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="expiry_pnl"
            stroke="#10b981"
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="target_pnl"
            stroke="#3b82f6"
            strokeWidth={2}
            strokeDasharray="5 4"
            dot={false}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

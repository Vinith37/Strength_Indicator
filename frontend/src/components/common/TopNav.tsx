"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, BarChart3, Compass, Layers, RefreshCw, Sigma } from "lucide-react";
import { api } from "@/lib/api";
import type { MarketStatus } from "@/lib/types";
import { useToast } from "./ToastProvider";

export function TopNav() {
  const pathname = usePathname();
  const { pushToast } = useToast();
  const [status, setStatus] = useState<MarketStatus | null>(null);
  const [loading, setLoading] = useState(false);

  const loadStatus = async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.getMarketStatus();
      setStatus(data);
      if (data.warning && !silent) {
        pushToast(data.warning, "warning");
      }
    } catch {
      if (!silent) pushToast("Backend API unreachable on port 8001", "error");
    } finally {
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    loadStatus(true);
    const id = setInterval(() => loadStatus(true), 15000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const isEquity = pathname.startsWith("/equity") || pathname === "/";
  const isFno = pathname.startsWith("/fno");
  const isSectors = pathname.startsWith("/sectors");
  const isMath = pathname.startsWith("/math");

  return (
    <header className="sticky top-0 z-40 flex h-12 items-center justify-between border-b border-[#222b3e] bg-[#0f1420]/95 px-4 backdrop-blur">
      <div className="flex items-center gap-6">
        <Link href="/equity" className="flex items-center gap-2 font-semibold tracking-tight text-slate-100">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-600/20 text-blue-400 border border-blue-500/30">
            <Activity className="h-4 w-4" />
          </div>
          <span className="text-sm">
            NSE <span className="text-blue-400">Pulse</span>
          </span>
        </Link>

        <nav className="flex items-center gap-1 rounded-lg bg-[#161c2c] p-0.5 border border-[#222b3e]">
          <Link
            href="/equity"
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              isEquity
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:text-slate-100 hover:bg-[#1e263b]"
            }`}
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Strength Screener
          </Link>
          <Link
            href="/fno"
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              isFno
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:text-slate-100 hover:bg-[#1e263b]"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            F&amp;O Chain &amp; Strategy
          </Link>
          <Link
            href="/sectors"
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              isSectors
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:text-slate-100 hover:bg-[#1e263b]"
            }`}
          >
            <Compass className="h-3.5 w-3.5" />
            Sector Rotation
          </Link>
          <Link
            href="/math"
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              isMath
                ? "bg-blue-600 text-white shadow"
                : "text-slate-400 hover:text-slate-100 hover:bg-[#1e263b]"
            }`}
          >
            <Sigma className="h-3.5 w-3.5" />
            Math &amp; Algo
          </Link>
        </nav>
      </div>

      <div className="flex items-center gap-4 text-xs tabular-nums">
        {status && (
          <>
            <div className="hidden md:flex items-center gap-4 text-slate-300">
              <div className="flex items-center gap-1.5">
                <span className="text-slate-500">NIFTY</span>
                <span className="font-medium">{status.nifty50.last.toLocaleString("en-IN")}</span>
                <span className={status.nifty50.change >= 0 ? "text-emerald-400" : "text-red-400"}>
                  {status.nifty50.change >= 0 ? "+" : ""}
                  {status.nifty50.pct_change.toFixed(2)}%
                </span>
              </div>
              <div className="h-3 w-px bg-[#222b3e]" />
              <div className="flex items-center gap-1.5">
                <span className="text-slate-500">GIFT NIFTY</span>
                <span className="font-medium">{status.gift_nifty.last.toLocaleString("en-IN")}</span>
                <span className={status.gift_nifty.change >= 0 ? "text-emerald-400" : "text-red-400"}>
                  {status.gift_nifty.change >= 0 ? "+" : ""}
                  {status.gift_nifty.pct_change.toFixed(2)}%
                </span>
              </div>
              <div className="h-3 w-px bg-[#222b3e]" />
              <div className="flex items-center gap-1.5">
                <span className="text-slate-500">VIX</span>
                <span className="font-medium">{status.india_vix.last.toFixed(2)}</span>
              </div>
            </div>

            <div
              className={`flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                status.is_open
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  status.is_open ? "bg-emerald-400 animate-pulse" : "bg-amber-400"
                }`}
              />
              {status.is_open ? "NSE Live" : status.source === "mock" ? "Fallback Mode" : status.status}
            </div>
          </>
        )}

        <button
          onClick={() => loadStatus(false)}
          className="rounded-md p-1.5 text-slate-400 hover:bg-[#1c2438] hover:text-slate-100 transition"
          title="Refresh market status"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
        </button>
      </div>
    </header>
  );
}

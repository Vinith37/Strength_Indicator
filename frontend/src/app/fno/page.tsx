"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { RefreshCw, Save, Zap, FolderOpen, Pencil, Minus, Plus, X, ArrowLeftRight } from "lucide-react";
import { api } from "@/lib/api";
import type {
  OptionChainResponse,
  OptionChainRow,
  PayoffAnalysis,
  SavedStrategy,
  StrategyLeg,
} from "@/lib/types";
import { OptionChainTable } from "@/components/fno/OptionChainTable";
import { PayoffChart } from "@/components/fno/PayoffChart";
import { EditPositionModal } from "@/components/fno/EditPositionModal";
import { useToast } from "@/components/common/ToastProvider";

const TEMPLATES = [
  "Short Straddle",
  "Long Straddle",
  "Short Strangle",
  "Iron Condor",
  "Bull Call Spread",
  "Bear Put Spread",
  "Ratio Call Spread",
  "Covered Call",
] as const;

function fmtINR(v: number | null, unlimited = false) {
  if (unlimited || v === null) return "Unlimited";
  const abs = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  if (abs >= 100000) return `${sign}₹${(abs / 100000).toFixed(2)}L`;
  return `${sign}₹${abs.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

function FnoWorkspaceInner() {
  const { pushToast } = useToast();
  const searchParams = useSearchParams();
  const initialSymbol = (searchParams.get("symbol") || "NIFTY").toUpperCase().replace(/\.NS$/i, "");
  const [symbol, setSymbol] = useState(initialSymbol);
  const [underlyings, setUnderlyings] = useState<{ symbol: string; name?: string; lot_size: number }[]>([
    { symbol: "NIFTY", lot_size: 65 },
    { symbol: "BANKNIFTY", lot_size: 30 },
    { symbol: "FINNIFTY", lot_size: 65 },
    { symbol: "RELIANCE", lot_size: 250 },
    { symbol: "TCS", lot_size: 175 },
  ]);
  const [symMenuOpen, setSymMenuOpen] = useState(false);
  const [symFilter, setSymFilter] = useState("");
  const [expiry, setExpiry] = useState<string>("");
  const [strikeRange, setStrikeRange] = useState(12);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [showGreeks, setShowGreeks] = useState(true);
  const [chain, setChain] = useState<OptionChainResponse | null>(null);
  const [loading, setLoading] = useState(true);

  // Strategy Builder state
  const [legs, setLegs] = useState<StrategyLeg[]>([]);
  const [strategyName, setStrategyName] = useState("Custom Strategy");
  const [targetSpot, setTargetSpot] = useState<number>(24180);
  const [targetDte, setTargetDte] = useState<number>(7);
  const [ivShift, setIvShift] = useState<number>(0);
  const [payoff, setPayoff] = useState<PayoffAnalysis | null>(null);
  const [savedStrategies, setSavedStrategies] = useState<SavedStrategy[]>([]);
  const [editingLeg, setEditingLeg] = useState<StrategyLeg | null>(null);
  const preserveLegsOnSymbolChange = useRef(false);

  // Manual ADD POSITION form state
  const [addSegment, setAddSegment] = useState<"OPTIONS" | "FUTURES">("OPTIONS");
  const [addStrike, setAddStrike] = useState<number>(0);
  const [addOptType, setAddOptType] = useState<"CE" | "PE">("CE");
  const [addAction, setAddAction] = useState<"BUY" | "SELL">("SELL");
  const [addLots, setAddLots] = useState<number>(1);
  const [addLotSize, setAddLotSize] = useState<number>(0);
  const [addExpiry, setAddExpiry] = useState<string>("");

  useEffect(() => {
    api
      .getUnderlyings()
      .then((res) => setUnderlyings([...res.indices, ...res.stocks]))
      .catch(() => {});
    api.getStrategies().then(setSavedStrategies).catch(() => {});
  }, []);

  const loadChain = useCallback(
    async (sym: string, exp?: string, silent = false) => {
      if (!silent) setLoading(true);
      try {
        const data = await api.getOptionChain(sym, exp || undefined, strikeRange);
        setChain(data);
        if (!exp) setExpiry(data.expiry);
        setAddExpiry(data.expiry);
        setAddLotSize(data.lot_size);
        setAddStrike(data.atm_strike);
        setTargetSpot((prev) => (Math.abs(prev - data.spot) / data.spot > 0.25 ? data.spot : data.spot));
        setTargetDte(data.days_to_expiry);
        if (data.warning && !silent) pushToast(data.warning, "warning");
      } catch {
        if (!silent) pushToast(`Failed to load option chain for ${sym}`, "error");
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [strikeRange, pushToast]
  );

  useEffect(() => {
    if (preserveLegsOnSymbolChange.current) {
      preserveLegsOnSymbolChange.current = false;
      loadChain(symbol, expiry || undefined, false);
      return;
    }
    loadChain(symbol, undefined, false);
    setLegs([]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, strikeRange]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = setInterval(() => loadChain(symbol, expiry, true), 12000);
    return () => clearInterval(id);
  }, [autoRefresh, symbol, expiry, loadChain]);

  // Recalculate payoff whenever legs or sliders change
  useEffect(() => {
    if (!chain || legs.length === 0 || chain.symbol !== symbol) {
      setPayoff(null);
      return;
    }
    const timer = setTimeout(() => {
      api
        .calculatePayoff({
          symbol: chain.symbol,
          spot: chain.spot,
          legs,
          days_to_expiry: chain.days_to_expiry,
          target_dte: targetDte,
          iv_shift_pct: ivShift,
          target_spot: targetSpot,
          lot_size: chain.lot_size,
        })
        .then(setPayoff)
        .catch(() => {});
    }, 80);
    return () => clearTimeout(timer);
  }, [chain, symbol, legs, targetDte, ivShift, targetSpot]);

  const handleAddLeg = (action: "BUY" | "SELL", optionType: "CE" | "PE", row: OptionChainRow) => {
    if (!chain) return;
    const side = optionType === "CE" ? row.call : row.put;
    const newLeg: StrategyLeg = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      action,
      option_type: optionType,
      strike: row.strike,
      expiry: chain.expiry,
      lots: 1,
      lot_size: chain.lot_size,
      entry_price: side.ltp,
      iv: side.iv,
      active: true,
    };
    setLegs((prev) => [...prev, newLeg]);
    pushToast(`Added ${action} ${row.strike} ${optionType} @ ₹${side.ltp.toFixed(2)}`, "success");
  };

  const applyTemplate = (tpl: (typeof TEMPLATES)[number]) => {
    if (!chain || chain.rows.length === 0) return;
    const atmIdx = chain.rows.findIndex((r) => r.is_atm);
    const idx = atmIdx >= 0 ? atmIdx : Math.floor(chain.rows.length / 2);
    const at = (offset: number) => chain.rows[Math.max(0, Math.min(chain.rows.length - 1, idx + offset))];

    const mk = (action: "BUY" | "SELL", type: "CE" | "PE", row: OptionChainRow, lots = 1): StrategyLeg => ({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      action,
      option_type: type,
      strike: row.strike,
      expiry: chain.expiry,
      lots,
      lot_size: chain.lot_size,
      entry_price: type === "CE" ? row.call.ltp : row.put.ltp,
      iv: type === "CE" ? row.call.iv : row.put.iv,
      active: true,
    });

    let next: StrategyLeg[] = [];
    if (tpl === "Short Straddle") next = [mk("SELL", "CE", at(0)), mk("SELL", "PE", at(0))];
    if (tpl === "Long Straddle") next = [mk("BUY", "CE", at(0)), mk("BUY", "PE", at(0))];
    if (tpl === "Short Strangle") next = [mk("SELL", "CE", at(2)), mk("SELL", "PE", at(-2))];
    if (tpl === "Iron Condor")
      next = [
        mk("SELL", "CE", at(2)),
        mk("BUY", "CE", at(4)),
        mk("SELL", "PE", at(-2)),
        mk("BUY", "PE", at(-4)),
      ];
    if (tpl === "Bull Call Spread") next = [mk("BUY", "CE", at(0)), mk("SELL", "CE", at(3))];
    if (tpl === "Bear Put Spread") next = [mk("BUY", "PE", at(0)), mk("SELL", "PE", at(-3))];
    if (tpl === "Ratio Call Spread") next = [mk("BUY", "CE", at(0), 1), mk("SELL", "CE", at(2), 2)];
    if (tpl === "Covered Call") {
      const otmCall = at(2);
      next = [
        {
          id: `${Date.now()}-fut`,
          action: "BUY",
          option_type: "FUT",
          strike: chain.futures_price,
          expiry: chain.expiry,
          lots: 1,
          lot_size: chain.lot_size,
          entry_price: chain.futures_price,
          iv: 0,
          active: true,
        },
        mk("SELL", "CE", otmCall, 1),
      ];
    }

    setStrategyName(`${chain.symbol} ${tpl}`);
    setLegs(next);
    setTargetSpot(chain.spot);
    setTargetDte(chain.days_to_expiry);
    setIvShift(0);
  };

  const handleSaveStrategy = async () => {
    if (!chain || legs.length === 0) return;
    try {
      const saved = await api.saveStrategy({
        name: strategyName.trim() || `${chain.symbol} Strategy`,
        symbol: chain.symbol,
        expiry: chain.expiry,
        legs,
      });
      setSavedStrategies((prev) => [saved, ...prev.filter((s) => s.id !== saved.id)]);
      pushToast(`Saved strategy "${saved.name}"`, "success");
    } catch {
      pushToast("Failed to save strategy", "error");
    }
  };

  // Opstra-style adjustment: close/book existing leg at live LTP (or reopen)
  const getLivePriceForLeg = (leg: StrategyLeg): number => {
    if (!chain) return leg.entry_price;
    if (leg.option_type === "FUT") return chain.spot;
    const row = chain.rows.find((r) => r.strike === leg.strike);
    if (!row) return leg.entry_price;
    return leg.option_type === "CE" ? row.call.ltp : row.put.ltp;
  };

  const handleToggleCloseLeg = (leg: StrategyLeg) => {
    const ltp = getLivePriceForLeg(leg);
    setLegs((prev) =>
      prev.map((l) =>
        l.id === leg.id
          ? l.closed
            ? { ...l, closed: false, exit_price: undefined }
            : { ...l, closed: true, exit_price: ltp }
          : l
      )
    );
  };

  // Opstra-style Roll: close current strike & add a new open leg shifted 1 strike OTM
  const handleRollLeg = (leg: StrategyLeg) => {
    if (!chain || leg.option_type === "FUT" || leg.closed) return;
    const rows = chain.rows;
    const currIdx = rows.findIndex((r) => r.strike === leg.strike);
    const nextIdx =
      leg.option_type === "CE"
        ? Math.min(rows.length - 1, currIdx >= 0 ? currIdx + 1 : rows.length - 1)
        : Math.max(0, currIdx >= 0 ? currIdx - 1 : 0);
    const targetRow = rows[nextIdx];
    if (!targetRow) return;
    const exitPrice = getLivePriceForLeg(leg);
    const newSide = leg.option_type === "CE" ? targetRow.call : targetRow.put;

    const newLeg: StrategyLeg = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      action: leg.action,
      option_type: leg.option_type,
      strike: targetRow.strike,
      expiry: chain.expiry,
      lots: leg.lots,
      lot_size: leg.lot_size,
      entry_price: newSide.ltp,
      iv: newSide.iv,
      active: true,
      closed: false,
    };

    setLegs((prev) => [
      ...prev.map((l) =>
        l.id === leg.id ? { ...l, closed: true, exit_price: exitPrice } : l
      ),
      newLeg,
    ]);
    pushToast(
      `Rolled ${leg.strike} ${leg.option_type} → ${targetRow.strike} ${leg.option_type} (booked @ ₹${exitPrice.toFixed(2)})`,
      "success"
    );
  };

  const spotMin = chain ? Math.round(chain.spot * 0.9) : 20000;
  const spotMax = chain ? Math.round(chain.spot * 1.1) : 28000;

  const handleManualAddPosition = () => {
    if (!chain) return;
    const effectiveLotSize = addLotSize > 0 ? addLotSize : chain.lot_size;
    const effectiveExpiry = addExpiry || chain.expiry;
    if (addSegment === "FUTURES") {
      const leg: StrategyLeg = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        action: addAction,
        option_type: "FUT",
        strike: chain.futures_price,
        expiry: effectiveExpiry,
        lots: addLots,
        lot_size: effectiveLotSize,
        entry_price: chain.futures_price,
        iv: 0,
        active: true,
        closed: false,
      };
      setLegs((prev) => [...prev, leg]);
      pushToast(`Added ${addAction} ${addLots}x FUTURES (${effectiveExpiry}) @ ₹${chain.futures_price.toFixed(2)}`, "success");
      return;
    }
    const row = chain.rows.find((r) => r.strike === addStrike) || chain.rows.find((r) => r.is_atm) || chain.rows[0];
    if (!row) return;
    const side = addOptType === "CE" ? row.call : row.put;
    const leg: StrategyLeg = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      action: addAction,
      option_type: addOptType,
      strike: row.strike,
      expiry: effectiveExpiry,
      lots: addLots,
      lot_size: effectiveLotSize,
      entry_price: side.ltp,
      iv: side.iv,
      active: true,
      closed: false,
    };
    setLegs((prev) => [...prev, leg]);
    pushToast(`Added ${addAction} ${addLots}x ${effectiveExpiry} ${row.strike} ${addOptType} @ ₹${side.ltp.toFixed(2)}`, "success");
  };

  const selectedAddRow =
    chain?.rows.find((r) => r.strike === addStrike) ||
    chain?.rows.find((r) => r.is_atm) ||
    null;
  const selectedAddPrice =
    addSegment === "FUTURES"
      ? chain?.futures_price ?? 0
      : selectedAddRow
      ? addOptType === "CE"
        ? selectedAddRow.call.ltp
        : selectedAddRow.put.ltp
      : 0;
  const selectedAddIv =
    addSegment === "FUTURES"
      ? 0
      : selectedAddRow
      ? addOptType === "CE"
        ? selectedAddRow.call.iv
        : selectedAddRow.put.iv
      : 0;

  return (
    <div className="flex flex-col gap-3 p-3 lg:p-4 max-w-[1680px] mx-auto">
      {/* Controls & Header Metrics */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#222b3e] bg-[#111622] px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <div className="relative">
            <button
              onClick={() => setSymMenuOpen((o) => !o)}
              className="flex items-center gap-2 rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 font-semibold text-slate-100 hover:border-blue-500/50 transition"
            >
              <span>{symbol}</span>
              <span className="text-[10px] font-normal text-slate-400">
                (Lot {chain?.lot_size ?? underlyings.find((u) => u.symbol === symbol)?.lot_size ?? "—"})
              </span>
              <span className="text-[10px] text-slate-500">({underlyings.length} F&amp;O)</span>
            </button>
            {symMenuOpen && (
              <div className="absolute left-0 top-10 z-50 w-72 rounded-lg border border-[#222b3e] bg-[#111622] p-2 shadow-2xl">
                <input
                  autoFocus
                  value={symFilter}
                  onChange={(e) => setSymFilter(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && symFilter.trim()) {
                      setSymbol(symFilter.trim().toUpperCase());
                      setSymMenuOpen(false);
                      setSymFilter("");
                    }
                  }}
                  placeholder={`Search ${underlyings.length} F&O stocks / indices...`}
                  className="mb-2 w-full rounded border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-xs text-slate-100 outline-none focus:border-blue-500"
                />
                <div className="max-h-72 overflow-y-auto space-y-0.5">
                  {underlyings
                    .filter(
                      (u) =>
                        !symFilter.trim() ||
                        u.symbol.includes(symFilter.trim().toUpperCase()) ||
                        (u.name || "").toUpperCase().includes(symFilter.trim().toUpperCase())
                    )
                    .map((u) => (
                      <button
                        key={u.symbol}
                        onClick={() => {
                          setSymbol(u.symbol);
                          setSymMenuOpen(false);
                          setSymFilter("");
                        }}
                        className={`flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-xs transition ${
                          u.symbol === symbol
                            ? "bg-blue-600/20 text-blue-200"
                            : "text-slate-200 hover:bg-[#1c2438]"
                        }`}
                      >
                        <div className="truncate pr-2">
                          <div className="font-semibold">{u.symbol}</div>
                          {u.name && <div className="text-[10px] text-slate-400 truncate">{u.name}</div>}
                        </div>
                        <span className="shrink-0 text-[10px] text-slate-400 tabular-nums">
                          Lot {u.lot_size}
                        </span>
                      </button>
                    ))}
                </div>
              </div>
            )}
          </div>

          <select
            value={expiry}
            onChange={(e) => {
              setExpiry(e.target.value);
              loadChain(symbol, e.target.value, false);
            }}
            className="rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-slate-200 outline-none focus:border-blue-500"
          >
            {(chain?.expiries || []).map((ex) => (
              <option key={ex} value={ex}>
                {ex}
              </option>
            ))}
          </select>

          <select
            value={strikeRange}
            onChange={(e) => setStrikeRange(Number(e.target.value))}
            className="rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-slate-200 outline-none focus:border-blue-500"
          >
            <option value={8}>±8 Strikes</option>
            <option value={12}>±12 Strikes</option>
            <option value={15}>±15 Strikes</option>
            <option value={20}>±20 Strikes</option>
          </select>

          <button
            onClick={() => setShowGreeks((g) => !g)}
            className={`rounded-md border px-2.5 py-1.5 font-medium transition ${
              showGreeks
                ? "border-blue-500/40 bg-blue-500/15 text-blue-300"
                : "border-[#222b3e] bg-[#0b0e14] text-slate-400"
            }`}
          >
            Greeks {showGreeks ? "ON" : "OFF"}
          </button>

          <button
            onClick={() => setAutoRefresh((r) => !r)}
            className={`rounded-md border px-2.5 py-1.5 font-medium transition ${
              autoRefresh
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                : "border-[#222b3e] bg-[#0b0e14] text-slate-400"
            }`}
          >
            Auto-Refresh {autoRefresh ? "ON" : "OFF"}
          </button>

          <button
            onClick={() => loadChain(symbol, expiry, false)}
            className="rounded-md border border-[#222b3e] bg-[#0b0e14] p-1.5 text-slate-300 hover:bg-[#1c2438]"
            title="Refresh Option Chain"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>

        {/* Metrics Bar */}
        {chain && (
          <div className="flex flex-wrap items-center gap-4 text-xs tabular-nums">
            <div>
              <span className="text-slate-500 mr-1">Spot</span>
              <span className="font-bold text-slate-100">{chain.spot.toLocaleString("en-IN")}</span>
            </div>
            <div>
              <span className="text-slate-500 mr-1">Fut</span>
              <span className="font-semibold text-slate-300">{chain.futures_price.toLocaleString("en-IN")}</span>
            </div>
            <div>
              <span className="text-slate-500 mr-1">ATM IV</span>
              <span className="font-semibold text-amber-300">{chain.atm_iv.toFixed(1)}%</span>
            </div>
            <div>
              <span className="text-slate-500 mr-1">PCR</span>
              <span className={`font-semibold ${chain.pcr >= 1 ? "text-emerald-400" : "text-red-400"}`}>
                {chain.pcr.toFixed(2)}
              </span>
            </div>
            <div>
              <span className="text-slate-500 mr-1">Max Pain</span>
              <span className="font-semibold text-blue-300">{chain.max_pain.toLocaleString("en-IN")}</span>
            </div>
            {chain.atm_straddle !== undefined && (
              <div>
                <span className="text-slate-500 mr-1">Straddle</span>
                <span className="font-semibold text-slate-200">
                  ₹{chain.atm_straddle.toFixed(1)} (±{chain.expected_move_pct?.toFixed(2)}%)
                </span>
              </div>
            )}
            {chain.support_strike !== undefined && chain.resistance_strike !== undefined && (
              <div className="hidden lg:block">
                <span className="text-slate-500 mr-1">S / R</span>
                <span className="font-semibold text-emerald-400">{chain.support_strike}</span>
                <span className="text-slate-600 mx-1">/</span>
                <span className="font-semibold text-red-400">{chain.resistance_strike}</span>
              </div>
            )}
            {chain.source === "mock" && (
              <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-300">
                Fallback
              </span>
            )}
          </div>
        )}
      </div>

      {/* Strategy Builder + Payoff Section */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-3">
        {/* Left: Leg Builder & Templates */}
        <div className="xl:col-span-5 flex flex-col gap-3 rounded-xl border border-[#222b3e] bg-[#111622] p-3.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
              <Zap className="h-4 w-4 text-blue-400" />
              Strategy Builder
            </div>
            <div className="flex items-center gap-1.5">
              <button
                onClick={handleSaveStrategy}
                disabled={legs.length === 0}
                className="flex items-center gap-1 rounded bg-blue-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-blue-500 disabled:opacity-40"
              >
                <Save className="h-3 w-3" /> Save
              </button>
              <button
                onClick={() => setLegs([])}
                disabled={legs.length === 0}
                className="rounded border border-[#222b3e] bg-[#161c2c] px-2 py-1 text-[11px] text-slate-400 hover:text-red-300 disabled:opacity-40"
              >
                Clear
              </button>
            </div>
          </div>

          <input
            value={strategyName}
            onChange={(e) => setStrategyName(e.target.value)}
            className="w-full rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1 text-xs text-slate-100 outline-none focus:border-blue-500"
            placeholder="Strategy name..."
          />

          {/* Quick Templates */}
          <div className="flex flex-wrap gap-1.5">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl}
                onClick={() => applyTemplate(tpl)}
                className="rounded-md border border-[#222b3e] bg-[#161c2c] px-2 py-1 text-[10px] font-medium text-slate-300 hover:border-blue-500/40 hover:text-blue-200 transition"
              >
                {tpl}
              </button>
            ))}
          </div>

          {/* Manual ADD POSITION Bar (Opstra-style) */}
          <div className="rounded-lg border border-[#222b3e] bg-[#0b0e14] p-2.5 space-y-2 text-[11px]">
            <div className="grid grid-cols-4 gap-1.5">
              <select
                value={addSegment}
                onChange={(e) => setAddSegment(e.target.value as "OPTIONS" | "FUTURES")}
                className="rounded border border-[#222b3e] bg-[#111622] px-1.5 py-1 text-slate-200 outline-none focus:border-blue-500"
              >
                <option value="OPTIONS">Options</option>
                <option value="FUTURES">Futures</option>
              </select>
              <select
                value={addExpiry || chain?.expiry || ""}
                onChange={(e) => {
                  const newExp = e.target.value;
                  setAddExpiry(newExp);
                  setExpiry(newExp);
                  loadChain(symbol, newExp, false);
                }}
                className="rounded border border-[#222b3e] bg-[#111622] px-1.5 py-1 text-slate-200 outline-none focus:border-blue-500 tabular-nums"
                title="Position Expiry"
              >
                {(chain?.expiries || []).map((ex) => (
                  <option key={ex} value={ex}>
                    {ex}
                  </option>
                ))}
              </select>
              {addSegment === "OPTIONS" ? (
                <>
                  <select
                    value={addStrike}
                    onChange={(e) => setAddStrike(Number(e.target.value))}
                    className="rounded border border-[#222b3e] bg-[#111622] px-1.5 py-1 text-slate-200 outline-none focus:border-blue-500 tabular-nums"
                  >
                    {(chain?.rows || []).map((r) => (
                      <option key={r.strike} value={r.strike}>
                        {r.strike}
                      </option>
                    ))}
                  </select>
                  <select
                    value={addOptType}
                    onChange={(e) => setAddOptType(e.target.value as "CE" | "PE")}
                    className="rounded border border-[#222b3e] bg-[#111622] px-1.5 py-1 text-slate-200 outline-none focus:border-blue-500"
                  >
                    <option value="CE">CE</option>
                    <option value="PE">PE</option>
                  </select>
                </>
              ) : (
                <div className="col-span-2 flex items-center rounded border border-[#222b3e] bg-[#111622] px-2 text-slate-400 tabular-nums">
                  {addExpiry || chain?.expiry || "Near"} FUT
                </div>
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setAddAction("BUY")}
                  className={`rounded px-2 py-0.5 text-[10px] font-semibold border ${
                    addAction === "BUY"
                      ? "border-emerald-500/50 bg-emerald-500/20 text-emerald-300"
                      : "border-[#222b3e] text-slate-400"
                  }`}
                >
                  Buy
                </button>
                <button
                  onClick={() => setAddAction("SELL")}
                  className={`rounded px-2 py-0.5 text-[10px] font-semibold border ${
                    addAction === "SELL"
                      ? "border-red-500/50 bg-red-500/20 text-red-300"
                      : "border-[#222b3e] text-slate-400"
                  }`}
                >
                  Sell
                </button>
                <div className="flex items-center rounded border border-[#222b3e] bg-[#111622]">
                  <button
                    onClick={() => setAddLots((n) => Math.max(1, n - 1))}
                    className="px-1.5 py-0.5 text-slate-400 hover:text-white"
                  >
                    <Minus className="h-3 w-3" />
                  </button>
                  <span className="w-6 text-center font-semibold text-slate-100 tabular-nums">{addLots}</span>
                  <button
                    onClick={() => setAddLots((n) => n + 1)}
                    className="px-1.5 py-0.5 text-slate-400 hover:text-white"
                  >
                    <Plus className="h-3 w-3" />
                  </button>
                </div>
                <div className="flex items-center gap-1 text-[10px] text-slate-500">
                  <span>×</span>
                  <input
                    type="number"
                    min={1}
                    value={addLotSize || chain?.lot_size || 1}
                    onChange={(e) => setAddLotSize(Math.max(1, Number(e.target.value) || 1))}
                    className="w-14 rounded border border-[#222b3e] bg-[#111622] px-1 py-0.5 text-center text-slate-200 outline-none focus:border-blue-500 tabular-nums"
                    title="Lot Size (quantity per lot)"
                  />
                </div>
              </div>
              <div className="flex items-center gap-2 tabular-nums">
                <span className="text-slate-400">
                  Price: <strong className="text-slate-100">₹{selectedAddPrice.toFixed(2)}</strong>
                </span>
                {addSegment === "OPTIONS" && (
                  <span className="text-slate-400">
                    IV: <strong className="text-amber-300">{selectedAddIv.toFixed(1)}</strong>
                  </span>
                )}
                <button
                  onClick={handleManualAddPosition}
                  className="rounded bg-blue-600 px-2.5 py-1 text-[10px] font-semibold uppercase text-white hover:bg-blue-500 transition"
                >
                  Add Position
                </button>
              </div>
            </div>
          </div>

          {/* Active Legs — Compact Opstra-Style Rows + Summary Table */}
          <div className="space-y-1.5">
            {legs.length > 0 && (
              <label className="flex cursor-pointer items-center gap-2 px-1 py-1 text-[11px] text-slate-400">
                <input
                  type="checkbox"
                  checked={legs.every((l) => l.active)}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setLegs((prev) => prev.map((l) => ({ ...l, active: checked })));
                  }}
                  className="h-3.5 w-3.5 accent-blue-500 rounded"
                />
                Select All
              </label>
            )}

            <div className="max-h-60 overflow-y-auto divide-y divide-[#1e2638] rounded-lg border border-[#222b3e] bg-[#0b0e14]">
              {legs.length === 0 ? (
                <div className="py-6 text-center text-xs text-slate-500">
                  Hover any strike in the Option Chain and click <strong>B</strong> / <strong>S</strong>, or choose a template above.
                </div>
              ) : (
                legs.map((leg) => {
                  const sign = leg.action === "BUY" ? 1 : -1;
                  const markPrice = leg.closed ? (leg.exit_price ?? leg.entry_price) : getLivePriceForLeg(leg);
                  const legPnl = Math.round(sign * (markPrice - leg.entry_price) * leg.lots * leg.lot_size);
                  const contractLabel =
                    leg.option_type === "FUT" ? "FUTURES" : `${leg.strike}${leg.option_type}`;
                  return (
                    <div
                      key={leg.id}
                      className={`flex items-center justify-between gap-2 px-2.5 py-2 text-[11px] tabular-nums transition ${
                        leg.closed ? "bg-[#111622]/70 opacity-80" : "hover:bg-[#141b2a]"
                      } ${!leg.active ? "opacity-45" : ""}`}
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <input
                          type="checkbox"
                          checked={leg.active}
                          onChange={() =>
                            setLegs((prev) =>
                              prev.map((l) => (l.id === leg.id ? { ...l, active: !l.active } : l))
                            )
                          }
                          className="h-3.5 w-3.5 shrink-0 accent-blue-500 rounded cursor-pointer"
                        />
                        <button
                          onClick={() =>
                            setLegs((prev) =>
                              prev.map((l) =>
                                l.id === leg.id ? { ...l, action: l.action === "BUY" ? "SELL" : "BUY" } : l
                              )
                            )
                          }
                          className={`flex h-5 w-5 shrink-0 items-center justify-center rounded text-[10px] font-bold ${
                            leg.action === "BUY"
                              ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                              : "bg-red-500/20 text-red-400 border border-red-500/30"
                          }`}
                          title="Click to flip Buy / Sell"
                        >
                          {leg.action === "BUY" ? "B" : "S"}
                        </button>
                        <div className="truncate text-slate-200">
                          <span className="font-semibold">{leg.lots}x</span>{" "}
                          {leg.expiry && <span className="text-slate-400">{leg.expiry}</span>}{" "}
                          <span className="font-semibold text-slate-100">{contractLabel}</span>
                          <span className="text-slate-500"> - </span>
                          <span className="font-medium text-slate-200">₹{leg.entry_price}</span>{" "}
                          <span
                            className={`font-semibold ${
                              legPnl > 0 ? "text-emerald-400" : legPnl < 0 ? "text-red-400" : "text-slate-400"
                            }`}
                          >
                            ({legPnl > 0 ? `+${legPnl}` : legPnl})
                          </span>
                        </div>
                      </div>

                      <div className="flex shrink-0 items-center gap-1.5">
                        <button
                          onClick={() => setEditingLeg(leg)}
                          className="rounded p-1 text-slate-400 hover:bg-[#1e2638] hover:text-blue-300 transition"
                          title="Edit Position (Lot Size, Entry, Exit, Delete)"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => handleToggleCloseLeg(leg)}
                          className="p-0.5 transition"
                          title={
                            leg.closed
                              ? "Closed / Booked (click to reopen)"
                              : "Open (click to close at live LTP)"
                          }
                        >
                          <span
                            className={`block h-2.5 w-2.5 rounded-full ${
                              leg.closed ? "bg-red-500" : "bg-emerald-400"
                            }`}
                          />
                        </button>
                        <button
                          onClick={() => handleRollLeg(leg)}
                          disabled={leg.closed || leg.option_type === "FUT"}
                          className="rounded p-1 text-slate-400 hover:bg-[#1e2638] hover:text-blue-300 disabled:opacity-25 transition"
                          title="Roll to next OTM strike"
                        >
                          <ArrowLeftRight className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {/* Opstra-style 2-Column Strategy Summary Table */}
            {payoff && (
              <div className="mt-2 divide-y divide-[#1a2233] rounded-lg border border-[#222b3e] bg-[#0b0e14] px-3 py-1 text-[11px] tabular-nums">
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Prob. of Profit</span>
                  <span className="font-semibold text-slate-100">{payoff.pop_pct.toFixed(2)}%</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Max. Profit</span>
                  <span className="font-semibold text-emerald-400">
                    {fmtINR(payoff.max_profit, payoff.is_unlimited_profit)}
                    {payoff.roi_pct != null ? ` (${payoff.roi_pct}%)` : ""}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Max. Loss</span>
                  <span className="font-semibold text-red-400">
                    {payoff.is_unlimited_loss ? "₹ Undefined" : fmtINR(payoff.max_loss)}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Max. RR Ratio</span>
                  <span className="font-semibold text-slate-200">
                    {payoff.risk_reward ? `1 : ${payoff.risk_reward}` : "NA"}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Breakevens</span>
                  <span className="font-semibold text-slate-100">
                    {payoff.breakevens.length ? payoff.breakevens.join(", ") : "—"}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Total PNL</span>
                  <span
                    className={`font-semibold ${
                      (payoff.realized_pnl ?? 0) > 0
                        ? "text-emerald-400"
                        : (payoff.realized_pnl ?? 0) < 0
                        ? "text-red-400"
                        : "text-slate-200"
                    }`}
                  >
                    {fmtINR(payoff.realized_pnl ?? 0)}
                    {payoff.estimated_margin > 0
                      ? ` (${(((payoff.realized_pnl ?? 0) / payoff.estimated_margin) * 100).toFixed(2)}%)`
                      : ""}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">
                    {payoff.net_premium >= 0 ? "Net Credit" : "Net Debit"}
                  </span>
                  <span className="font-semibold text-slate-100">
                    {payoff.net_premium >= 0 ? "+" : ""}
                    {fmtINR(payoff.net_premium)}
                  </span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-slate-400">Estimated Margin/Premium</span>
                  <span className="font-semibold text-slate-100">
                    +{fmtINR(payoff.estimated_margin)}
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Saved Strategies */}
          {savedStrategies.length > 0 && (
            <div className="border-t border-[#222b3e] pt-2">
              <div className="mb-1.5 flex items-center gap-1 text-[10px] uppercase tracking-wider text-slate-500">
                <FolderOpen className="h-3 w-3" /> Saved Strategies
              </div>
              <div className="flex flex-wrap gap-1.5">
                {savedStrategies.map((s) => (
                  <div
                    key={s.id}
                    className="flex items-center gap-1 rounded border border-[#222b3e] bg-[#0b0e14] pl-2 pr-1 py-0.5 text-[10px] text-slate-300 hover:border-blue-500/40"
                  >
                    <button
                      onClick={() => {
                        setStrategyName(s.name);
                        setLegs(s.legs);
                        if (s.symbol && s.symbol !== symbol) {
                          preserveLegsOnSymbolChange.current = true;
                          setExpiry(s.expiry || "");
                          setSymbol(s.symbol);
                        } else if (s.expiry && s.expiry !== expiry) {
                          setExpiry(s.expiry);
                          loadChain(symbol, s.expiry, false);
                        }
                        pushToast(`Loaded "${s.name}" (${s.symbol})`, "info");
                      }}
                      className="hover:text-white"
                    >
                      {s.name}
                    </button>
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        try {
                          await api.deleteStrategy(s.id);
                          setSavedStrategies((prev) => prev.filter((item) => item.id !== s.id));
                          pushToast(`Deleted "${s.name}"`, "info");
                        } catch {
                          pushToast("Failed to delete strategy", "error");
                        }
                      }}
                      className="rounded p-0.5 text-slate-500 hover:bg-red-500/20 hover:text-red-400 transition"
                      title={`Delete "${s.name}"`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right: Payoff Chart, Summary Cards & What-If Sliders */}
        <div className="xl:col-span-7 flex flex-col gap-3 rounded-xl border border-[#222b3e] bg-[#111622] p-3.5">
          {/* Summary KPI Row */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs tabular-nums">
            <div className="rounded-lg bg-[#161c2c] px-2.5 py-2 border border-[#222b3e]">
              <div className="text-[10px] text-slate-500">Max Profit</div>
              <div className="font-bold text-emerald-400">
                {payoff ? fmtINR(payoff.max_profit, payoff.is_unlimited_profit) : "—"}
                {payoff?.roi_pct != null && (
                  <span className="ml-1 text-[10px] font-normal text-emerald-300/80">
                    ({payoff.roi_pct}%)
                  </span>
                )}
              </div>
            </div>
            <div className="rounded-lg bg-[#161c2c] px-2.5 py-2 border border-[#222b3e]">
              <div className="text-[10px] text-slate-500">Max Loss</div>
              <div className="font-bold text-red-400">
                {payoff ? fmtINR(payoff.max_loss, payoff.is_unlimited_loss) : "—"}
              </div>
            </div>
            <div className="rounded-lg bg-[#161c2c] px-2.5 py-2 border border-[#222b3e]">
              <div className="text-[10px] text-slate-500">PoP / R:R</div>
              <div className="font-bold text-blue-300">
                {payoff ? `${payoff.pop_pct.toFixed(1)}%` : "—"}{" "}
                <span className="text-slate-400 font-normal">
                  {payoff?.risk_reward ? `| 1:${payoff.risk_reward}` : ""}
                </span>
              </div>
            </div>
            <div className="rounded-lg bg-[#161c2c] px-2.5 py-2 border border-[#222b3e]">
              <div className="text-[10px] text-slate-500">Est. Margin / T+0 P&amp;L</div>
              <div className="font-bold text-slate-100">
                {payoff ? fmtINR(payoff.estimated_margin) : "—"}
                {payoff && (
                  <span className={`ml-1.5 text-[11px] ${payoff.target_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                    ({fmtINR(payoff.target_pnl)})
                  </span>
                )}
              </div>
            </div>
          </div>

          <PayoffChart payoff={payoff} atmIv={chain?.atm_iv} />

          {/* What-If Sliders & Net Greeks */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs tabular-nums">
            <div className="rounded-lg bg-[#161c2c] p-2.5 border border-[#222b3e]">
              <div className="flex justify-between mb-1">
                <span className="text-slate-400">Target Spot</span>
                <span className="font-semibold text-amber-300">{targetSpot.toLocaleString("en-IN")}</span>
              </div>
              <input
                type="range"
                min={spotMin}
                max={spotMax}
                step={chain?.strike_step ? chain.strike_step / 2 : 10}
                value={targetSpot}
                onChange={(e) => setTargetSpot(Number(e.target.value))}
                className="w-full accent-amber-400"
              />
            </div>

            <div className="rounded-lg bg-[#161c2c] p-2.5 border border-[#222b3e]">
              <div className="flex justify-between mb-1">
                <span className="text-slate-400">Target DTE</span>
                <span className="font-semibold text-blue-300">{targetDte.toFixed(1)}d</span>
              </div>
              <input
                type="range"
                min={0}
                max={Math.max(1, chain?.days_to_expiry || 7)}
                step={0.5}
                value={targetDte}
                onChange={(e) => setTargetDte(Number(e.target.value))}
                className="w-full accent-blue-400"
              />
            </div>

            <div className="rounded-lg bg-[#161c2c] p-2.5 border border-[#222b3e]">
              <div className="flex justify-between mb-1">
                <span className="text-slate-400">IV Shift (%)</span>
                <span className="font-semibold text-purple-300">
                  {ivShift >= 0 ? "+" : ""}
                  {ivShift}%
                </span>
              </div>
              <input
                type="range"
                min={-15}
                max={15}
                step={0.5}
                value={ivShift}
                onChange={(e) => setIvShift(Number(e.target.value))}
                className="w-full accent-purple-400"
              />
            </div>
          </div>

          {payoff && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0b0e14] border border-[#222b3e] px-3 py-2 text-[11px] tabular-nums">
              <div className="flex items-center gap-3 text-slate-400">
                <span>
                  Breakevens:{" "}
                  <span className="font-semibold text-slate-200">
                    {payoff.breakevens.length ? payoff.breakevens.join(", ") : "None"}
                  </span>
                </span>
                {payoff.realized_pnl !== undefined && payoff.realized_pnl !== 0 && (
                  <span>
                    Realized:{" "}
                    <strong className={payoff.realized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}>
                      {fmtINR(payoff.realized_pnl)}
                    </strong>
                  </span>
                )}
              </div>
              <div className="flex items-center gap-3 text-slate-300">
                <span>Δ <strong className="text-white">{payoff.net_greeks.delta}</strong></span>
                <span>Θ <strong className={payoff.net_greeks.theta >= 0 ? "text-emerald-400" : "text-red-400"}>{payoff.net_greeks.theta}</strong></span>
                <span>Γ <strong className="text-white">{payoff.net_greeks.gamma}</strong></span>
                <span>ν <strong className="text-white">{payoff.net_greeks.vega}</strong></span>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Live Option Chain Table */}
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Live Option Chain — {symbol} ({expiry || "Nearest"})
          </h2>
          <span className="text-[11px] text-slate-500">
            Hover any LTP cell for quick <span className="text-emerald-400 font-semibold">B</span> /{" "}
            <span className="text-red-400 font-semibold">S</span> leg buttons
          </span>
        </div>
        {loading && !chain ? (
          <div className="h-64 rounded-lg border border-[#222b3e] bg-[#111622] animate-pulse" />
        ) : (
          <OptionChainTable rows={chain?.rows || []} onAddLeg={handleAddLeg} showGreeks={showGreeks} />
        )}
      </div>

      {editingLeg && (
        <EditPositionModal
          leg={editingLeg}
          chain={chain}
          onModify={(updated) => {
            setLegs((prev) => prev.map((l) => (l.id === updated.id ? updated : l)));
            pushToast("Position modified", "success");
          }}
          onClosePosition={(updated, exitPrice) => {
            setLegs((prev) =>
              prev.map((l) =>
                l.id === updated.id ? { ...updated, closed: true, exit_price: exitPrice } : l
              )
            );
            pushToast(`Position closed @ ₹${exitPrice.toFixed(2)}`, "info");
          }}
          onDelete={(id) => {
            setLegs((prev) => prev.filter((l) => l.id !== id));
            pushToast("Position removed", "info");
          }}
          onDismiss={() => setEditingLeg(null)}
        />
      )}
    </div>
  );
}

export default function FnoWorkspacePage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-64 items-center justify-center text-xs text-slate-400">
          Loading F&amp;O Workspace...
        </div>
      }
    >
      <FnoWorkspaceInner />
    </Suspense>
  );
}

"use client";

import React, { useState } from "react";
import { Minus, Plus, Trash2, X } from "lucide-react";
import type { OptionChainResponse, StrategyLeg } from "@/lib/types";

interface Props {
  leg: StrategyLeg;
  chain: OptionChainResponse | null;
  onModify: (updated: StrategyLeg) => void;
  onClosePosition: (leg: StrategyLeg, exitPrice: number) => void;
  onDelete: (id: string) => void;
  onDismiss: () => void;
}

export function EditPositionModal({
  leg,
  chain,
  onModify,
  onClosePosition,
  onDelete,
  onDismiss,
}: Props) {
  const isFut = leg.option_type === "FUT";
  const liveLtp = (() => {
    if (!chain) return leg.entry_price;
    if (isFut) return chain.spot;
    const match = chain.rows.find((r) => r.strike === leg.strike);
    if (!match) return leg.entry_price;
    return leg.option_type === "CE" ? match.call.ltp : match.put.ltp;
  })();

  const [expiry, setExpiry] = useState(leg.expiry || chain?.expiry || "");
  const [action, setAction] = useState<"BUY" | "SELL">(leg.action);
  const [lots, setLots] = useState(leg.lots);
  const [lotSize, setLotSize] = useState(leg.lot_size || chain?.lot_size || 1);
  const [entryPrice, setEntryPrice] = useState(String(leg.entry_price));
  const [exitPrice, setExitPrice] = useState(
    String(leg.exit_price !== undefined ? leg.exit_price : liveLtp)
  );

  const numericEntry = Math.max(0, Number(entryPrice) || 0);
  const numericExit = Math.max(0, Number(exitPrice) || 0);
  const sign = action === "BUY" ? 1 : -1;
  const previewPnl = sign * (numericExit - numericEntry) * lots * lotSize;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs"
      onClick={onDismiss}
    >
      <div
        className="w-full max-w-sm rounded-xl border border-[#2a354d] bg-[#111622] p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between border-b border-[#222b3e] pb-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Edit Position</h3>
            <p className="text-[11px] text-slate-400">
              {isFut ? `${chain?.symbol || ""} FUTURES` : `${leg.strike} ${leg.option_type}`}
            </p>
          </div>
          <button
            onClick={onDismiss}
            className="rounded p-1 text-slate-400 hover:bg-[#1c2438] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 text-xs">
          {/* Expiry */}
          <div>
            <select
              value={expiry}
              onChange={(e) => {
                const nextExp = e.target.value;
                setExpiry(nextExp);
                // Refresh live LTP & IV when changing expiry on an option leg
                if (!isFut && chain?.symbol) {
                  import("@/lib/api").then(({ api }) =>
                    api.getOptionChain(chain.symbol, nextExp, 20).then((newChain) => {
                      const row = newChain.rows.find((r) => r.strike === leg.strike);
                      if (row) {
                        const side = leg.option_type === "CE" ? row.call : row.put;
                        setEntryPrice(String(side.ltp));
                        setExitPrice(String(side.ltp));
                      }
                    }).catch(() => {})
                  );
                }
              }}
              className="w-full border-b border-[#2a354d] bg-transparent pb-1.5 text-sm font-medium text-slate-100 outline-none focus:border-blue-500"
            >
              {(chain?.expiries || [expiry]).map((ex) => (
                <option key={ex} value={ex} className="bg-[#111622]">
                  {ex}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-[10px] text-slate-500">Select Expiry</span>
          </div>

          {/* Buy / Sell */}
          <div className="flex items-center gap-5">
            <label className="flex cursor-pointer items-center gap-2 text-slate-200">
              <input
                type="radio"
                checked={action === "BUY"}
                onChange={() => setAction("BUY")}
                className="accent-emerald-500"
              />
              Buy
            </label>
            <label className="flex cursor-pointer items-center gap-2 text-slate-200">
              <input
                type="radio"
                checked={action === "SELL"}
                onChange={() => setAction("SELL")}
                className="accent-red-500"
              />
              Sell
            </label>
          </div>

          {/* Lot Qty & Lot Size */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <span className="mb-1.5 block text-[11px] font-medium text-slate-300">
                Lot Qty: {lots}
              </span>
              <div className="flex items-center rounded-lg border border-[#2a354d] bg-[#0b0e14]">
                <button
                  onClick={() => setLots((n) => Math.max(1, n - 1))}
                  className="px-2.5 py-2 text-slate-400 hover:text-white"
                >
                  <Minus className="h-3.5 w-3.5" />
                </button>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={lots}
                  onChange={(e) => setLots(Math.max(1, Number(e.target.value) || 1))}
                  className="w-full bg-transparent text-center font-semibold text-slate-100 outline-none tabular-nums"
                />
                <button
                  onClick={() => setLots((n) => n + 1)}
                  className="px-2.5 py-2 text-slate-400 hover:text-white"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
            <div>
              <span className="mb-1.5 block text-[11px] font-medium text-slate-300">
                Lot Size (Qty/Lot)
              </span>
              <input
                type="number"
                min={1}
                value={lotSize}
                onChange={(e) => setLotSize(Math.max(1, Number(e.target.value) || 1))}
                className="w-full rounded-lg border border-[#2a354d] bg-[#0b0e14] px-3 py-2 text-center font-semibold text-slate-100 outline-none focus:border-blue-500 tabular-nums"
              />
            </div>
          </div>

          {/* Modify Entry Price */}
          <div>
            <input
              type="number"
              step="any"
              min={0}
              value={entryPrice}
              onChange={(e) => setEntryPrice(e.target.value)}
              className="w-full border-b border-[#2a354d] bg-transparent pb-1.5 text-sm font-medium text-slate-100 outline-none focus:border-blue-500 tabular-nums"
            />
            <span className="mt-1 block text-[10px] text-slate-500">
              {isFut ? "Modify Futures Entry Price" : "Modify Option Entry Price"}
            </span>
          </div>

          {/* Exit Price */}
          <div>
            <input
              type="number"
              step="any"
              min={0}
              value={exitPrice}
              onChange={(e) => setExitPrice(e.target.value)}
              className="w-full border-b border-[#2a354d] bg-transparent pb-1.5 text-sm font-medium text-amber-300 outline-none focus:border-amber-500 tabular-nums"
            />
            <div className="mt-1 flex items-center justify-between text-[10px]">
              <span className="text-slate-500">Exit Price (pre-filled with live LTP)</span>
              <span className={previewPnl >= 0 ? "text-emerald-400 font-semibold" : "text-red-400 font-semibold"}>
                P&amp;L: {previewPnl >= 0 ? "+" : ""}₹{previewPnl.toLocaleString("en-IN", { maximumFractionDigits: 0 })}
              </span>
            </div>
          </div>
        </div>

        <div className="mt-5 flex items-center justify-between border-t border-[#222b3e] pt-3">
          <div className="flex items-center gap-2">
            {leg.closed ? (
              <button
                onClick={() => {
                  onModify({
                    ...leg,
                    expiry,
                    action,
                    lots,
                    lot_size: lotSize,
                    entry_price: numericEntry,
                    closed: false,
                    exit_price: undefined,
                  });
                  onDismiss();
                }}
                className="rounded-md border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-[11px] font-semibold uppercase text-emerald-300 hover:bg-emerald-500/25 transition"
              >
                Reopen
              </button>
            ) : (
              <button
                onClick={() => {
                  onClosePosition(
                    { ...leg, expiry, action, lots, lot_size: lotSize, entry_price: numericEntry },
                    numericExit
                  );
                  onDismiss();
                }}
                className="rounded-md border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-[11px] font-semibold uppercase text-amber-300 hover:bg-amber-500/25 transition"
              >
                Exit Position
              </button>
            )}
            <button
              onClick={() => {
                onModify({
                  ...leg,
                  expiry,
                  action,
                  lots,
                  lot_size: lotSize,
                  entry_price: numericEntry,
                  exit_price: leg.closed ? numericExit : leg.exit_price,
                });
                onDismiss();
              }}
              className="rounded-md bg-blue-600 px-3 py-1.5 text-[11px] font-semibold uppercase text-white hover:bg-blue-500 transition"
            >
              Modify
            </button>
          </div>
          <button
            onClick={() => {
              onDelete(leg.id);
              onDismiss();
            }}
            className="rounded-md p-1.5 text-red-400 hover:bg-red-500/15 transition"
            title="Delete Position"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

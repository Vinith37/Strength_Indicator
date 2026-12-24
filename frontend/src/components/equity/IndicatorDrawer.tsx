"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { Eye, EyeOff, Plus, Save, Trash2, X } from "lucide-react";
import type { CustomIndicator } from "@/lib/types";
import type { BuiltInToggles, StageParams } from "./ChartCanvas";
import { api } from "@/lib/api";
import { useToast } from "@/components/common/ToastProvider";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => (
    <div className="flex h-48 items-center justify-center bg-[#0b0e14] text-xs text-slate-500">
      Loading editor...
    </div>
  ),
});

const TEMPLATE_CODE = `// Available arrays: open, high, low, close, volume
// Helpers: sma(arr, n), ema(arr, n), rsi(arr, n), stdev(arr, n), crossover(a, b), crossunder(a, b)
const period = params.period ?? 14;
return ema(close, period);`;

const EXAMPLE_TEMPLATES: { name: string; pane: "overlay" | "oscillator"; color: string; period: number; code: string }[] = [
  {
    name: "Donchian Mid",
    pane: "overlay",
    color: "#38bdf8",
    period: 20,
    code: `const n = params.period ?? 20;\nreturn close.map((_, i) => {\n  if (i < n - 1) return null;\n  let hi = -Infinity, lo = Infinity;\n  for (let j = i - n + 1; j <= i; j++) {\n    if (high[j] > hi) hi = high[j];\n    if (low[j] < lo) lo = low[j];\n  }\n  return (hi + lo) / 2;\n});`,
  },
  {
    name: "Hull-Style Fast MA",
    pane: "overlay",
    color: "#f43f5e",
    period: 20,
    code: `const n = params.period ?? 20;\nconst half = sma(close, Math.max(2, Math.round(n / 2)));\nconst full = sma(close, n);\nreturn half.map((v, i) => (v != null && full[i] != null ? 2 * v - full[i] : null));`,
  },
  {
    name: "RSI Smooth",
    pane: "oscillator",
    color: "#a855f7",
    period: 14,
    code: `const n = params.period ?? 14;\nconst r = rsi(close, n);\nreturn sma(r.map((v) => v ?? 50), 5);`,
  },
  {
    name: "BB Width %",
    pane: "oscillator",
    color: "#14b8a6",
    period: 20,
    code: `const n = params.period ?? 20;\nconst mid = sma(close, n);\nconst sd = stdev(close, n);\nreturn mid.map((m, i) => (m && sd[i] != null ? (4 * sd[i] / m) * 100 : null));`,
  },
];

interface Props {
  open: boolean;
  onClose: () => void;
  toggles: BuiltInToggles;
  setToggles: React.Dispatch<React.SetStateAction<BuiltInToggles>>;
  stageParams: StageParams;
  setStageParams: React.Dispatch<React.SetStateAction<StageParams>>;
  customIndicators: CustomIndicator[];
  setCustomIndicators: React.Dispatch<React.SetStateAction<CustomIndicator[]>>;
}

const PRESETS: { key: keyof BuiltInToggles; label: string; color: string; type: string }[] = [
  { key: "sma20", label: "SMA (20)", color: "#f59e0b", type: "Overlay" },
  { key: "sma50", label: "SMA (50)", color: "#a855f7", type: "Overlay" },
  { key: "ema9", label: "EMA (9)", color: "#38bdf8", type: "Overlay" },
  { key: "ema21", label: "EMA (21)", color: "#fb7185", type: "Overlay" },
  { key: "bollinger", label: "Bollinger Bands (20, 2)", color: "#94a3b8", type: "Overlay" },
  { key: "supertrend", label: "Supertrend (10, 3)", color: "#22d3ee", type: "Overlay" },
  { key: "vwap", label: "VWAP", color: "#eab308", type: "Overlay" },
  { key: "stageAnalysis", label: "Stage Analysis (Weinstein 150D)", color: "#43e025", type: "Overlay" },
  { key: "rsi14", label: "RSI (14)", color: "#a855f7", type: "Oscillator" },
  { key: "macd", label: "MACD (12, 26, 9)", color: "#3b82f6", type: "Oscillator" },
];

export function IndicatorDrawer({
  open,
  onClose,
  toggles,
  setToggles,
  stageParams,
  setStageParams,
  customIndicators,
  setCustomIndicators,
}: Props) {
  const { pushToast } = useToast();
  const [tab, setTab] = useState<"presets" | "custom">("presets");
  const [editingId, setEditingId] = useState<string | undefined>(undefined);
  const [name, setName] = useState("My Custom Indicator");
  const [paneType, setPaneType] = useState<"overlay" | "oscillator">("overlay");
  const [color, setColor] = useState("#22c55e");
  const [paramPeriod, setParamPeriod] = useState(14);
  const [code, setCode] = useState(TEMPLATE_CODE);
  const [saving, setSaving] = useState(false);

  if (!open) return null;

  const startNew = () => {
    setEditingId(undefined);
    setName("New Indicator");
    setPaneType("overlay");
    setColor("#22c55e");
    setParamPeriod(14);
    setCode(TEMPLATE_CODE);
  };

  const editExisting = (ci: CustomIndicator) => {
    setEditingId(ci.id);
    setName(ci.name);
    setPaneType(ci.pane_type);
    setColor(ci.color);
    setParamPeriod(Number(ci.params?.period ?? ci.params?.fast ?? 14));
    setCode(ci.code);
  };

  const handleSave = async () => {
    if (!name.trim() || !code.trim()) {
      pushToast("Indicator name and code are required.", "warning");
      return;
    }
    if (/^\s*(import|export)\b/m.test(code)) {
      pushToast(
        "Plain JS only: remove import/export statements. Use open, high, low, close, volume and helpers (sma, ema, rsi, stdev).",
        "warning"
      );
      return;
    }
    setSaving(true);
    try {
      const saved = await api.saveIndicator({
        id: editingId,
        name: name.trim(),
        pane_type: paneType,
        color,
        code,
        params: { period: paramPeriod },
        visible: true,
      });
      setCustomIndicators((prev) => {
        const exists = prev.some((x) => x.id === saved.id);
        return exists ? prev.map((x) => (x.id === saved.id ? saved : x)) : [saved, ...prev];
      });
      setEditingId(saved.id);
      pushToast(`Saved indicator "${saved.name}"`, "success");
    } catch {
      pushToast("Failed to save custom indicator", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleVisible = async (ci: CustomIndicator) => {
    const updated = { ...ci, visible: !ci.visible };
    setCustomIndicators((prev) => prev.map((x) => (x.id === ci.id ? updated : x)));
    try {
      await api.saveIndicator(updated);
    } catch {
      pushToast("Could not persist indicator visibility", "warning");
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteIndicator(id);
      setCustomIndicators((prev) => prev.filter((x) => x.id !== id));
      if (editingId === id) startNew();
      pushToast("Indicator deleted", "info");
    } catch {
      pushToast("Failed to delete indicator", "error");
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-xl flex-col border-l border-[#222b3e] bg-[#111622] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#222b3e] px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-100">Indicators &amp; Custom Builder</h2>
          <button onClick={onClose} className="rounded p-1 text-slate-400 hover:bg-[#1c2438] hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex gap-1 border-b border-[#222b3e] px-4 py-2">
          <button
            onClick={() => setTab("presets")}
            className={`rounded-md px-3 py-1 text-xs font-medium transition ${
              tab === "presets" ? "bg-blue-600 text-white" : "text-slate-400 hover:bg-[#1c2438] hover:text-slate-100"
            }`}
          >
            Built-in Presets
          </button>
          <button
            onClick={() => setTab("custom")}
            className={`rounded-md px-3 py-1 text-xs font-medium transition ${
              tab === "custom" ? "bg-blue-600 text-white" : "text-slate-400 hover:bg-[#1c2438] hover:text-slate-100"
            }`}
          >
            Custom Editor ({customIndicators.length})
          </button>
        </div>

        {tab === "presets" ? (
          <div className="flex-1 overflow-y-auto p-4 space-y-2">
            {PRESETS.map((p) => {
              const active = toggles[p.key];
              return (
                <div key={p.key} className="space-y-2">
                  <button
                    onClick={() => setToggles((prev) => ({ ...prev, [p.key]: !prev[p.key] }))}
                    className={`flex w-full items-center justify-between rounded-lg border px-3.5 py-2.5 text-left text-xs transition ${
                      active
                        ? "border-blue-500/40 bg-blue-500/10 text-slate-100"
                        : "border-[#222b3e] bg-[#161c2c] text-slate-400 hover:border-[#32405c] hover:text-slate-200"
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: p.color }} />
                      <span className="font-medium">{p.label}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-[#0b0e14] px-2 py-0.5 text-[10px] text-slate-400">{p.type}</span>
                      {active ? <Eye className="h-3.5 w-3.5 text-blue-400" /> : <EyeOff className="h-3.5 w-3.5" />}
                    </div>
                  </button>
                  {p.key === "stageAnalysis" && active && (
                    <div className="grid grid-cols-2 gap-3 rounded-lg border border-emerald-500/20 bg-[#0b0e14] p-3 text-xs tabular-nums">
                      <div>
                        <div className="flex justify-between mb-1 text-[11px]">
                          <span className="text-slate-400">MA Period</span>
                          <span className="font-semibold text-emerald-300">{stageParams.maPeriod}</span>
                        </div>
                        <input
                          type="range"
                          min={20}
                          max={250}
                          step={5}
                          value={stageParams.maPeriod}
                          onChange={(e) =>
                            setStageParams((s) => ({ ...s, maPeriod: Number(e.target.value) }))
                          }
                          className="w-full accent-emerald-400"
                        />
                      </div>
                      <div>
                        <div className="flex justify-between mb-1 text-[11px]">
                          <span className="text-slate-400">Flat Threshold</span>
                          <span className="font-semibold text-amber-300">{stageParams.flatThresholdPct.toFixed(2)}%</span>
                        </div>
                        <input
                          type="range"
                          min={0.05}
                          max={2.0}
                          step={0.05}
                          value={stageParams.flatThresholdPct}
                          onChange={(e) =>
                            setStageParams((s) => ({ ...s, flatThresholdPct: Number(e.target.value) }))
                          }
                          className="w-full accent-amber-400"
                        />
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="flex flex-1 flex-col overflow-y-auto p-4 gap-4">
            {/* Saved list */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Saved Scripts</span>
                <button
                  onClick={startNew}
                  className="flex items-center gap-1 rounded bg-[#1c2438] px-2 py-1 text-[11px] text-blue-300 hover:bg-[#25304a]"
                >
                  <Plus className="h-3 w-3" /> New
                </button>
              </div>
              {customIndicators.map((ci) => (
                <div
                  key={ci.id}
                  className={`flex items-center justify-between rounded-lg border px-3 py-2 text-xs ${
                    editingId === ci.id
                      ? "border-blue-500/40 bg-blue-500/10"
                      : "border-[#222b3e] bg-[#161c2c]"
                  }`}
                >
                  <button onClick={() => editExisting(ci)} className="flex flex-1 items-center gap-2 text-left">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: ci.color }} />
                    <span className="font-medium text-slate-200">{ci.name}</span>
                    <span className="rounded bg-[#0b0e14] px-1.5 py-0.5 text-[10px] text-slate-400">{ci.pane_type}</span>
                  </button>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => handleToggleVisible(ci)}
                      className="rounded p-1 text-slate-400 hover:text-white"
                      title={ci.visible ? "Hide" : "Show"}
                    >
                      {ci.visible ? <Eye className="h-3.5 w-3.5 text-emerald-400" /> : <EyeOff className="h-3.5 w-3.5" />}
                    </button>
                    <button
                      onClick={() => handleDelete(ci.id)}
                      className="rounded p-1 text-slate-400 hover:text-red-400"
                      title="Delete"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>

            {/* Quick-play examples */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] uppercase tracking-wider text-slate-500 mr-1">Examples:</span>
              {EXAMPLE_TEMPLATES.map((ex) => (
                <button
                  key={ex.name}
                  onClick={() => {
                    setEditingId(undefined);
                    setName(ex.name);
                    setPaneType(ex.pane);
                    setColor(ex.color);
                    setParamPeriod(ex.period);
                    setCode(ex.code);
                  }}
                  className="rounded border border-[#222b3e] bg-[#161c2c] px-2 py-0.5 text-[10px] text-slate-300 hover:border-blue-500/40 hover:text-blue-200"
                >
                  {ex.name}
                </button>
              ))}
            </div>

            {/* Editor form */}
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="col-span-2">
                <label className="mb-1 block text-[11px] text-slate-400">Indicator Name</label>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-slate-100 outline-none focus:border-blue-500"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Output Pane</label>
                <select
                  value={paneType}
                  onChange={(e) => setPaneType(e.target.value as "overlay" | "oscillator")}
                  className="w-full rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-slate-100 outline-none focus:border-blue-500"
                >
                  <option value="overlay">Overlay (Price Chart)</option>
                  <option value="oscillator">Oscillator (Sub-Pane)</option>
                </select>
              </div>
              <div className="flex gap-2">
                <div className="flex-1">
                  <label className="mb-1 block text-[11px] text-slate-400">Default Period</label>
                  <input
                    type="number"
                    min={1}
                    max={200}
                    value={paramPeriod}
                    onChange={(e) => setParamPeriod(Number(e.target.value) || 14)}
                    className="w-full rounded-md border border-[#222b3e] bg-[#0b0e14] px-2.5 py-1.5 text-slate-100 outline-none focus:border-blue-500 tabular-nums"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Color</label>
                  <input
                    type="color"
                    value={color}
                    onChange={(e) => setColor(e.target.value)}
                    className="h-[30px] w-10 cursor-pointer rounded border border-[#222b3e] bg-[#0b0e14]"
                  />
                </div>
              </div>
            </div>

            <div className="flex-1 min-h-[240px] overflow-hidden rounded-lg border border-[#222b3e]">
              <MonacoEditor
                height="240px"
                language="javascript"
                theme="vs-dark"
                value={code}
                onChange={(val) => setCode(val || "")}
                options={{
                  minimap: { enabled: false },
                  fontSize: 12,
                  lineNumbers: "on",
                  scrollBeyondLastLine: false,
                  wordWrap: "on",
                }}
              />
            </div>

            <button
              onClick={handleSave}
              disabled={saving}
              className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-60 transition"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? "Saving..." : editingId ? "Update & Plot Indicator" : "Save & Plot Indicator"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

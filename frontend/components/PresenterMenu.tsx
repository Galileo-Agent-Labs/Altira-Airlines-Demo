"use client";

import type { Scenario } from "@/lib/api";

type Props = {
  open: boolean;
  scenarios: Scenario[];
  scenarioId: string;
  showTraceLinks: boolean;
  lineInfo: string;
  onClose: () => void;
  onScenario: (id: string) => void;
  onToggleTraceLinks: () => void;
  onReset: () => void;
};

/** Rehearsal controls, toggled with Ctrl+Shift+P. Kept small and out of the way; close it before recording. */
export function PresenterMenu(p: Props) {
  if (!p.open) return null;
  return (
    <div className="fixed bottom-6 left-6 z-50 w-64 space-y-3 rounded-xl border border-navy-800 bg-navy-950/95 p-3.5 text-[13px] text-navy-100 shadow-2xl">
      <div className="flex items-center justify-between">
        <span className="font-semibold text-white">Presenter</span>
        <button onClick={p.onClose} className="text-[11px] text-navy-100/60 hover:text-white">
          Ctrl+Shift+P
        </button>
      </div>
      <select
        value={p.scenarioId}
        onChange={(e) => p.onScenario(e.target.value)}
        className="w-full rounded-md border border-navy-800 bg-navy-900 px-2 py-1.5 text-white"
      >
        {p.scenarios.map((s) => (
          <option key={s.id} value={s.id}>
            {s.label}
          </option>
        ))}
      </select>
      <div className="flex gap-2">
        <button onClick={p.onReset} className="flex-1 rounded-md border border-navy-700 py-1.5 font-semibold text-white">
          Reset chat
        </button>
        <label className="flex flex-1 items-center justify-center gap-2 rounded-md border border-navy-800 py-1.5">
          <input type="checkbox" checked={p.showTraceLinks} onChange={p.onToggleTraceLinks} className="h-3.5 w-3.5 accent-gold-500" />
          Traces
        </label>
      </div>
      <div className="flex items-center justify-between text-[11px] text-navy-100/60">
        <span>{p.lineInfo}</span>
        <a href="/presenter" target="altira-presenter" className="font-semibold text-gold-400 hover:text-gold-500">
          Presenter page
        </a>
      </div>
    </div>
  );
}

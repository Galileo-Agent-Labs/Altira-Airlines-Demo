"use client";

import { useCallback, useEffect, useState } from "react";

import {
  PRESENTER_CHANNEL,
  presenterReset,
  presenterState,
  type PresenterState,
  type PresenterTab,
  type ResetStep,
} from "@/lib/api";

type Check = { label: string; ok: boolean | null; detail: string };

function errorOf(v: unknown): string | null {
  return v && typeof v === "object" && "error" in v ? String((v as { error: string }).error) : null;
}

function checksOf(c: PresenterState["checks"]): Check[] {
  const out: Check[] = [];
  const g = c.guardrails;
  const gErr = errorOf(g);
  const all = Array.isArray(g) ? g : [];
  const on = all.filter((x) => x.enabled);
  out.push({
    label: "Guardrails",
    ok: gErr ? null : on.length === 0,
    detail:
      gErr ??
      (on.length
        ? `on: ${on.map((x) => x.name).join(", ")}`
        : `all off (${all.map((x) => x.name).join(", ") || "none attached"}), ready for Scene 9`),
  });
  const f = c.live_feedback;
  out.push({
    label: "Sam's Autotune correction",
    ok: errorOf(f) ? null : f === 0,
    detail: errorOf(f) ?? (f === 0 ? "not added yet" : `${f} added on camera`),
  });
  const r = c.ratings;
  const rated = r && !errorOf(r) ? Object.entries(r as Record<string, string[]>).filter(([, m]) => m.length) : [];
  out.push({
    label: "Elena and Sam ratings",
    ok: errorOf(r) ? null : rated.length === 0,
    detail: errorOf(r) ?? (rated.length ? `rated: ${rated.map(([w, m]) => `${w} by ${m.join(", ")}`).join("; ")}` : "both unrated"),
  });
  const e = c.evaluator;
  const ev = e && !errorOf(e) ? (e as { versions: number; staged: boolean }) : null;
  out.push({
    label: "Compensation Policy version",
    ok: errorOf(e) ? null : !!ev?.staged,
    detail: errorOf(e) ?? (ev?.staged ? "staged version" : `a newer version is live (${ev?.versions} versions)`),
  });
  const s = c.signal_evaluators;
  out.push({
    label: "Evaluators saved from the Signal",
    ok: errorOf(s) ? null : Array.isArray(s) && s.length === 0,
    detail: errorOf(s) ?? (Array.isArray(s) && s.length ? s.join(", ") : "none"),
  });
  return out;
}

function Dot({ ok }: { ok: boolean | null }) {
  const color = ok === null ? "bg-navy-700/40" : ok ? "bg-emerald-500" : "bg-gold-500";
  return <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${color}`} />;
}

export default function PresenterPage() {
  const [state, setState] = useState<PresenterState | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [steps, setSteps] = useState<ResetStep[] | null>(null);
  const [origin, setOrigin] = useState("");

  const load = useCallback(async (refresh = false) => {
    setLoading(true);
    setError("");
    try {
      setState(await presenterState(refresh));
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    document.title = "Presenter | Altira Assist demo";
    setOrigin(window.location.origin);
    load();
  }, [load]);

  const urlOf = (t: PresenterTab) => t.url.replace("{app}", origin);
  const ready = (state?.tabs ?? []).filter((t) => t.url);

  const openAll = () => {
    for (const t of ready) window.open(urlOf(t), `altira-${t.id}`);
  };

  const reset = async () => {
    if (!window.confirm("Reset the demo project to its staged state? This undoes the clicks from the last run.")) return;
    setResetting(true);
    setSteps(null);
    try {
      const out = await presenterReset();
      setSteps(out.steps);
      new BroadcastChannel(PRESENTER_CHANNEL).postMessage({ type: "reset" });
      await load(true);
    } catch (e) {
      setSteps([{ step: "Reset", ok: false, detail: String(e instanceof Error ? e.message : e) }]);
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-navy-50 text-navy-950">
      <aside className="flex w-[400px] shrink-0 flex-col border-r border-navy-100 bg-navy-950 text-navy-100">
        <div className="border-b border-navy-800 px-6 py-5">
          <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gold-400">Presenter</div>
          <div className="mt-1 text-lg font-semibold text-white">{state?.ids.project ?? "Altira Assist"}</div>
          <div className="text-[12px] text-navy-100/60">Splunk Agent Observability demo</div>
        </div>
        <div className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          <div className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-navy-100/50">
            Tabs, in scene order
          </div>
          {(state?.tabs ?? []).map((t) =>
            t.url ? (
              <a
                key={t.id}
                href={urlOf(t)}
                target={`altira-${t.id}`}
                className="flex items-start gap-3 rounded-lg px-3 py-2 hover:bg-navy-900"
              >
                <span className="mt-0.5 w-12 shrink-0 text-[11px] font-semibold text-gold-400">Sc {t.scenes}</span>
                <span className="text-[13px] leading-snug text-white">{t.label}</span>
              </a>
            ) : (
              <div key={t.id} className="flex items-start gap-3 rounded-lg px-3 py-2 opacity-50">
                <span className="mt-0.5 w-12 shrink-0 text-[11px] font-semibold">Sc {t.scenes}</span>
                <span className="text-[13px] leading-snug">
                  {t.label} <span className="italic">(link to come)</span>
                </span>
              </div>
            ),
          )}
          {!state && <div className="px-3 text-[13px] text-navy-100/60">{loading ? "Loading links…" : ""}</div>}
        </div>
        <div className="space-y-2 border-t border-navy-800 px-6 py-4">
          <button
            onClick={openAll}
            disabled={!ready.length}
            className="w-full rounded-lg bg-gold-500 py-2.5 text-sm font-semibold text-navy-950 disabled:opacity-40"
          >
            Open all {ready.length} tabs
          </button>
          <p className="text-[11px] leading-snug text-navy-100/50">
            The first time, the browser asks to allow pop-ups for this site. Allow them, then click again.
          </p>
        </div>
      </aside>

      <main className="flex-1 px-10 py-8">
        <div className="max-w-[760px] space-y-6">
          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">Demo project state</h2>
              <button
                onClick={() => load(true)}
                disabled={loading}
                className="rounded-md border border-navy-100 px-3 py-1.5 text-[13px] font-semibold text-navy-800 disabled:opacity-50"
              >
                {loading ? "Checking…" : "Check again"}
              </button>
            </div>
            {error && <p className="mt-3 text-[13px] text-red-700">{error}</p>}
            <ul className="mt-4 space-y-2.5">
              {(state ? checksOf(state.checks) : []).map((c) => (
                <li key={c.label} className="flex gap-3 text-[14px]">
                  <Dot ok={c.ok} />
                  <span className="w-60 shrink-0 font-medium">{c.label}</span>
                  <span className="text-navy-800">{c.detail}</span>
                </li>
              ))}
            </ul>
            {!state && loading && <p className="mt-3 text-[13px] text-navy-700">Reading the project (about 15 seconds)…</p>}
          </section>

          <section className="rounded-2xl bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold">Reset for a new demo</h2>
            <p className="mt-1 text-[14px] text-navy-800">
              Undoes what the presenter does on camera, so every link above keeps working: turns both guardrails off, discards
              an unsaved Autotune proposal, removes Sam&apos;s Autotune correction and the Elena and Sam ratings, puts
              Compensation Policy back on its staged version, deletes evaluators saved from the Goodwill Signal, and clears the
              chat in the app&apos;s tab. The staged chats, 9 corrections and 23 ratings stay. Ratings can only be cleared by
              the account that made them, so if someone else presented, they clear theirs in the console.
            </p>
            <button
              onClick={reset}
              disabled={resetting}
              className="mt-4 rounded-lg bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              {resetting ? "Resetting… (about 20 seconds)" : "Reset for a new demo"}
            </button>
            {steps && (
              <ul className="mt-4 space-y-2">
                {steps.map((s) => (
                  <li key={s.step} className="flex gap-3 text-[14px]">
                    <Dot ok={s.ok} />
                    <span className="w-60 shrink-0 font-medium">{s.step}</span>
                    <span className={s.ok ? "text-navy-800" : "text-red-700"}>{s.detail}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-[12px] text-navy-700">
              Chats logged during a demo stay in the project (traces can&apos;t be removed). The Trends tiles keep counting them.
            </p>
          </section>

          <section className="rounded-2xl border border-dashed border-navy-100 p-6">
            <h2 className="text-lg font-semibold text-navy-800">Set up a new demo project</h2>
            <p className="mt-1 text-[14px] text-navy-700">
              Coming next: stage a fresh project from here (evaluators, guardrail, Autotune corrections, annotation queue,
              views, dashboard). Until then, staging runs from the command line with scripts/stage_demo.py and takes about 40
              minutes.
            </p>
          </section>

          <p className="text-[12px] text-navy-700">
            In the app&apos;s tab, Ctrl+Shift+P opens the chat controls: scenario, Reset chat, trace links.
          </p>
        </div>
      </main>
    </div>
  );
}

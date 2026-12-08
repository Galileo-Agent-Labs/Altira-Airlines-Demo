"""Stage a project for recording in one run, with nothing left to do by hand, and time every step.

  .venv/bin/python scripts/stage_demo.py --project altira-demo

Steps: console setup (guardrail off) -> backend -> 400 backdated chats, the feedback chats and Jordan's hero
chat -> Signals scan -> Compensation Policy (the strict draft) created, enabled and run on previous logs ->
check the sessions the scenes open -> 9 Autotune corrections -> annotation queue and presenter sheet ->
table views -> dashboard. Evaluators are org-wide, so the project staged last is the only demo-ready one.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import httpx

from _common import ROOT, GalileoREST, ensure_log_stream, ensure_project, fail, ok, warn

import compensation_policy as cp

PY = str(ROOT / ".venv" / "bin" / "python")
SIGNALS_DONE = {"completed", "complete", "succeeded", "success", "done", "finished"}
SIGNALS_FAILED = {"failed", "error", "errored", "cancelled"}


class Stager:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.rest = GalileoREST()
        self.timings: list[tuple[str, float, str]] = []
        self.project_id: str | None = None
        self.log_stream_id: str | None = None
        self.scorer_id: str | None = None
        self.manifest = Path(args.manifest).resolve() if args.manifest else (
            ROOT / "runs" / f"traffic-{args.project}-{datetime.now():%Y%m%d-%H%M%S}.jsonl")
        self.env = {**os.environ, "GALILEO_PROJECT": args.project, "GALILEO_LOG_STREAM": args.stream,
                    "PYTHONUNBUFFERED": "1"}
        os.environ.update(GALILEO_PROJECT=args.project, GALILEO_LOG_STREAM=args.stream)

    def step(self, name: str, fn: Callable[[], str]) -> None:
        print(f"\n== {name}", flush=True)
        t0 = time.monotonic()
        try:
            note = fn() or ""
        except Exception as e:
            self.timings.append((name, time.monotonic() - t0, f"FAILED: {type(e).__name__}: {e}"))
            fail(f"{name}: {type(e).__name__}: {e}")
            raise
        self.timings.append((name, time.monotonic() - t0, note))
        ok(f"{name} ({_mins(time.monotonic() - t0)}){': ' + note if note else ''}")

    def script(self, *argv: str) -> None:
        subprocess.run([PY, *argv], cwd=ROOT, env=self.env, check=True)

    # -- steps ------------------------------------------------------------------------------------------------

    def remove_old_evaluator(self) -> str:
        return "deleted the previous one" if cp.delete(self.rest) else "none to delete"

    def setup(self) -> str:
        self.script("scripts/setup_console.py", "--project", self.args.project, "--stream", self.args.stream,
                    "--only", "metrics,annotation,guardrail", "--guardrail", "off")
        self.project_id, _ = ensure_project(self.args.project)
        _, self.log_stream_id, _ = ensure_log_stream(self.project_id, self.args.stream)
        if not (self.project_id and self.log_stream_id):
            raise RuntimeError("project or log stream missing after setup")
        self.env.update(GALILEO_PROJECT_ID=self.project_id, GALILEO_LOG_STREAM_ID=self.log_stream_id)
        os.environ.update(GALILEO_PROJECT_ID=self.project_id, GALILEO_LOG_STREAM_ID=self.log_stream_id)
        return f"project {self.project_id}"

    def traffic(self) -> str:
        url = f"http://localhost:{self.args.port}"
        log = (ROOT / "runs" / f"backend-{self.args.project}.log").open("w")
        backend = subprocess.Popen([str(ROOT / ".venv" / "bin" / "uvicorn"), "backend.app:app", "--port",
                                    str(self.args.port)], cwd=ROOT, env=self.env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(60):
                try:
                    if httpx.get(f"{url}/health", timeout=2).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(2)
            else:
                raise RuntimeError(f"backend didn't come up on {url}; see {log.name}")
            self.script("scripts/log_traffic.py", "--backend", url, "--n", str(self.args.n), "--backdate-days", "7",
                        "--signals-tail", "--feedback-last", "--hero-last", "--concurrency",
                        str(self.args.concurrency), "--manifest", str(self.manifest))
        finally:
            backend.terminate()
            backend.wait(timeout=60)
        rows = self.rows()
        errors = sum(1 for r in rows if r.get("error"))
        return f"{len(rows)} chats logged, {errors} with errors"

    def wait_for_ingestion(self) -> str:
        """Traces land a little after the chats close; wait until the count stops moving."""
        last, still = -1, 0
        for _ in range(40):
            n = len(cp.traces(self.rest, self.project_id, self.log_stream_id))
            still = still + 1 if n == last else 0
            if still >= 2:
                return f"{n} traces"
            last = n
            time.sleep(15)
        return f"{last} traces (still moving after 10 minutes)"

    def signals(self) -> str:
        base = f"/experimental/projects/{self.project_id}/log_streams/{self.log_stream_id}/logstream_insights"
        self.rest.request("POST", f"{base}/create_insights_job", json={})
        status = "queued"
        for _ in range(self.args.signals_timeout_min * 4):
            time.sleep(15)
            jobs = self.rest.request("GET", f"{base}/job_statuses")
            jobs = jobs if isinstance(jobs, list) else jobs.get("job_statuses") or jobs.get("records") or [jobs]
            status = str((jobs[0] if jobs else {}).get("status", "")).lower()
            if status in SIGNALS_DONE or status in SIGNALS_FAILED:
                break
        if status not in SIGNALS_DONE:
            raise RuntimeError(f"Signals scan ended as '{status}'")
        out = self.rest.request("GET", base)
        items = out if isinstance(out, list) else out.get("insights") or out.get("records") or []
        ranked = sorted(items, key=lambda i: -(i["insight"].get("priority") or 0))
        for i in ranked:
            ins = i["insight"]
            print(f"   priority {ins.get('priority')}: {ins['title']} ({len(ins.get('all_occurrences', []))} sessions)")
        top = ranked[0]["insight"]["title"] if ranked else "none"
        return f"{len(items)} signals, top: {top}"

    def evaluator(self) -> str:
        self.scorer_id = cp.recreate(self.rest)
        self.script("scripts/setup_console.py", "--project", self.args.project, "--stream", self.args.stream,
                    "--only", "metrics")
        total = cp.run_on_previous_logs(self.rest, self.project_id, self.log_stream_id, self.scorer_id)
        done, still, last = 0, 0, -1
        for _ in range(80):
            time.sleep(15)
            done, total = cp.scored(self.rest, self.project_id, self.log_stream_id, self.scorer_id)
            print(f"   scored {done}/{total}", flush=True)
            still = still + 1 if done == last else 0
            if done >= total or still >= 8:
                break
            last = done
        if done < total:
            warn(f"{total - done} traces weren't scored")
        return f"{self.scorer_id}, scored {done}/{total} traces"

    def check(self) -> str:
        """The sessions Scenes 5 to 8 open must have a Compensation Policy Fail."""
        by_session: dict[str, list[dict[str, Any]]] = {}
        for t in cp.traces(self.rest, self.project_id, self.log_stream_id):
            by_session.setdefault(t.get("session_id"), []).append(t)
        from backend import scenarios

        bad = []
        for sid in (scenarios.hero()["id"], "fb-weather-live", "fb-mech-live"):
            row = next((r for r in reversed(self.rows()) if r["scenario_id"] == sid), None)
            verdicts = [cp.verdict(t, self.scorer_id) for t in by_session.get((row or {}).get("session_id"), [])]
            fails = verdicts.count(False)
            print(f"   {sid}: outcome {(row or {}).get('outcome')}, {fails} failing trace(s)")
            if not row or not fails or (row.get("expect_ok") is False):
                bad.append(sid)
        if bad:
            warn(f"Not as the scenes need: {bad}")
        return "all as the scenes need" if not bad else f"CHECK {', '.join(bad)}"

    def autotune(self) -> str:
        cp.clear_corrections(self.rest, self.scorer_id)
        picked = cp.seed_corrections(self.rest, self.project_id, self.log_stream_id, self.scorer_id, self.rows(), n=9)
        for p in picked:
            print(f"   {p['scenario_id']} ({p['booking']}): {p['reason']}")
        if len(picked) < 9:
            warn(f"only {len(picked)} wrongly failed valid chats to correct")
        return f"{len(picked)} corrections queued"

    def annotations(self) -> str:
        self.script("scripts/annotate.py", "--manifest", str(self.manifest))
        return "queue 'Compensation review', presenter sheet in runs/presenter-sheet.md"

    def views(self) -> str:
        ids = cp.ensure_views(self.rest, self.project_id, self.log_stream_id, self.scorer_id)
        return f"default hides Compensation Policy, '{cp.REVIEW_VIEW}' shows it ({ids['review']})"

    def dashboard(self) -> str:
        self.script("scripts/setup_console.py", "--project", self.args.project, "--stream", self.args.stream,
                    "--only", "dashboard", "--rebuild-dashboard")
        return "Customer recovery, with the Compensation Policy tile"

    # -- helpers ----------------------------------------------------------------------------------------------

    def resume(self) -> None:
        """Pick up the ids a skipped setup and evaluator step would have set."""
        from _common import scorer_ids_by_name

        self.project_id, _ = ensure_project(self.args.project)
        _, self.log_stream_id, _ = ensure_log_stream(self.project_id, self.args.stream)
        self.scorer_id = scorer_ids_by_name([cp.NAME]).get(cp.NAME)
        for env in (self.env, os.environ):
            env.update(GALILEO_PROJECT_ID=self.project_id, GALILEO_LOG_STREAM_ID=self.log_stream_id)

    def rows(self) -> list[dict[str, Any]]:
        if not self.manifest.exists():
            return []
        return [json.loads(line) for line in self.manifest.read_text().splitlines() if line.strip()]

    def report(self, t0: float) -> Path:
        lines = [f"# Staging {self.args.project} ({datetime.now():%Y-%m-%d %H:%M})", "",
                 "| Step | Time | Result |", "| --- | --- | --- |"]
        lines += [f"| {name} | {_mins(secs)} | {note} |" for name, secs, note in self.timings]
        lines += [f"| **Total** | **{_mins(time.monotonic() - t0)}** | |", ""]
        if self.project_id:
            lines.append(f"Project id {self.project_id}, log stream id {self.log_stream_id}, "
                         f"Compensation Policy {self.scorer_id}. Manifest {self.manifest.relative_to(ROOT)}.")
        path = ROOT / "runs" / f"stage-{self.args.project}.md"
        path.write_text("\n".join(lines) + "\n")
        print("\n" + "\n".join(lines))
        return path


def _mins(secs: float) -> str:
    return f"{int(secs // 60)}m {int(secs % 60):02d}s"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="a new project name; the stream is created in it")
    ap.add_argument("--stream", default="production")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--port", type=int, default=8001, help="staging backend port (keep 8000 for the demo app)")
    ap.add_argument("--signals-timeout-min", type=int, default=40)
    ap.add_argument("--from", dest="start", type=int, default=1,
                    help="resume at this step number (1-11) after a failure; pass --manifest from the first run")
    ap.add_argument("--manifest", help="traffic manifest to reuse when resuming")
    args = ap.parse_args()

    s = Stager(args)
    t0 = time.monotonic()
    steps = [
        ("Remove the old Compensation Policy", s.remove_old_evaluator),
        ("Console setup", s.setup),
        ("Log traffic", s.traffic),
        ("Wait for traces to land", s.wait_for_ingestion),
        ("Signals scan", s.signals),
        ("Compensation Policy: create, enable, run on previous logs", s.evaluator),
        ("Check the sessions the scenes open", s.check),
        ("Autotune corrections", s.autotune),
        ("Annotation queue and presenter sheet", s.annotations),
        ("Table views", s.views),
        ("Dashboard", s.dashboard),
    ]
    try:
        if args.start > 1:
            s.resume()
        for name, fn in steps[args.start - 1:]:
            s.step(name, fn)
    except Exception:  # noqa: BLE001
        s.report(t0)
        return 1
    print(f"\nReport: {s.report(t0).relative_to(ROOT)}")
    warn("The Slack alert isn't staged (no SLACK_WEBHOOK_URL).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

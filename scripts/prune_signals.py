"""Remove Signals from a log stream, keeping the ones you name.

Signals can only be deleted for a whole stream, so this saves every Signal to
runs/signals-backup-<project>-<time>.json, deletes them all, and uploads back the
ones to keep. Restore a backup with --restore <file>.

    .venv/bin/python scripts/prune_signals.py --project "Altira Assist" \
        --keep-title "Goodwill Credits Violate Policy" --keep-after 2026-12-08 --dry-run
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import ROOT, GalileoREST, ensure_log_stream, ensure_project, fail, ok, warn  # noqa: E402


def signals_path(project_id: str, log_stream_id: str) -> str:
    return f"/experimental/projects/{project_id}/log_streams/{log_stream_id}/logstream_insights"


def list_signals(rest: GalileoREST, project_id: str, log_stream_id: str) -> list[dict]:
    out = rest.request("GET", signals_path(project_id, log_stream_id)) or {}
    return out if isinstance(out, list) else out.get("insights") or []


def replace_signals(rest: GalileoREST, project_id: str, log_stream_id: str, keep: list[dict]) -> None:
    path = signals_path(project_id, log_stream_id)
    rest.request("DELETE", path)
    if keep:
        rest.request("PUT", path, json={"insights": keep})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--stream", default="production")
    ap.add_argument("--keep-title", action="append", default=[], help="keep Signals with this exact title (repeatable)")
    ap.add_argument("--keep-after", help="keep Signals created on or after this UTC date, YYYY-MM-DD")
    ap.add_argument("--restore", help="upload this backup file back, replacing the stream's Signals")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    project_id, _ = ensure_project(args.project, dry_run=True)
    _, log_stream_id, _ = ensure_log_stream(project_id, args.stream, dry_run=True)
    if not (project_id and log_stream_id):
        fail(f"no project/stream {args.project}/{args.stream}")
        return 1
    rest = GalileoREST()

    if args.restore:
        keep = json.loads(Path(args.restore).read_text())
        if not args.dry_run:
            replace_signals(rest, project_id, log_stream_id, keep)
        ok(f"restored {len(keep)} Signals from {args.restore}")
        return 0

    current = list_signals(rest, project_id, log_stream_id)
    keep = [
        s for s in current
        if s["insight"]["title"] in args.keep_title
        or (args.keep_after and (s.get("created_at") or "") >= args.keep_after)
    ]
    for s in sorted(current, key=lambda s: -(s["insight"].get("priority") or 0)):
        mark = "keep  " if s in keep else "delete"
        print(f"  {mark} {s.get('created_at', '')[:16]}  p{s['insight'].get('priority')}  {s['insight']['title']}")
    if not keep:
        warn("nothing matched the keep rules; refusing to delete every Signal")
        return 1
    if args.dry_run:
        ok(f"dry run: would keep {len(keep)} of {len(current)}")
        return 0

    backup = ROOT / "runs" / f"signals-backup-{args.project.replace(' ', '-')}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    backup.parent.mkdir(exist_ok=True)
    backup.write_text(json.dumps(current, indent=1))
    ok(f"backup: {backup.relative_to(ROOT)}")

    replace_signals(rest, project_id, log_stream_id, keep)
    after = {s["insight"]["title"] for s in list_signals(rest, project_id, log_stream_id)}
    missing = {s["insight"]["title"] for s in keep} - after
    if missing:
        fail(f"these did not come back: {sorted(missing)}; run --restore {backup.relative_to(ROOT)}")
        return 1
    ok(f"kept {len(keep)} of {len(current)} Signals")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Public "benchmark running" feed for the /netcode/ page: is the bench running, how far, and when it will be done.

  live-status.py [--results DIR] [--dry]

Reads the status feeds of the running sets (matrix.sh -> status.py: <results>/sets/*/status.json, one per bench
instance) and writes https://therealunreal.net/live/netbench.json (web server: /srv/therealunreal/live/, served by the
site's Caddy under /live/, see ut2004-server public-web/deploy/Caddyfile):

  {"schema": 1, "running": true, "updated": "...Z", "batch": "<id>", "started": "...Z", "eta": "...Z" | null,
   "runs_done": 120, "runs_total": 208, "benches": 4}

Counts and times only: no labels, netcodes or set names, so an admin-only netcode never shows here. A batch = every
bench instance's part of one job (its done parts keep counting until the last one ends; "batch" = a hash of it). ETA = the bench
instance that finishes last: its runs left x its mean run time so far (wall clock per run, set-up included; secs + 75 s
before its first run is done), minus the time the current run has been going. A set whose feed was not updated for
two runs' wall clock (at least STALE: a crashed matrix.sh) and test sets (NB_NO_FEED) are not counted. Runs every minute from ut-netbench-live.timer; pushes only when
something changed or every HEARTBEAT seconds (the page treats a feed older than 15 min as unknown)."""
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

RESULTS = Path.home() / "netbench-results"
STATE = Path.home() / ".local/state/ut-netbench/live.json"
HOST = "web"
REMOTE = "/srv/therealunreal/live/netbench.json"
STALE = 20 * 60          # a running set's feed is rewritten at every run start/end (runs take ~4-5 min)
HEARTBEAT = 5 * 60
SETUP = 75               # wall-clock seconds a run needs beyond its game seconds (map load, clients, upload)


def ts(s: str | None) -> float | None:
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() if s else None
    except ValueError:
        return None


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def batch_key(st: dict) -> str:
    """One batch = the parts of one ut-admin job (scenario name + rev, every bench instance); a manual matrix.sh
    session without a scenario is its own batch."""
    sc = st.get("scenario") or {}
    return f"{sc.get('name')}@{sc.get('rev')}" if sc.get("name") else f"set:{st.get('set_id')}"


def stale_after(st: dict) -> float:
    """A running set's feed is rewritten at every run start and end: allow two runs' wall clock."""
    secs = max((int(r.get("secs") or 0) for r in st.get("runs") or []), default=0)
    return max(STALE, 2 * (secs + SETUP))


def batch_sets(results: Path, now: float) -> list[dict]:
    """The sets of every batch that still has a running set, also its parts that are already done (so progress and
    the batch's start stay put when the first bench instance finishes). Sets written with NB_NO_FEED (local test
    sets, status.py no_feed) never count."""
    sets = []
    for f in sorted((results / "sets").glob("*/status.json")):
        try:
            st = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if not st.get("no_feed") and (ts(st.get("started")) or 0) > now - 3 * 86400:
            sets.append(st)
    fresh = lambda st: (ts(st.get("updated")) or 0) >= now - stale_after(st)
    live = {batch_key(st) for st in sets if st.get("state") == "running" and fresh(st)}
    return [st for st in sets if batch_key(st) in live and (st.get("state") != "running" or fresh(st))]


def summary(sets: list[dict], now: float) -> dict:
    if not sets:
        return {"schema": 1, "running": False}
    done = total = 0
    started, ends = [], []
    for st in sets:
        runs = st.get("runs") or []
        if st.get("state") != "running":   # a finished part of the batch: progress and start only
            total += len(runs)
            done += sum(1 for r in runs if r.get("state") in ("done", "failed", "skipped"))
            if ts(st.get("started")):
                started.append(ts(st.get("started")))
            continue
        total += len(runs)
        fin = [r for r in runs if r.get("state") in ("done", "failed", "skipped")]
        done += len(fin)
        t0 = ts(st.get("started"))
        if t0:
            started.append(t0)
        cur = next((r for r in runs if r.get("state") == "running"), None)
        cur_t = (ts(cur.get("started")) if cur else None) or now   # the current run started here
        left = sum(1 for r in runs if r.get("state") in (None, "pending", "running"))
        secs = max((int(r.get("secs") or 0) for r in runs), default=0)
        if fin and t0 and cur_t > t0:
            per = max(60.0, (cur_t - t0) / len(fin))   # wall clock per finished run, set-up included
        elif secs:
            per = float(secs + SETUP)
        else:
            continue
        ends.append(now + max(0.0, left * per - (now - cur_t)))
    # batch: an opaque id (scenario names can name an admin-only netcode), stable for the whole batch
    batch = hashlib.sha256("|".join(sorted({batch_key(st) for st in sets})).encode()).hexdigest()[:12]
    return {"schema": 1, "running": True, "batch": batch, "started": iso(min(started)) if started else None,
            "eta": iso(max(ends)) if ends else None, "runs_done": done, "runs_total": total, "benches": len(sets)}


def push(data: str) -> None:
    cmd = f"mkdir -p {Path(REMOTE).parent} && cat > {REMOTE}.tmp && chmod 644 {REMOTE}.tmp && mv {REMOTE}.tmp {REMOTE}"
    subprocess.run(["ssh", "-o", "ConnectTimeout=10", "-o", "BatchMode=yes", HOST, cmd], input=data.encode(),
                   check=True, timeout=30, stdout=subprocess.DEVNULL)


def main(argv: list[str]) -> int:
    results, dry = RESULTS, "--dry" in argv
    if "--results" in argv:
        results = Path(argv[argv.index("--results") + 1])
    now = time.time()
    cur = summary(batch_sets(results, now), now)
    try:
        prev = json.loads(STATE.read_text())
    except (OSError, ValueError):
        prev = {}
    if dry:
        print(json.dumps({**cur, "updated": iso(now)}, indent=1))
        return 0
    # push when a count or the state changed; else idle: never again, running: every HEARTBEAT (keeps the feed fresh
    # and the ETA current; it moves a little with every run)
    core = lambda d: {k: v for k, v in d.items() if k not in ("updated", "eta")}
    if prev and core(cur) == core(prev):
        if not cur["running"] or now - (ts(prev.get("updated")) or 0) < HEARTBEAT:
            return 0
    data = {**cur, "updated": iso(now)}
    try:
        push(json.dumps(data) + "\n")
    except Exception as e:   # the web server is down: try again next minute
        print(f"live-status: push failed: {e}", file=sys.stderr)
        return 1
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(data))
    print(f"live-status: {'running' if cur['running'] else 'idle'}"
          + (f", {cur['runs_done']}/{cur['runs_total']}, eta {cur['eta']}" if cur["running"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

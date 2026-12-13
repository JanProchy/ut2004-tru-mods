#!/usr/bin/env python3
"""Public "benchmark running" feed for the /netcode/ page: is the bench running, how far, and when it will be done.

  live-status.py [--results DIR] [--dry]

Reads the status feeds of the running sets (matrix.sh -> status.py: <results>/sets/*/status.json, one per bench
instance) and writes https://therealunreal.net/live/netbench.json (web server: /srv/therealunreal/live/, served by the
site's Caddy under /live/, see ut2004-server public-web/deploy/Caddyfile):

  {"schema": 1, "running": true, "updated": "...Z", "started": "...Z", "eta": "...Z" | null,
   "runs_done": 120, "runs_total": 208, "benches": 4}

Counts and times only: no labels, netcodes or set names, so an admin-only netcode never shows here. ETA = the bench
instance that finishes last: its runs left x its mean run time so far (wall clock per run, set-up included; secs + 75 s
before its first run is done), minus the time the current run has been going. A set whose feed was not updated for
STALE seconds (a crashed matrix.sh) is not counted. Runs every minute from ut-netbench-live.timer; pushes only when
something changed or every HEARTBEAT seconds (the page treats a feed older than 15 min as unknown)."""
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


def running_sets(results: Path, now: float) -> list[dict]:
    out = []
    for f in sorted((results / "sets").glob("*/status.json")):
        try:
            st = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if st.get("state") != "running" or (ts(st.get("updated")) or 0) < now - STALE:
            continue
        out.append(st)
    return out


def summary(sets: list[dict], now: float) -> dict:
    if not sets:
        return {"schema": 1, "running": False}
    done = total = 0
    started, ends = [], []
    for st in sets:
        runs = st.get("runs") or []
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
    return {"schema": 1, "running": True, "started": iso(min(started)) if started else None,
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
    cur = summary(running_sets(results, now), now)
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

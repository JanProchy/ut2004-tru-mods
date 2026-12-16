#!/usr/bin/env python3
"""Lift study: status.json of one bench instance's queue (sets/lift-iN/status.json in $LIFT_OUT), in the matrix
format the stream feed reads, so the stream shows which run is on. Reads $PLAN and the queue's log
(queue-instN.log, lines written by lift-queue.sh). A run is "failed" when run.sh exited non-zero or left no
result.json; when the queue ends (its "queue end" line), runs never started are "skipped" and the set is done.
Errors go to stderr (lift-study.sh sends them to status-instN.log)."""
import datetime, json, os, sys, time

I = int(sys.argv[1])
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.expanduser(os.environ.get("LIFT_OUT", "~/netbench-reviews/lift-" + time.strftime("%Y%m%d"))))
PLAN = os.path.abspath(os.path.expanduser(os.environ.get("PLAN", os.path.join(HERE, "lift-plan.txt"))))
OUT = f"{R}/sets/lift-i{I}/status.json"
LOG = f"{R}/queue-inst{I}.log"


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def epoch(line):
    """The ISO time (with its offset) at the start of a queue log line."""
    return datetime.datetime.fromisoformat(line.split(" ", 1)[0]).timestamp()


def plan_rows():
    rows = []
    for n, line in enumerate(open(PLAN), 1):
        line = line.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        f = line.split("|")
        if len(f) != 6 or not f[0].strip().isdigit():
            raise SystemExit(f"{PLAN}:{n}: not instance|label|mode|pu|aim|netem: {line!r}")
        if int(f[0]) == I:
            rows.append(f)
    return rows


def result(d):
    try:
        x = json.load(open(os.path.join(d, "result.json")))
        return {"shots": x.get("shots"), "hits": x.get("hits"), "unreg_pct": x.get("unreg_pct"),
                "head_lost_pct": x.get("head_lost_pct"), "false_hit_pct": x.get("ghost_pct")}
    except (OSError, ValueError, AttributeError) as e:
        print(f"lift-status {I}: no result in {d}: {e}", file=sys.stderr, flush=True)
        return None


def runs_now(rows, log):
    ended = any(l.endswith(" queue end") for l in log)
    runs = []
    for _i, label, mode, pu, aim, netem in rows:
        r = dict(label=label, mode=mode, aim=aim, netem=netem, package=pu, move="", target="bot", tick=90, weapon="lg",
                 secs=300, state="skipped" if ended else "queued")
        # a label can run again: only its last start counts
        starts = [k for k, l in enumerate(log) if f" start {label} dir=" in l]
        if starts:
            k = starts[-1]
            r["started"] = iso(epoch(log[k]))
            done = [l for l in log[k:] if f" done {label} rc=" in l]
            if done:
                rc = done[0].split(" rc=", 1)[1].split()[0]
                d = done[0].split(" dir=", 1)[1]
                res = result(d) if rc == "0" else None
                r["state"] = "done" if res else "failed"
                if res:
                    r["result"] = res
            else:
                r["state"] = "failed" if ended else "running"
        runs.append(r)
    return runs, ended


def main():
    rows = plan_rows()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    while True:
        try:
            log = open(LOG).read().splitlines() if os.path.exists(LOG) else []
            runs, ended = runs_now(rows, log)
            state = "done" if ended or (runs and all(r["state"] in ("done", "failed") for r in runs)) else "running"
            tmp = f"{OUT}.{os.getpid()}.tmp"
            with open(tmp, "w") as f:
                json.dump(dict(schema=1, set_id=f"lift-i{I}", bench_instance=I, state=state, updated=iso(time.time()),
                               runs=runs), f)
            os.replace(tmp, OUT)
            if state == "done":
                return
        except (OSError, ValueError, IndexError) as e:
            print(f"lift-status {I}: {e}", file=sys.stderr, flush=True)
        time.sleep(10)


if __name__ == "__main__":
    main()

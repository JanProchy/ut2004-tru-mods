#!/usr/bin/env python3
"""Writes a matrix-style status.json for one lift-study queue, so the stream feed (--results) can follow it."""
import glob, json, os, sys, time
I = int(sys.argv[1]); R = os.path.expanduser(os.environ.get("LIFT_OUT", "~/netbench-reviews/lift-20261216"))
out = f"{R}/sets/lift-i{I}/status.json"; os.makedirs(os.path.dirname(out), exist_ok=True)
def iso(t): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
while True:
    rows = [l.rstrip("\n").split("|") for l in open(os.path.expanduser(os.environ.get("PLAN", os.path.join(os.path.dirname(os.path.abspath(__file__)), "lift-plan.txt")))) if not l.startswith("#")]
    rows = [r for r in rows if int(r[0]) == I]
    log = open(f"{R}/queue-inst{I}.log").read().splitlines() if os.path.exists(f"{R}/queue-inst{I}.log") else []
    runs = []
    for _i, label, mode, pu, aim, netem in rows:
        # a label can run again (the stock reruns): only the lines from its last start count
        idx = [k for k, l in enumerate(log) if l.endswith(" start " + label)]
        st = [log[idx[-1]]] if idx else []
        dn = [l for l in log[idx[-1]:] if (" done " + label + " ") in l] if idx else []
        r = dict(label=label, mode=mode, aim=aim, netem=netem, package=pu, move="", target="bot", tick=90, weapon="lg", secs=300,
                 state="done" if dn else "running" if st else "queued")
        if st:
            r["started"] = iso(time.mktime(time.strptime(st[0][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone)
        if dn:
            d = sorted(glob.glob(f"{R}/*-{label}/result.json"))
            if d:
                x = json.load(open(d[-1]))
                r["result"] = {"shots": x.get("shots"), "hits": x.get("hits"), "unreg_pct": x.get("unreg_pct"),
                               "head_lost_pct": x.get("head_lost_pct"), "false_hit_pct": x.get("ghost_pct")}
        runs.append(r)
    state = "done" if runs and all(r["state"] == "done" for r in runs) else "running"
    tmp = out + ".tmp"
    json.dump(dict(schema=1, set_id=f"lift-i{I}", bench_instance=I, state=state, updated=iso(time.time()), runs=runs), open(tmp, "w"))
    os.replace(tmp, out)
    if state == "done":
        break
    time.sleep(10)

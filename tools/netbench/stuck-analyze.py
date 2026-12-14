#!/usr/bin/env python3
"""Stuck-fire test (bench Aim=tap, TRUNetBench_sf1+): summarises runs.

A server shot is "stuck" when the client's button had been up for 0.45 s (NBSTUCK), unless a press reached the server
within 0.25 s after it: the press report and the weapon's start travel on different channels, so jitter can reorder them.
The plain cross-check is extra server shots: server shots (NBSSHOT) minus the client's own shots (NBCTSHOT).

Usage: stuck-analyze.py <run dir> [...]
"""
import re
import sys
from pathlib import Path

KV = re.compile(r"(\w+)=(-?[\d.]+)")


def kv(line):
    return {k: float(v) for k, v in KV.findall(line)}


def run(d):
    d = Path(d)
    info = (d / "run.txt").read_text() if (d / "run.txt").exists() else ""
    srv = (d / "server.log").read_text(errors="replace").splitlines() if (d / "server.log").exists() else []
    cli = (d / "client.log").read_text(errors="replace").splitlines() if (d / "client.log").exists() else []
    shots = [kv(l) for l in srv if "NBSSHOT" in l]
    taps = [kv(l) for l in srv if "NBTAPS" in l]
    downs = [t["t"] for t in taps if t.get("down") == 1]
    stuck = [kv(l) for l in srv if "NBSTUCK " in l]
    real = [s for s in stuck if not any(0 <= p - s["t"] <= 0.25 for p in downs)]
    states = [kv(l) for l in srv if "NBSTUCKSTATE" in l and "on=0" in l]
    long_states = [s for s in states if s.get("dur", 0) >= 300]
    stopfix = [l for l in srv if "TRUNET stopfix" in l]
    deaths = sum(1 for l in srv if "NBDEATH" in l)
    gaps = [l for l in srv if "NBTAPGAP" in l]
    cshots = sum(1 for l in cli if "NBCTSHOT" in l)
    pings = [kv(l).get("ping") for l in srv if "NBSTAT" in l]
    pings = [p for p in pings if p]
    # an incomplete run must not read as a clean one
    problems = [w for w, bad in (("no run.txt", not info), ("no server.log", not srv), ("no client.log", not cli),
                                 ("no NBSTAT (bench package without the stuck-fire aims?)", not any("NBSTAT" in l for l in srv)),
                                 ("no presses", not downs), ("no client shots", not cshots)) if bad]
    m = re.search(r"label=(\S+)", info)
    pu = re.search(r"pu=(\S+)", info)
    # runs of real stuck shots: consecutive real NBSTUCK with no press between them
    runs, cur, last = [], 0, None
    for s in real:
        if last is not None and not any(last["t"] < p < s["t"] for p in downs):
            cur += 1
        else:
            if cur:
                runs.append(cur)
            cur = 1
        last = s
    if cur:
        runs.append(cur)
    return {
        "label": m.group(1) if m else d.name, "pu": pu.group(1) if pu else "?",
        "ping": round(sum(pings) / len(pings)) if pings else -1,
        "presses": len(downs), "sshots": len(shots), "cshots": cshots, "extra": len(shots) - cshots,
        "stuck": len(real), "reordered": len(stuck) - len(real), "runs": runs,
        "states300": len(long_states), "maxstate": max((s.get("dur", 0) for s in states), default=0),
        "stopfix": len(stopfix), "tapgaps": len(gaps), "deaths": deaths, "problems": problems,
    }


def main():
    rows = [run(d) for d in sys.argv[1:]]
    hdr = "label pu ping presses sshots cshots extra stuck reordered runs states300 maxstate_ms stopfix tapgaps deaths"
    print(hdr)
    for r in rows:
        if r["problems"]:
            print(r["label"], "INCOMPLETE:", "; ".join(r["problems"]))
            continue
        print(r["label"], r["pu"], r["ping"], r["presses"], r["sshots"], r["cshots"], r["extra"], r["stuck"], r["reordered"],
              ",".join(map(str, r["runs"])) or "-", r["states300"], int(r["maxstate"]), r["stopfix"], r["tapgaps"], r["deaths"])
    return 1 if any(r["problems"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())

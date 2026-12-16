#!/usr/bin/env python3
"""Lift study (TRUNetBench t25 aims lift-body, lift-head, lift-miss): per-netcode results split by the target's state.

Usage: python3 -I lift-analyze.py <results dir> [--label PREFIX] [--md out.md]
Reads every run dir whose run.txt has aim=lift-*. Pairs client and server shots as wmetrics.miss_gap_shots does and
reports, per netcode x network x aim:
  lift-body / lift-head  unregistered hits (client saw a body hit / headshot, server registered none / no headshot)
  lift-miss              ghost hits (client aimed 2-130 uu above the head and its trace missed, server hit), by gap bin
each split by the target's state at the server shot: on the lift and the lift moving, on the lift and still, airborne."""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wmetrics as W  # noqa: E402

BINS = ((2, 10), (10, 30), (30, 60), (60, 131))


def state(s, top):
    if s.get("onlift") == "1":
        # a based pawn has no own vertical speed; the lift is moving while it is between its end keys: 0 and the top,
        # the highest lift height seen in the run (424 uu on DM-Rankin)
        lz = W.f(s.get("lz"), 0)
        return "lift-moving" if 5 < lz < top - 5 else "lift-still"
    return "air"


def run_shots(d):
    srv = W.read(d / "server.log", W.SERVER_TAGS)
    cli = W.read(d / "client.log", W.CLIENT_TAGS)
    cshots = [s for s in cli["NBSHOT"] if s.get("mode", "0") == "0"]
    sshots = [s for s in srv["NBSSHOT"] if s.get("mode") == "0"]
    pairs, _r, _w = W.align([W.f(s["t"]) for s in cshots], [W.f(s["t"]) for s in sshots])
    sshot_t = {int(s["n"]): W.f(s["t"]) for s in sshots}
    top = max((W.f(s.get("lz"), 0) for s in sshots if s.get("onlift") == "1"), default=0)
    dmg = [e for e in srv["NBDMG"] if e.get("who") == "t" and e.get("by") == "1" and W.eff_dmg(e) >= 50]
    reg = defaultdict(list)
    for e, n in zip(dmg, W.attribute(dmg, sshot_t, {}, False)):
        if n is not None:
            reg[n].append(e)
    out = []
    for i, j in pairs:
        c, s = cshots[i], sshots[j]
        hits = reg.get(int(s["n"]), [])
        out.append({"cbody": c.get("body") == "1", "chead": c.get("head") == "1", "miss": c.get("miss") == "1",
                    "p": W.f(c.get("p"), -1), "gap": W.f(c.get("gap"), 0), "st": state(s, top),
                    "hit": bool(hits), "hhead": any(e.get("head") == "1" for e in hits)})
    return out, len(cshots)


def pct(k, n):
    if not n:
        return "n/a"
    lo, hi = W.wilson(k, n) if hasattr(W, "wilson") else (None, None)
    ci = f" [{100*lo:.1f}-{100*hi:.1f}]" if lo is not None else ""
    return f"{100*k/n:.1f} % ({k}/{n}){ci}"


def main():
    root = Path(sys.argv[1]).expanduser()
    md = sys.argv[sys.argv.index("--md") + 1] if "--md" in sys.argv else None
    prefix = sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else ""
    rows = []
    for rt in sorted(root.glob("*/run.txt")):
        info = dict(kv.split("=", 1) for kv in rt.read_text().split() if "=" in kv)
        if not info.get("aim", "").startswith("lift-") or not info.get("label", "").startswith(prefix):
            continue
        if not (rt.parent / "server.log").exists():
            continue
        shots, ncli = run_shots(rt.parent)
        rows.append((info["label"], info["aim"], shots, ncli))
    lines = []
    for label, aim, shots, ncli in rows:
        lines.append(f"## {label}  ({aim}, client shots {ncli}, paired {len(shots)})")
        for st in ("lift-moving", "lift-still", "air", "all"):
            sub = [s for s in shots if st == "all" or s["st"] == st]
            if aim == "lift-body":
                pop = [s for s in sub if s["cbody"] or s["chead"]]
                lines.append(f"  {st:12s} unreg {pct(sum(not s['hit'] for s in pop), len(pop))}")
            elif aim == "lift-head":
                pop = [s for s in sub if s["chead"]]
                lines.append(f"  {st:12s} lost headshots {pct(sum(not s['hhead'] for s in pop), len(pop))}, "
                             f"no hit at all {pct(sum(not s['hit'] for s in pop), len(pop))}")
            else:
                pop = [s for s in sub if s["miss"] and 0 <= s["p"] <= 0.01]
                lines.append(f"  {st:12s} ghost {pct(sum(s['hit'] for s in pop), len(pop))}, ghost headshots "
                             f"{sum(s['hhead'] for s in pop)}")
                if st == "all":
                    for lo, hi in BINS:
                        b = [s for s in pop if lo <= s["gap"] < hi]
                        lines.append(f"      gap {lo:3d}-{hi-1:3d} uu: ghost {pct(sum(s['hit'] for s in b), len(b))}")
    text = "\n".join(lines)
    print(text)
    if md:
        Path(md).write_text(text + "\n")


if __name__ == "__main__":
    main()

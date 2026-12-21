#!/usr/bin/env python3
"""Lightning Gun headshot tolerance: what honest shooters gain from it and what a lying client gains.

Reads finished std2 run directories (server.log with "TRUNET shot" lines, client.log with NBSHOT lines) and
replays candidate headshot rules on the logged shots. No new runs. See README.md for the rule and the fields.

  python3 -I analyze.py <results dir> [--prefix trunet19-] [--lie-prefix tustru-] [--csv curve.csv]

Honest rows: the newest valid run per label of --prefix. Lie rows: every lie-head-jit run of --prefix on a bench
of t22 or later (repeats of one row, all of them count), plus those of each --lie-prefix (other netcodes with the
same headshot rule and telemetry, to make the lie bins larger).
"""
import argparse
import collections
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import wmetrics as W  # noqa: E402

KV = re.compile(r"(\w+)=(\S+)")
R = 9.0                     # Pawn.HeadRadius * HeadScale of the bench target (stock xPawn)
GROUND_NOW, AIR_NOW = 1.45 * R, 1.90 * R
HEAD_Z_GROUND = 35.0        # server head centre above the pawn centre in the idle pose (fitted, see fit_head_z)
GAPS = ("12", "18", "24", "32", "42")
HONEST = re.compile(r"(lag|net|in)-head-")


def telemetry(path):
    out = []
    with open(path, encoding="latin-1", errors="replace") as fh:
        for line in fh:
            i = line.find("TRUNET shot ")
            if i >= 0:
                out.append(dict(KV.findall(line[i:])))
    return out


def newest(root, prefix):
    """label -> newest valid run directory (result.json, DM-NetBench, 240 s)."""
    best = {}
    for d in sorted(root.iterdir()):
        m = re.match(r"\d+-\d+-(.*)", d.name)
        if not m or not m.group(1).startswith(prefix) or not (d / "result.json").exists():
            continue
        run = (d / "run.txt").read_text(errors="replace")
        if "map=DM-NetBench" in run and "secs=240" in run:
            best[m.group(1)] = d
    return best


def lie_runs(root, prefixes):
    out = []
    for d in sorted(root.iterdir()):
        m = re.match(r"\d+-\d+-(.*)", d.name)
        if not m or not any(m.group(1) == p + "lie-head-jit" for p in prefixes) or not (d / "server.log").exists():
            continue
        b = re.search(r"pb=\S*_t(\d+)", (d / "run.txt").read_text(errors="replace"))
        if b and int(b.group(1)) >= 22:
            out.append(d)
    return out


def load(d):
    """One dict per server shot: telemetry + the damage event of the same tick + the paired client shot."""
    tel = telemetry(d / "server.log")
    cli = W.read(d / "client.log", ("NBSHOT",))["NBSHOT"]
    dmg = {}
    for e in W.read(d / "server.log", ("NBDMG",))["NBDMG"]:
        if e.get("who") == "t" and e.get("by") == "1" and float(e.get("odmg", 0)) >= 50:
            dmg.setdefault(e["t"], e)
    pairs, _, _ = W.align([float(s["t"]) for s in cli], [float(s["t"]) for s in tel])
    client_of = {j: i for i, j in pairs}
    shots = []
    for j, s in enumerate(tel):
        c = cli[client_of[j]] if j in client_of else {}
        e = dmg.get(s["t"])
        shots.append({
            "run": d.name, "belh": s["belh"] == "1", "unreg": s["res"] == "UNREG", "head": s["head"] == "1",
            "hd": int(s["hd"]), "hfix": int(s["hfix"]), "fix": int(s["fix"]), "air": s["vph"] == "2",
            "vv": int(s["vv"]), "pdt": int(s["pdt"]), "gap": c.get("gap"), "cph": c.get("ph"),
            # height of the hit point above the rewound pawn centre; +0.5: the log truncates
            "z": (int(e["hz"]) + 0.5) if e else None,
        })
    return shots


def kind(s):
    if s["head"] and s["hd"] < 0:
        return "stock"          # Pawn.IsHeadShot said yes, no tolerance involved
    if s["head"] and s["hfix"] == 0:
        return "tol"            # inside the tolerance at the rewind time of the shot
    if s["head"]:
        return "search"         # inside the tolerance at another moment of the time search
    return "rej"


# ---------------------------------------------------------------- rules: shot -> counts as a headshot

def plain(ground, air):
    """Distance only. Exact for integer limits (the log truncates hd). A shot found by the time search with a
    larger logged distance might still be found at a later sample, so losses are upper bounds."""
    def rule(s):
        if kind(s) == "stock":
            return True
        if s["hd"] < 0:
            return False
        return s["hd"] < (air if s["air"] else ground)
    return rule


def drop_rule(drop, ground=None, air=None, rise=None):
    """Walking victim: a tolerance headshot needs the beam less than `drop` uu below the server's head centre (and
    less than `rise` uu above it, if given). Optional other distance limits (uu) as in plain()."""
    def rule(s):
        if kind(s) == "stock":
            return True
        if ground is not None and s["hd"] >= 0:
            ok = s["hd"] < (air if s["air"] else ground)
        else:
            ok = s["head"]
        if not ok or s["air"] or s["z"] is None:
            return ok
        dz = s["z"] - HEAD_Z_GROUND
        return dz > -drop and (rise is None or dz < rise)
    return rule


def today(s):
    return s["head"]


def speed_gate(v0):
    """Today's rule, but a walking victim slower than v0 gets no tolerance."""
    return lambda s: s["head"] and (kind(s) == "stock" or s["air"] or s["vv"] >= v0)


def ping_scaled(base, per100):
    """Ground limit base + per100 * rewind/100 ms (capped at today's), air as today."""
    def rule(s):
        if kind(s) == "stock" or s["air"] or s["hd"] < 0:
            return s["head"]
        return s["hd"] < min(GROUND_NOW, base + per100 * s["pdt"] / 100.0)
    return rule


def no_search(s):
    """Today's rule without the time search of the head."""
    return s["head"] and kind(s) != "search"


def search_agrees(s):
    """Tolerance only when the body needed no time search either (fix = 0)."""
    return s["head"] and (kind(s) == "stock" or s["fix"] == 0)


# ---------------------------------------------------------------- report

def pct(k, n):
    return "   n/a" if not n else f"{100.0 * k / n:5.1f}%"


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (100 * (c - h) / (1 + z * z / n), 100 * (c + h) / (1 + z * z / n))


def fit_head_z(honest):
    """The stock check accepts a walking victim's hit within R of the head centre, so the logged hit heights of
    stock headshots span head_z - R .. head_z + R."""
    zs = sorted(s["z"] for s in honest if kind(s) == "stock" and not s["air"] and s["z"] is not None)
    lo, hi = zs[0] - 0.5, zs[-1] + 0.5
    return lo, hi, (lo + hi) / 2.0


def evaluate(rule, honest, lie):
    kept = sum(1 for s in honest if rule(s))
    row = {"kept": kept}
    for g in GAPS:
        b = [s for s in lie if s["gap"] == g]
        row[g] = (sum(1 for s in b if rule(s)), len(b))
    row["lie"] = (sum(1 for s in lie if rule(s)), len(lie))
    return row


def line(name, row, base, n):
    lost = base - row["kept"]
    bins = "  ".join(f"{row[g][0]:3d}/{row[g][1]:<3d}{pct(*row[g])}" for g in GAPS)
    return (f"{name:34s} {pct(row['kept'], n)}  {lost:5d} {pct(lost, base)}   {bins}   "
            f"{row['lie'][0]:3d}/{row['lie'][1]} {pct(*row['lie'])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", type=Path)
    ap.add_argument("--prefix", default="trunet19-")
    ap.add_argument("--lie-prefix", action="append", default=[])
    ap.add_argument("--csv", type=Path)
    a = ap.parse_args()

    runs = newest(a.results, a.prefix)
    honest_runs = {k: v for k, v in runs.items() if HONEST.search(k)}
    lie_dirs = lie_runs(a.results, [a.prefix] + a.lie_prefix)
    silent = [k for k in runs if "sniper-head" in k]

    raw = [s for d in honest_runs.values() for s in load(d)]
    honest = [s for s in raw if s["belh"] and not s["unreg"]]
    lie_raw = [s for d in lie_dirs for s in load(d)]
    lie = [s for s in lie_raw if s["gap"] in GAPS]
    n = len(honest)

    print(f"honest rows: {len(honest_runs)} runs, {len(raw)} server shots, {sum(s['belh'] for s in raw)} with a "
          f"client headshot claim, {sum(s['belh'] and s['unreg'] for s in raw)} of them not registered at all")
    print(f"  judged here: {n} registered shots the client saw as headshots")
    print(f"lie rows: {len(lie_dirs)} runs ({', '.join(d.name for d in lie_dirs)}), {len(lie_raw)} server shots, "
          f"{len(lie)} paired with a client shot and its gap")
    if silent:
        print(f"no per-shot telemetry (Classic Sniper has no TRUNET line): {', '.join(sorted(silent))}")

    print("\n1. How honest headshots are accepted today")
    for air, name in ((False, "victim on the ground"), (True, "victim in the air (PHYS_Falling)")):
        part = [s for s in honest if s["air"] == air]
        c = collections.Counter(kind(s) for s in part)
        print(f"  {name:34s} n={len(part):5d}  stock {pct(c['stock'], len(part))}  tolerance {pct(c['tol'], len(part))}"
              f"  time search {pct(c['search'], len(part))}  body only {pct(c['rej'], len(part))}")
    c = collections.Counter(kind(s) for s in honest)
    print(f"  {'all':34s} n={n:5d}  stock {pct(c['stock'], n)}  tolerance {pct(c['tol'], n)}"
          f"  time search {pct(c['search'], n)}  body only {pct(c['rej'], n)}")
    base = c["stock"] + c["tol"] + c["search"]

    lo, hi, mid = fit_head_z(honest)
    print(f"\n2. Server head height on a walking victim: stock headshots hit {lo:.0f}..{hi:.0f} uu above the pawn centre,"
          f" centre {mid:.1f} (used: {HEAD_Z_GROUND})")

    head = ("rule                               honest     lost vs today   fake headshots accepted by gap "
            "(12, 18, 24, 32, 42 uu)                                  all gaps")
    out = []

    def table(title, rules):
        print(f"\n{title}\n{head}")
        for name, rule in rules:
            row = evaluate(rule, honest, lie)
            out.append((name, row))
            print(line(name, row, base, n))

    table("3. Today", [("today (ground 1.45 R, air 1.90 R)", today)])
    table("4. Plain distance, ground and air together (limit in head radii, R = 9 uu)",
          [(f"ground {g / R:.2f} R ({g} uu), air {x / R:.2f} R", plain(g, x))
           for g, x in ((9, 9), (10, 11), (11, 13), (12, 15), (13, 17), (15, 19), (17, 21), (19, 24), (22, 27))])
    table("5. Plain distance, ground limit only (air 17 uu = 1.89 R, as today)",
          [(f"ground {g} uu ({g / R:.2f} R)", plain(g, 17)) for g in range(9, 19)])
    table("6. Plain distance, air limit only (ground 13 uu = 1.44 R, as today)",
          [(f"air {x} uu ({x / R:.2f} R)", plain(13, x)) for x in range(9, 23, 2)])
    table("7. Walking victim, limit below the server's head centre (today's distances otherwise)",
          [(f"walking: less than {d} uu below head", drop_rule(d)) for d in (4, 6, 8, 9, 10, 11, 12, 13)]
          + [("walking: within 9 uu above+below (*)", drop_rule(9, rise=9))])
    print("  (*) = the TUS option bLimitGroundHeadHeight=True")
    table("8. Limit below the head together with a wider ground distance",
          [(f"below {d} uu, ground {g} uu, air 17 uu", drop_rule(d, g, 17))
           for g in (13, 15, 17) for d in (8, 9, 10)])
    table("9. Other rules (today's distances plus one condition)",
          [("walking: tolerance only >= 100 uu/s", speed_gate(100)),
           ("walking: tolerance only >= 300 uu/s", speed_gate(300)),
           ("ground 9 uu + 4 uu per 100 ms", ping_scaled(9, 4)),
           ("ground 11 uu + 2 uu per 100 ms", ping_scaled(11, 2)),
           ("no head time search", no_search),
           ("tolerance only if body fix = 0", search_agrees)])

    print("\n10. Lie rows by victim state (today's rule)")
    for air, name in ((False, "ground"), (True, "air")):
        for g in GAPS:
            b = [s for s in lie if s["gap"] == g and s["air"] == air]
            k = sum(1 for s in b if s["head"])
            ci = wilson(k, len(b))
            print(f"  {name:6s} gap {g}: {k:3d}/{len(b):<3d} {pct(k, len(b))}  (95% CI {ci[0]:.0f}-{ci[1]:.0f}%)")

    print("\n10b. Each lie run alone (the page shows the newest): today -> GroundHeadDrop 1.0 (walking: 9 uu below)")
    for d in lie_dirs:
        rows = [s for s in load(d) if s["gap"] in GAPS]
        k0 = sum(1 for s in rows if today(s))
        k1 = sum(1 for s in rows if drop_rule(9)(s))
        print(f"  {d.name}: {k0}/{len(rows)} {pct(k0, len(rows))} -> {k1}/{len(rows)} {pct(k1, len(rows))}")

    print("\n11. Height of the beam on walking victims, tolerance-dependent headshots only (uu above pawn centre)")
    for name, rows in (("honest", honest), ("lie 12 uu", [s for s in lie if s["gap"] == "12"])):
        h = collections.Counter(int(s["z"]) for s in rows
                                if kind(s) in ("tol", "search") and not s["air"] and s["z"] is not None)
        print(f"  {name:10s} " + " ".join(f"{z}:{k}" for z, k in sorted(h.items())))

    if a.csv:
        with open(a.csv, "w") as fh:
            fh.write("rule,honest_n,honest_head_today,honest_head,honest_lost_pct_of_today,"
                     + ",".join(f"fake_{g}_k,fake_{g}_n" for g in GAPS) + ",fake_all_k,fake_all_n\n")
            for name, row in out:
                fh.write(f"\"{name}\",{n},{base},{row['kept']},{100.0 * (base - row['kept']) / base:.2f},"
                         + ",".join(f"{row[g][0]},{row[g][1]}" for g in GAPS)
                         + f",{row['lie'][0]},{row['lie'][1]}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

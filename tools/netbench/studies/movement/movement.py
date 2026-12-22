#!/usr/bin/env python3
"""Movement, smoothness and knockback of every netcode in a set of NetBench results.

Reads run directories (run.txt + result.json), takes the newest run per netcode and suite row
(map DM-NetBench, 240 s) and pools:
  - lag-duel-*, lag-wall-*, lag-move-*: position snaps per minute of the other player (smooth),
    of the own player (smooth_self) and jumps in the own view (duel.view), by link and maneuver
  - weapon rows: every kb.* metric (knockback delivery)
Counts are pooled as sum(events) / sum(time), rates as sum(k) / sum(n), never as a mean of rows.

  python3 -I movement.py <results dir> [--rows] [--netcodes a,b]
"""
import glob, json, math, os, re, sys
from collections import defaultdict

ORDER = ["trunet19", "tustru", "stock", "ws", "utc51", "utc20", "utc18b", "ncp", "hexed", "miahexed",
         "tushex", "tamlegacy", "tamsoftmax", "tamclamp", "tamclampultra"]
LINKS = ["0", "jit", "bad", "100", "150"]
MANEUVERS = ["run", "strafe", "jump", "double jump", "dodge", "dodge jump", "wall dodge", "wall dodge jump"]


def newest(root, mapname="DM-NetBench", secs="240"):
    """{netcode: {row: dir}}; directory names start with a timestamp, so the last one wins."""
    out = defaultdict(dict)
    for d in sorted(glob.glob(os.path.join(root, "*"))):
        try:
            rt = open(os.path.join(d, "run.txt")).read()
        except OSError:
            continue
        m = re.search(r"label=(\S+)", rt)
        if not m or f"map={mapname}" not in rt or f"secs={secs} " not in rt:
            continue
        if not os.path.exists(os.path.join(d, "result.json")):
            continue
        net, row = m.group(1).split("-", 1)
        out[net][row] = d
    return out


def load(d):
    with open(os.path.join(d, "result.json")) as f:
        return json.load(f)


def wilson(k, n):
    if not n:
        return (None, None)
    z = 1.96
    p = k / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    d = 1 + z * z / n
    return (100 * (c - h) / d, 100 * (c + h) / d)


def poisson_ci(k, mins):
    """95 % range of a count per minute (normal approximation on sqrt scale)."""
    if not mins:
        return (None, None)
    lo = max(0.0, math.sqrt(k) - 0.98) ** 2
    hi = (math.sqrt(k) + 0.98) ** 2
    return (lo / mins, hi / mins)


def link_of(row):
    return row.split("-")[2]


class Pool:
    def __init__(self):
        self.k = 0.0
        self.t = 0.0
        self.runs = 0

    def add(self, k, t):
        if k is None or not t:
            return
        self.k += k
        self.t += t
        self.runs += 1

    def per_min(self):
        return 60 * self.k / self.t if self.t else None

    def ci(self):
        return poisson_ci(self.k, self.t / 60)


def fmt(v, nd=1):
    return "   -  " if v is None else f"{v:6.{nd}f}"


def movement(runs, nets, show_rows):
    kinds = [("duel", "lag-duel-"), ("wall", "lag-wall-"), ("move", "lag-move-")]
    print("## Snaps per minute (position jumps >= 10 UU). other = the enemy as this client sees him,")
    print("## own = corrections of the own player, view = jumps of the aim in the own view (duel rows only)")
    for kind, prefix in kinds:
        print(f"\n# {kind} rows")
        print(f"{'netcode':14s} runs  other [95 % range]      own   view  | other by link " + " ".join(f"{l:>6s}" for l in LINKS)
              + " | own by link " + " ".join(f"{l:>6s}" for l in LINKS))
        table = []
        for net in nets:
            tot, own, view = Pool(), Pool(), Pool()
            bl, blo = defaultdict(Pool), defaultdict(Pool)
            for row, d in sorted(runs.get(net, {}).items()):
                if not row.startswith(prefix):
                    continue
                j = load(d)
                s, ss, dv = j.get("smooth") or {}, j.get("smooth_self") or {}, (j.get("duel") or {}).get("view") or {}
                tot.add(s.get("snaps"), s.get("secs"))
                own.add(ss.get("snaps"), ss.get("secs"))
                view.add(dv.get("snaps"), dv.get("secs"))
                bl[link_of(row)].add(s.get("snaps"), s.get("secs"))
                blo[link_of(row)].add(ss.get("snaps"), ss.get("secs"))
                if show_rows:
                    print(f"   {net:12s} {row:20s} other={fmt(s.get('snaps_min'))} own={fmt(ss.get('snaps_min'))} "
                          f"view={fmt(dv.get('snaps_min'))} p95uu={s.get('p95_uu')} max={s.get('max_uu')} "
                          f"tp={s.get('teleports')} ping={j.get('ping_ms')}")
            if not tot.runs:
                continue
            lo, hi = tot.ci()
            table.append((tot.per_min(), net))
            print(f"{net:14s} {tot.runs:4d} {fmt(tot.per_min())} [{fmt(lo)},{fmt(hi)}] {fmt(own.per_min())} {fmt(view.per_min())}  |               "
                  + " ".join(fmt(bl[l].per_min()) for l in LINKS) + " |             " + " ".join(fmt(blo[l].per_min()) for l in LINKS))
        rank = [n for _, n in sorted(table)]
        print("order, smoothest first:", " ".join(rank))

    print("\n## Duel rows by maneuver: other-player snaps per minute of that maneuver (pooled over the 14 runs)")
    print(f"{'netcode':14s} " + " ".join(f"{m[:11]:>11s}" for m in MANEUVERS[:6]) + "   | own: " + " ".join(f"{m[:11]:>11s}" for m in MANEUVERS[:6]))
    for net in nets:
        pm, po = defaultdict(Pool), defaultdict(Pool)
        for row, d in runs.get(net, {}).items():
            if not row.startswith("lag-duel-"):
                continue
            j = load(d)
            for src, dst in ((j.get("smooth") or {}, pm), (j.get("smooth_self") or {}, po)):
                for m, v in (src.get("by_maneuver") or {}).items():
                    dst[m].add(v.get("snaps"), v.get("secs"))
        if pm:
            print(f"{net:14s} " + " ".join(f"{fmt(pm[m].per_min()):>11s}" for m in MANEUVERS[:6]) + "   |      "
                  + " ".join(f"{fmt(po[m].per_min()):>11s}" for m in MANEUVERS[:6]))

    print("\n## Wall rows by maneuver (other-player snaps per minute)")
    for net in nets:
        pm = defaultdict(Pool)
        for row, d in runs.get(net, {}).items():
            if not row.startswith("lag-wall-"):
                continue
            for m, v in ((load(d).get("smooth") or {}).get("by_maneuver") or {}).items():
                pm[m].add(v.get("snaps"), v.get("secs"))
        if pm:
            print(f"{net:14s} " + " ".join(f"{m}={fmt(pm[m].per_min()).strip()}" for m in MANEUVERS if pm[m].runs))


T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 11: 2.20, 12: 2.18,
       13: 2.16, 14: 2.14, 15: 2.13, 16: 2.12, 17: 2.11, 18: 2.10, 19: 2.09, 20: 2.09, 21: 2.08, 22: 2.07, 23: 2.07,
       24: 2.06, 25: 2.06, 26: 2.06, 27: 2.05, 28: 2.05, 29: 2.05, 30: 2.04}


def paired(runs, nets, ref, key):
    """Row by row difference to ref (other netcode minus ref), mean and 95 % t interval over the rows.
    The same row has the same seeds and link for every netcode, and a run varies far more than its
    count statistics say, so only this comparison tells a real difference from noise."""
    def val(d):
        j = load(d)
        for k in key:
            j = (j or {}).get(k)
        return j
    print(f"\n## Paired by row against {ref}: {'.'.join(key)} of the other netcode minus {ref}'s (duel, wall and move rows)")
    print(f"{'netcode':14s} rows  mean diff  95 % interval     rows where {ref} is smoother")
    base = {r: val(d) for r, d in runs.get(ref, {}).items() if re.match(r"lag-(duel|wall|move)-", r)}
    for net in nets:
        if net == ref:
            continue
        ds = []
        for r, d in runs.get(net, {}).items():
            if base.get(r) is None or not re.match(r"lag-(duel|wall|move)-", r):
                continue
            v = val(d)
            if v is not None:
                ds.append(v - base[r])
        n = len(ds)
        if n < 3:
            continue
        mean = sum(ds) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in ds) / (n - 1))
        h = T95.get(n - 1, 1.96) * sd / math.sqrt(n)
        mark = "" if abs(mean) <= h else "  <- outside noise"
        print(f"{net:14s} {n:4d}  {mean:+8.2f}   [{mean - h:+6.2f}, {mean + h:+6.2f}]   {sum(1 for x in ds if x > 0):2d} of {n}{mark}")


def knockback(runs, nets, show_rows):
    """kb.* of every weapon row. Rates pool k/n, per-minute counts pool n/mins, medians are listed per row."""
    rate = defaultdict(lambda: defaultdict(lambda: [0, 0]))      # metric -> net -> [k, n]
    count = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))   # metric -> net -> [n, mins]
    med = defaultdict(lambda: defaultdict(list))                 # metric -> net -> [(row, v)]
    perrow = defaultdict(lambda: defaultdict(dict))              # metric -> row -> net -> text
    for net in nets:
        for row, d in runs.get(net, {}).items():
            if not row.startswith("w-"):
                continue
            ms = ((load(d).get("w") or {}).get("metrics")) or {}
            for name, m in ms.items():
                if not name.startswith("kb.") or m.get("v") is None:
                    continue
                if m.get("unit") == "%" and m.get("n"):
                    k = m.get("k")
                    if k is None:
                        k = round(m["v"] * m["n"] / 100)
                    rate[name][net][0] += k
                    rate[name][net][1] += m["n"]
                    perrow[name][row][net] = f"{k}/{m['n']}"
                elif m.get("unit") == "/min" and m.get("mins"):
                    count[name][net][0] += m["n"]
                    count[name][net][1] += m["mins"]
                    perrow[name][row][net] = f"{m['v']:.0f}"
                else:
                    med[name][net].append((row, m["v"]))
                    perrow[name][row][net] = f"{m['v']:g}"
    print("\n## Knockback (weapon rows). Rates: events / cases pooled over all rows that have the metric")
    for name in sorted(rate):
        print(f"\n# {name}")
        for net in nets:
            k, n = rate[name].get(net, (0, 0))
            if n:
                lo, hi = wilson(k, n)
                print(f"{net:14s} {k:5d}/{n:<5d} {100 * k / n:5.1f} % [{lo:4.1f}, {hi:4.1f}]")
    for name in sorted(count):
        print(f"\n# {name} (pooled count per minute)")
        for net in nets:
            n, mins = count[name].get(net, (0, 0))
            if mins:
                lo, hi = poisson_ci(n, mins)
                print(f"{net:14s} {n:5d} in {mins:5.1f} min  {n / mins:6.1f} /min [{lo:5.1f}, {hi:5.1f}]")
    for name in sorted(med):
        print(f"\n# {name} (per row value: median of rows, min..max, rows)")
        for net in nets:
            vs = sorted(v for _, v in med[name].get(net, []))
            if vs:
                print(f"{net:14s} {vs[len(vs) // 2]:8.1f}  {vs[0]:g}..{vs[-1]:g}  rows={len(vs)}")
    if show_rows:
        for name in sorted(perrow):
            print(f"\n# rows of {name}")
            for row in sorted(perrow[name]):
                print(f"  {row:26s} " + "  ".join(f"{n}={perrow[name][row][n]}" for n in nets if n in perrow[name][row]))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    runs = newest(args[0])
    nets = [n for n in ORDER if n in runs] + sorted(n for n in runs if n not in ORDER)
    for a in sys.argv[1:]:
        if a.startswith("--netcodes="):
            nets = a.split("=", 1)[1].split(",")
    show_rows = "--rows" in sys.argv
    print("runs used: " + " ".join(f"{n}={len(runs[n])}" for n in nets))
    movement(runs, nets, show_rows)
    for ref in ("trunet19", "tustru"):
        if ref in runs:
            paired(runs, nets, ref, ("smooth", "snaps_min"))
            paired(runs, nets, ref, ("smooth_self", "snaps_min"))
    knockback(runs, nets, show_rows)


if __name__ == "__main__":
    main()

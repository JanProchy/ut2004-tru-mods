#!/usr/bin/env python3
"""TRUnet v15 in UTComp (label trunet19-) against the TUS port (tustru-) over the std2 suite, from the run directories.

    python3 -I study.py [--results DIR] [--summaries DIR] [section ...]

Sections: runs metrics telemetry client weapons push host minigun detect (default: all). Read-only, stdlib only.
"""
import argparse
import glob
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats as S   # noqa: E402

A_NAME, B_NAME = "v15", "tus"
SIDES = (("trunet19", "TRUUTComp_v19"), ("tustru", "TAMv45_Alpha.ReTAM__tustru"))
ALPHA = 0.05


# ---------------------------------------------------------------- loading

def newest(root, prefix, pu):
    """label -> newest run directory of this netcode with a result, on DM-NetBench, 240 s."""
    out = {}
    for d in sorted(glob.glob(os.path.join(root, f"202612*-{prefix}-*"))):
        try:
            rt = open(os.path.join(d, "run.txt")).read()
        except OSError:
            continue
        if f"pu={pu} " not in rt or "map=DM-NetBench" not in rt or "secs=240" not in rt:
            continue
        if not os.path.exists(os.path.join(d, "result.json")):
            continue
        out[os.path.basename(d).split(f"-{prefix}-", 1)[1]] = d
    return out


KV = re.compile(r"(\w+)=(\S*)")


def lines(d, name, tag):
    """key=value rows of one log tag."""
    out = []
    try:
        fh = open(os.path.join(d, name), encoding="latin-1", errors="replace")
    except OSError:
        return out
    with fh:
        for ln in fh:
            i = ln.find(tag + " ")
            if i < 0:
                continue
            out.append(dict(KV.findall(ln[i + len(tag):])))
    return out


def num(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def family(label):
    """Row without its seed or connection number."""
    return re.sub(r"-(s|d)\d+$", "", label)


def group(label):
    for pat, g in ((r"^lag-body", "lag-body"), (r"^lag-head", "lag-head"), (r"^lag-miss", "lag-miss"),
                   (r"^lag-(duel|wall)", "lag-duel/wall"), (r"^lag-move", "lag-move"), (r"^w-", "weapons"),
                   (r"^lie-", "lie"), (r"^(in|net)-", "network")):
        if re.search(pat, label):
            return g
    return "other"


class Data:
    def __init__(self, root):
        self.root = root
        self.A = newest(root, *SIDES[0])
        self.B = newest(root, *SIDES[1])
        self.rows = sorted(set(self.A) & set(self.B))
        self._json = {}

    def result(self, side, row):
        key = (side, row)
        if key not in self._json:
            d = (self.A, self.B)[side][row]
            self._json[key] = json.load(open(os.path.join(d, "result.json")))
        return self._json[key]

    def dir(self, side, row):
        return (self.A, self.B)[side][row]


# ---------------------------------------------------------------- section: runs

def sec_runs(D):
    print("== runs")
    print(f"results: {D.root}")
    for side, (prefix, pu) in enumerate(SIDES):
        X = (D.A, D.B)[side]
        days, pb, inst = Counter(), Counter(), Counter()
        for d in X.values():
            rt = open(os.path.join(d, "run.txt")).read()
            days[os.path.basename(d)[:8]] += 1
            pb[re.search(r"pb=(\S+)", rt).group(1)] += 1
            m = re.search(r"bench_instance=(\S+)", rt)
            inst[m.group(1) if m else "?"] += 1
        print(f"{(A_NAME, B_NAME)[side]:4s} {prefix:9s} pu={pu}: {len(X)} rows; days {dict(sorted(days.items()))}; "
              f"bench {dict(pb)}; instance {dict(sorted(inst.items()))}")
    print(f"rows in both: {len(D.rows)}; by group {dict(Counter(group(r) for r in D.rows))}")
    same = sum(1 for r in D.rows if _inst(D.dir(0, r)) == _inst(D.dir(1, r)))
    print(f"rows measured on the same bench instance by both: {same} of {len(D.rows)}")
    print()


def _inst(d):
    m = re.search(r"bench_instance=(\S+)", open(os.path.join(d, "run.txt")).read())
    return m.group(1) if m else None


# ---------------------------------------------------------------- section: metrics

SKIP = re.compile(r"^(cond|schema|w\.profile|w\.pairing\.window|wall_side|w\.lie_bins\.\d+\.rate_pct|.*_ci$|.*\.ci$"
                  r"|false_hit_pct|false_head_pct|body_hit_pct|ghost_pct|unreg_pct|head_lost_pct|lie_verified_pct"
                  r"|snaps_min|.*\.snaps_min$|tel\.rep0_pct|moving_pct)")


def extract(r):
    """result.json -> {metric: ("bin", k, n) | ("rate", k, secs) | ("val", v)}. Every numeric leaf is covered:
    derived percentages are replaced by the counts they come from, the rest stay as plain values."""
    out = {}

    def walk(o, p):
        if isinstance(o, dict):
            if "v" in o and "unit" in o:
                k, n = o.get("k"), o.get("n")
                if k is not None and n and o["unit"] == "%" and 0 <= k <= n:
                    out[p] = ("bin", int(k), int(n))
                elif isinstance(o["v"], (int, float)):
                    out[p] = ("val", o["v"])
                return
            for a, b in o.items():
                walk(b, f"{p}.{a}" if p else a)
        elif isinstance(o, bool):
            return
        elif isinstance(o, (int, float)):
            if not SKIP.search(p):
                out[p] = ("val", o)

    walk(r, "")
    shots, hits = r.get("shots") or 0, r.get("hits") or 0
    if r.get("unreg_pct") is not None and shots:
        out["unreg (shots-hits)/shots"] = ("bin", max(0, shots - hits), shots)
    if r.get("aim_miss") and shots:
        out["ghost hits/shots"] = ("bin", min(hits, shots), shots)
    if r.get("head_shots"):
        lost = round(r["head_lost_pct"] * r["head_shots"] / 100)
        out["head_lost/head_shots"] = ("bin", lost, r["head_shots"])
    tel = r.get("tel") or {}
    n = sum(v for k, v in tel.items() if k != "rep0_pct")
    if n:
        for k in ("HIT", "FIX", "TOL", "UNREG", "GHOST", "REV", "MISS"):
            out.pop(f"tel.{k}", None)
            out[f"tel.{k}/shots"] = ("bin", tel.get(k, 0), n)
        out["tel.rep0/shots"] = ("bin", round(tel.get("rep0_pct", 0) * n / 100), n)
    tr = r.get("trust") or {}
    for a, b in (("tol", "seen"), ("head_tol", "head_seen")):
        out.pop(f"trust.{a}", None)
        out.pop(f"trust.{b}", None)
        if tr.get(b):
            out[f"trust.{a}/{b}"] = ("bin", tr[a], tr[b])
    for gap, b in ((r.get("w") or {}).get("lie_bins") or {}).items():
        for a in ("hits", "heads", "shots"):
            out.pop(f"w.lie_bins.{gap}.{a}", None)
        if b.get("shots"):
            out[f"w.lie_bins.{gap}.hits/shots"] = ("bin", b["hits"], b["shots"])
            out[f"w.lie_bins.{gap}.heads/shots"] = ("bin", b["heads"], b["shots"])
    for ang, b in ((r.get("w") or {}).get("block_bins") or {}).items():
        out.pop(f"w.block_bins.{ang}.reg", None)
        out.pop(f"w.block_bins.{ang}.shots", None)
        if b.get("shots"):
            out[f"w.block_bins.{ang}.reg/shots"] = ("bin", b["reg"], b["shots"])
    for man, b in (r.get("maneuvers") or {}).items():
        out.pop(f"maneuvers.{man}.ok", None)
        out.pop(f"maneuvers.{man}.count", None)
        if b.get("count"):
            out[f"maneuvers.{man}.ok/count"] = ("bin", b["ok"], b["count"])

    def rates(o, p):
        if isinstance(o, dict):
            if "snaps" in o and o.get("secs"):
                out.pop(f"{p}.snaps", None)
                out[f"{p}.snaps per s"] = ("rate", o["snaps"], o["secs"])
            for a, b in o.items():
                rates(b, f"{p}.{a}" if p else a)

    rates(r, "")
    return out


def fmt_bin(k, n):
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else f"{k}/0"


def fmt_p(p):
    return "   n/a" if p is None else (f"{p:.1e}" if p < 0.001 else f"{p:.4f}")


def collect(D):
    per_row = {r: (extract(D.result(0, r)), extract(D.result(1, r))) for r in D.rows}
    return per_row


def count_tests(per_row):
    """Per-row exact tests of every metric that has counts on both sides."""
    out = []
    for row, (a, b) in per_row.items():
        for m in sorted(set(a) & set(b)):
            x, y = a[m], b[m]
            if x[0] != y[0] or x[0] == "val":
                continue
            if x[0] == "bin":
                if x[1] + y[1] == 0 or (x[1] == x[2] and y[1] == y[2]):
                    p = 1.0
                else:
                    p = S.fisher(x[1], x[2], y[1], y[2])
            else:
                p = S.poisson2(x[1], x[2], y[1], y[2])
            out.append((row, m, x, y, p))
    return out


def pooled_tests(per_row, key):
    """The same tests on counts summed over the rows of one family (same seeds on both sides)."""
    acc = defaultdict(lambda: [None, 0, 0, 0, 0, 0])
    for row, (a, b) in per_row.items():
        for m in set(a) & set(b):
            x, y = a[m], b[m]
            if x[0] != y[0] or x[0] == "val":
                continue
            c = acc[(key(row), m)]
            c[0] = x[0]
            c[1] += x[1]; c[2] += x[2]; c[3] += y[1]; c[4] += y[2]; c[5] += 1
    out = []
    for (fam, m), (kind, k1, n1, k2, n2, rows) in sorted(acc.items()):
        if kind == "bin":
            p = 1.0 if k1 + k2 == 0 or (k1 == n1 and k2 == n2) else S.fisher(k1, n1, k2, n2)
        else:
            p = S.poisson2(k1, n1, k2, n2)
        out.append((fam, m, (kind, k1, n1), (kind, k2, n2), p, rows))
    return out


def show(x):
    if x[0] == "bin":
        return fmt_bin(x[1], x[2])
    return f"{x[1]} in {x[2]} s ({60 * x[1] / x[2]:.2f}/min)"


def print_tests(title, tests, lab):
    ps = [t[4] for t in tests]
    hol, fdr = S.holm(ps), S.bh(ps)
    raw = sum(1 for p in ps if p < ALPHA)
    print(f"-- {title}: {len(tests)} tests; raw p<{ALPHA}: {raw} (expected by chance about {ALPHA * len(tests):.0f}); "
          f"Holm<{ALPHA}: {sum(1 for p in hol if p < ALPHA)}; BH<{ALPHA}: {sum(1 for p in fdr if p < ALPHA)}")
    order = sorted(range(len(tests)), key=lambda i: ps[i])
    print(f"   {lab:30s} {'metric':38s} {A_NAME:>22s} {B_NAME:>22s} {'p':>8s} {'Holm':>8s} {'BH':>8s}")
    for i in order:
        if fdr[i] >= ALPHA:
            break
        t = tests[i]
        mark = "**" if hol[i] < ALPHA else "* "
        print(f"{mark} {t[0]:30s} {t[1]:38s} {show(t[2]):>22s} {show(t[3]):>22s} {fmt_p(ps[i]):>8s} {fmt_p(hol[i]):>8s} {fmt_p(fdr[i]):>8s}")
    print("   (** differs after Holm correction, * after Benjamini-Hochberg only)")
    return {(tests[i][0], tests[i][1]): (ps[i], hol[i], fdr[i]) for i in range(len(tests))}


def sec_metrics(D):
    print("== metrics: every numeric field of result.json")
    per_row = collect(D)
    kinds = Counter()
    for a, b in per_row.values():
        for m in set(a) | set(b):
            kinds[(a.get(m) or b.get(m))[0], m in a and m in b] += 1
    print(f"cells (row x metric): counted both sides {kinds['bin', True] + kinds['rate', True]}, "
          f"plain value both sides {kinds['val', True]}, one side only {sum(v for (k, both), v in kinds.items() if not both)}")
    one = Counter()
    for row, (a, b) in per_row.items():
        for m in set(a) ^ set(b):
            one[m, A_NAME if m in a else B_NAME] += 1
    if one:
        print("metrics present on one side only (rows): " + ", ".join(f"{m} [{s} only: {n}]" for (m, s), n in sorted(one.items())))
    print()
    print_tests("per row, counted metrics (Fisher exact; snaps: exact two-Poisson)", count_tests(per_row), "row")
    print()
    print_tests("pooled over the seeds/connections of a row family", pooled_tests(per_row, family), "family")
    print()
    print_tests("pooled over a whole group", pooled_tests(per_row, group), "group")
    print()

    # plain values: paired by row, Wilcoxon signed-rank over the rows of a group
    vals = defaultdict(list)
    for row, (a, b) in per_row.items():
        for m in set(a) & set(b):
            if a[m][0] == "val" and b[m][0] == "val":
                vals[(group(row), m)].append((row, a[m][1], b[m][1]))
                vals[("ALL", m)].append((row, a[m][1], b[m][1]))
    tests = []
    for (g, m), xs in sorted(vals.items()):
        d = [y - x for _, x, y in xs]
        p = S.signed_rank(d)
        if p is None:
            continue
        tests.append((g, m, xs, p))
    ps = [t[3] for t in tests]
    hol, fdr = S.holm(ps), S.bh(ps)
    untest = sum(1 for (g, m), xs in vals.items() if S.signed_rank([y - x for _, x, y in xs]) is None)
    print(f"-- plain values, paired by row within a group (Wilcoxon signed-rank; needs 5 rows that differ): {len(tests)} tests, "
          f"{untest} group x metric sets too small or identical; raw p<{ALPHA}: {sum(1 for p in ps if p < ALPHA)}; "
          f"Holm<{ALPHA}: {sum(1 for p in hol if p < ALPHA)}; BH<{ALPHA}: {sum(1 for p in fdr if p < ALPHA)}")
    print(f"   {'group':14s} {'metric':40s} {'rows':>4s} {'median ' + A_NAME:>11s} {'median ' + B_NAME:>11s} {'median diff':>11s} {'higher in ' + B_NAME:>14s} {'p':>8s} {'Holm':>8s}")
    for i in sorted(range(len(tests)), key=lambda i: ps[i]):
        if fdr[i] >= ALPHA:
            break
        g, m, xs, p = tests[i]
        a = [x for _, x, _ in xs]; b = [y for _, _, y in xs]
        d = [y - x for _, x, y in xs]
        mark = "**" if hol[i] < ALPHA else "* "
        print(f"{mark} {g:14s} {m:40s} {len(xs):4d} {statistics.median(a):11.3f} {statistics.median(b):11.3f} "
              f"{statistics.median(d):11.3f} {sum(1 for x in d if x > 0):6d}/{sum(1 for x in d if x != 0):<6d} {fmt_p(p):>8s} {fmt_p(hol[i]):>8s}")
    print()

    # plain values in groups too small for a rank test: list the largest relative gaps (descriptive only)
    print("-- plain values with too few rows for a test (weapon rows have 2 runs per weapon): largest gaps, descriptive")
    small = []
    for (g, m), xs in vals.items():
        if g == "ALL":
            continue
        for row, x, y in xs:
            if re.search(r"^(w\.metrics\.net\.|w\.metrics\.cli\.|client_fps|smooth.*\.(frames|fps)|w\.pairing|shots$|hits$|server_shots|"
                         r"w\.metrics\.shot\.(client|server)$|w\.metrics\.hit\.server_events|ping_ms|target_ping_ms|tick$|w\.metrics\.srv\.)", m):
                continue
            if group(row) != "weapons":
                continue
            den = max(abs(x), abs(y))
            if den == 0:
                continue
            small.append((abs(y - x) / den, row, m, x, y))
    small.sort(reverse=True)
    byfam = defaultdict(list)
    for rel, row, m, x, y in small:
        byfam[(re.sub(r"-(jit|bad)$", "", row), m)].append((row, rel, x, y))
    shown = 0
    print(f"   both runs (jit and bad) of a weapon differ in the same direction by at least 25 % of the larger value:")
    for (fam, m), xs in sorted(byfam.items(), key=lambda kv: -min(x[1] for x in kv[1])):
        if len(xs) < 2 or min(x[1] for x in xs) < 0.25:
            continue
        if len({(x[3] > x[2]) for x in xs}) != 1:
            continue
        print("   " + f"{fam:22s} {m:34s} " + "  ".join(f"{r.rsplit('-', 1)[1]}: {a} -> {b}" for r, _, a, b in sorted(xs)))
        shown += 1
    print(f"   ({shown} weapon x metric pairs)")
    print()
    return per_row


# ---------------------------------------------------------------- shared helpers for the log sections

NB = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, NB)
import wmetrics as W   # noqa: E402

SIDE = (A_NAME, B_NAME)


def paired_shots(d):
    """Bench client shots (NBSHOT) paired with the TRUNET shot lines of the same run: [(client, server), ...]."""
    c = lines(d, "client.log", "NBSHOT")
    t = lines(d, "server.log", "TRUNET shot")
    if not c or not t:
        return [], len(c), len(t)
    pairs, _, _ = W.align([float(x["t"]) for x in c], [float(x["t"]) for x in t])
    return [(c[i], t[j]) for i, j in pairs], len(c), len(t)


def mw_line(name, a, b):
    p, cl = S.mannwhitney(a, b)
    return (f"   {name:10s} {A_NAME}: {S.dist(a)}\n   {'':10s} {B_NAME}: {S.dist(b)}\n"
            f"   {'':10s} Mann-Whitney p={fmt_p(p)}, P({A_NAME} > {B_NAME})={'n/a' if cl is None else f'{cl:.3f}'}")


def fisher_line(name, k1, n1, k2, n2):
    p = S.fisher(k1, n1, k2, n2) if n1 and n2 else None
    return f"   {name:44s} {fmt_bin(k1, n1) if n1 else '-':>20s} {fmt_bin(k2, n2) if n2 else '-':>20s}  Fisher p={fmt_p(p)}"


# ---------------------------------------------------------------- section: telemetry

def sec_telemetry(D):
    print("== telemetry: TRUNET shot lines (Lightning Gun, server side) per scenario group")
    tel = {0: defaultdict(list), 1: defaultdict(list)}
    for r in D.rows:
        for s in (0, 1):
            tel[s][group(r)] += lines(D.dir(s, r), "server.log", "TRUNET shot")
    fields = Counter()
    for s in (0, 1):
        for xs in tel[s].values():
            for x in xs:
                fields.update(x.keys())
    print("fields logged: " + " ".join(sorted(fields)))
    print("not logged by either build: " + " ".join(f for f in ("dly", "dlyms") if f not in fields)
          + " (refire delay wait: these builds do not write it)")
    print("pdt = rewind (ms) from the client's time stamp; ping = 4 * PlayerReplicationInfo.Ping, the score board ping,"
          " which TRUnet does not use for the rewind.")
    for g in sorted(set(tel[0]) | set(tel[1])):
        a, b = tel[0][g], tel[1][g]
        if not a or not b:
            continue
        print(f"-- {g}: {len(a)} {A_NAME} / {len(b)} {B_NAME} shots")
        for key in ("res", "first", "rep", "hgate", "new"):
            ca, cb = Counter(x.get(key) for x in a), Counter(x.get(key) for x in b)
            print(f"   {key:6s} {A_NAME}: {dict(sorted(ca.items()))}   {B_NAME}: {dict(sorted(cb.items()))}")
        nf = lambda xs: sum(1 for x in xs if num(x.get("fix"), 0) != 0)
        print(fisher_line("time search used (fix != 0)", nf(a), len(a), nf(b), len(b)))
        nh = lambda xs: sum(1 for x in xs if num(x.get("hfix"), 0) != 0)
        print(fisher_line("head time search used (hfix != 0)", nh(a), len(a), nh(b), len(b)))
        r0 = lambda xs: sum(1 for x in xs if x.get("rep") == "0")
        print(fisher_line("server eye used (rep = 0)", r0(a), len(a), r0(b), len(b)))
        val = lambda xs, f: [f(x) for x in xs if f(x) is not None]
        print(mw_line("pdt", val(a, lambda x: num(x["pdt"])), val(b, lambda x: num(x["pdt"]))))
        print(mw_line("ping", val(a, lambda x: num(x["ping"])), val(b, lambda x: num(x["ping"]))))
        pp = lambda x: num(x["pdt"]) - num(x["ping"]) if num(x["ping"], 0) > 0 else None
        print(mw_line("pdt-ping", val(a, pp), val(b, pp)))
        ev = lambda x: num(x["err"]) if num(x.get("err"), -1) >= 0 else None
        print(mw_line("err (uu)", val(a, ev), val(b, ev)))
        fv = lambda x: num(x["fix"]) if num(x.get("fix"), 0) != 0 else None
        print(mw_line("fix != 0", val(a, fv), val(b, fv)))
        hv = lambda x: num(x["hd"]) if x.get("belh") == "1" and num(x.get("hd"), -1) >= 0 else None
        if val(a, hv) or val(b, hv):
            print(mw_line("hd (belh)", val(a, hv), val(b, hv)))
        mv = lambda x: num(x["md"]) if num(x.get("md"), -1) >= 0 else None
        if val(a, mv) or val(b, mv):
            print(mw_line("md >= 0", val(a, mv), val(b, mv)))
    # rewind against the measured round trip: per row, median pdt minus the client's median hit-sound delay
    print("-- per row: median pdt minus the client's median ack.ms (shot to hit confirmation, the real round trip)")
    for s in (0, 1):
        dd = []
        for r in D.rows:
            ack = ((D.result(s, r).get("w") or {}).get("metrics") or {}).get("ack.ms")
            t = lines(D.dir(s, r), "server.log", "TRUNET shot")
            if ack and t:
                dd.append(statistics.median(num(x["pdt"]) for x in t) - ack["v"])
        print(f"   {SIDE[s]}: rows {len(dd)}, {S.dist(dd)}")
    print()


# ---------------------------------------------------------------- section: client

def sec_client(D):
    print("== client: the bench client's own trace (NBSHOT body/head) against the netcode client's belief (bel/belh)")
    tab = {0: defaultdict(Counter), 1: defaultdict(Counter)}
    miss_ev = {0: [], 1: []}
    gaps = {0: [], 1: []}
    for r in D.rows:
        g = group(r)
        if g not in ("lag-body", "lag-head", "lag-miss", "network"):
            continue
        aim = "miss" if g == "lag-miss" else ("head" if re.search(r"head", r) else "body")
        for s in (0, 1):
            ps, nc, ns = paired_shots(D.dir(s, r))
            for c, t in ps:
                key = f"bench body={c['body']} head={c['head']} | netcode bel={t['bel']} belh={t['belh']}"
                tab[s][aim][key] += 1
                if aim == "miss":
                    gaps[s].append((num(c["gap"]), num(c["tv"]), t))
                    if t["bel"] == "1" or t["res"] in ("GHOST", "HIT", "FIX", "TOL", "UNREG"):
                        miss_ev[s].append((r, c, t))
    for aim in ("body", "head", "miss"):
        n0, n1 = sum(tab[0][aim].values()), sum(tab[1][aim].values())
        print(f"-- aim {aim}: paired shots {A_NAME} {n0}, {B_NAME} {n1}")
        for key in sorted(set(tab[0][aim]) | set(tab[1][aim])):
            print(fisher_line(key, tab[0][aim][key], n0, tab[1][aim][key], n1))
        dis = lambda s: sum(v for k, v in tab[s][aim].items()
                            if (" body=1" in k) != ("bel=1" in k) or (aim == "head" and (" head=1" in k) != ("belh=1" in k)))
        print(fisher_line("disagree (hit or head differs)", dis(0), n0, dis(1), n1))
    print("-- miss rows: shots the netcode believed or the server registered as hits (client view at the shot)")
    for s in (0, 1):
        for r, c, t in miss_ev[s]:
            print(f"   {SIDE[s]:4s} {r:22s} gap={c['gap']:>2s}uu tv={c['tv']:>3s} {c['ph']:13s} sv={c['sv']:>3s} dist={c['dist']}"
                  f" | bel={t['bel']} res={t['res']:5s} first={t['first']} fix={t['fix']:>2s} pdt={t['pdt']:>3s} ping={t['ping']:>3s}"
                  f" err={t['err']} vv={t['vv']} vph={t['vph']} sv={t['sv']}")
    print("-- miss rows by gap and target speed: netcode believed hit (bel=1) / shots")
    for lo, hi in ((0, 4), (5, 10), (11, 30)):
        for vlo, vhi, vn in ((0, 200, "slow (<200)"), (200, 2000, "moving")):
            k = lambda s: [x for x in gaps[s] if lo <= x[0] <= hi and vlo <= x[1] < vhi]
            a, b = k(0), k(1)
            ka, kb = sum(1 for x in a if x[2]["bel"] == "1"), sum(1 for x in b if x[2]["bel"] == "1")
            print(fisher_line(f"gap {lo}-{hi}, target {vn}", ka, len(a), kb, len(b)))
    # target animation and head geometry the bench client saw (head rows)
    anim, oz, ish = {0: Counter(), 1: Counter()}, {0: [], 1: []}, {0: [0, 0], 1: [0, 0]}
    for r in D.rows:
        if group(r) != "lag-head":
            continue
        for s in (0, 1):
            d = D.dir(s, r)
            for x in lines(d, "client.log", "NBCSTAT"):
                if x.get("anim"):
                    anim[s][x["anim"]] += 1
            for x in lines(d, "client.log", "NBHEADDBG"):
                oz[s].append(float(x["org"].split(",")[2]))
                ish[s][0] += int(x["isHead"])
                ish[s][1] += 1
    print("-- head rows, target as the bench client saw it (sampled every ~5 s)")
    for s in (0, 1):
        print(f"   {SIDE[s]} target animation: {dict(anim[s].most_common(8))}")
    print(mw_line("head bone z above the pawn origin (uu)", oz[0], oz[1]).replace("   head bone", "   head bone", 1))
    print(fisher_line("bench head trace hits the head bone", ish[0][0], ish[0][1], ish[1][0], ish[1][1]))
    print()


# ---------------------------------------------------------------- section: weapons

def shot_table(d):
    """Client/server shots of the bench weapon, pairing, and damage per server shot (wmetrics' own attribution)."""
    cli = W.read(os.path.join(d, "client.log"), ("NBSHOT",))
    srv = W.read(os.path.join(d, "server.log"), ("NBSSHOT", "NBDMG"))
    cs, ss = cli["NBSHOT"], srv["NBSSHOT"]
    if cs:
        m = cs[0].get("mode", "0")
        cs = [x for x in cs if x.get("mode", m) == m]
        ss = [x for x in ss if x.get("mode", m) == m]
    ct, st = [float(x["t"]) for x in cs], [float(x["t"]) for x in ss]
    pairs, res, win = W.align(ct, st)
    tdmg = [e for e in srv["NBDMG"] if e.get("who") == "t" and e.get("by") == "1"]
    dmg = [e for e in tdmg if W.eff_dmg(e) > 0]
    att = W.attribute(dmg, {int(x["n"]): float(x["t"]) for x in ss}, {}, False)
    reg = Counter(n for n in att if n is not None)
    return dict(cs=cs, ss=ss, ct=ct, st=st, pairs=pairs, res=res, win=win, tdmg=tdmg, dmg=dmg, reg=reg,
                sn=[int(x["n"]) for x in ss])


def sec_weapons(D):
    print("== weapons: Shield Gun, Minigun, rocket knockback and Shock Core in detail")
    for r in [x for x in D.rows if re.match(r"w-(shield|mini)", x)]:
        print(f"-- {r}")
        tb = {}
        for s in (0, 1):
            t = tb[s] = shot_table(D.dir(s, r))
            civ = [1000 * (b - a) for a, b in zip(t["ct"], t["ct"][1:])]
            siv = [1000 * (b - a) for a, b in zip(t["st"], t["st"][1:])]
            res = [1000 * x for x in t["res"]]
            iqr = (S.quantile(res, .75) - S.quantile(res, .25)) if res else None
            print(f"   {SIDE[s]:4s} first client shot at {t['ct'][0]:.2f} s, client shots {len(t['cs'])}, server shots {len(t['ss'])}, "
                  f"paired {len(t['pairs'])} (window {t['win'] and round(1000 * t['win'])} ms); server-minus-client time "
                  f"IQR {iqr if iqr is None else round(iqr)} ms, p5-p95 {round(S.quantile(res, .05) or 0)}..{round(S.quantile(res, .95) or 0)} ms")
            print(f"        interval client median {statistics.median(civ):.0f} ms mean {statistics.mean(civ):.1f}; server median "
                  f"{statistics.median(siv):.0f} ms mean {statistics.mean(siv):.1f}; shots per game second after the first: "
                  f"{(len(t['ct']) - 1) / (t['ct'][-1] - t['ct'][0]):.3f}")
            zero = len(t["tdmg"]) - len(t["dmg"])
            print(f"        target damage events {len(t['tdmg'])} (with damage {len(t['dmg'])}, zeroed {zero}); "
                  f"server shots with damage {sum(1 for n in t['sn'] if t['reg'].get(n))}")
        if r.startswith("w-shield-body"):
            # pairing-free: damaging hits per client shot the bench saw land (p = 1)
            k = lambda s: (sum(1 for n in tb[s]["sn"] if tb[s]["reg"].get(n)), sum(1 for x in tb[s]["cs"] if num(x.get("p"), 0) >= 0.99))
            (h0, n0), (h1, n1) = k(0), k(1)
            print(fisher_line("shots without a damaging server hit / sure client shots", max(0, n0 - h0), n0, max(0, n1 - h1), n1))
            for s in (0, 1):
                t = tb[s]
                fast = [(i, j) for i, j in t["pairs"] if num(t["cs"][i]["tv"], 0) >= 420]
                slow = [(i, j) for i, j in t["pairs"] if num(t["cs"][i]["tv"], 0) < 420]
                nf = lambda ps: sum(1 for i, j in ps if not t["reg"].get(t["sn"][j]))
                print(f"   {SIDE[s]:4s} paired shots without damage: target at full speed (tv >= 420) {fmt_bin(nf(fast), len(fast))}, "
                      f"slower {fmt_bin(nf(slow), len(slow)) if slow else '-'}")
            a = [(i, j) for i, j in tb[0]["pairs"] if num(tb[0]["cs"][i]["tv"], 0) >= 420]
            b = [(i, j) for i, j in tb[1]["pairs"] if num(tb[1]["cs"][i]["tv"], 0) >= 420]
            nf0 = sum(1 for i, j in a if not tb[0]["reg"].get(tb[0]["sn"][j]))
            nf1 = sum(1 for i, j in b if not tb[1]["reg"].get(tb[1]["sn"][j]))
            print(fisher_line("no damage, target at full speed", nf0, len(a), nf1, len(b)))
        if r.startswith("w-mini"):
            for s in (0, 1):
                t = tb[s]
                ps = [num(x.get("p"), -1) for x in t["cs"]]
                exp = sum(p for p in ps if p >= 0)
                hit = sum(1 for n in t["sn"] if t["reg"].get(n))
                sure = [(i, j) for i, j in t["pairs"] if ps[i] >= 0.99]
                lost = sum(1 for i, j in sure if not t["reg"].get(t["sn"][j]))
                print(f"   {SIDE[s]:4s} expected hits (sum of p) {exp:.0f}, server shots with damage {hit}, ratio {hit / exp:.3f}; "
                      f"sure shots (p >= 0.99) without damage {fmt_bin(lost, len(sure))}")
    keys = ("kb.", "proj.")
    for r in [x for x in D.rows if re.match(r"w-(rocket-knock|shock-alt|combo|bio-body|link-body)", x)]:
        ma = (D.result(0, r).get("w") or {}).get("metrics") or {}
        mb = (D.result(1, r).get("w") or {}).get("metrics") or {}
        print(f"-- {r}")
        for m in sorted(set(ma) | set(mb)):
            if not m.startswith(keys):
                continue
            show_ = lambda x: "-" if x is None else (f"{x['v']} ({x['k']}/{x['n']})" if x.get("k") is not None else f"{x['v']}")
            print(f"   {m:28s} {show_(ma.get(m)):>22s} {show_(mb.get(m)):>22s}")
    print()


# ---------------------------------------------------------------- section: host

TAM_LABELS = {"tamclamp", "tamclampultra", "tamlegacy", "tamsoftmax", "tushex", "tustru"}


def summary_runs(root):
    """netcode label prefix -> {row: (run dir, day)}: newest std2 run (DM-NetBench, 240 s) with a result."""
    out = defaultdict(dict)
    for d in sorted(glob.glob(os.path.join(root, "202612*"))):
        m = re.match(r"(\d{8})-\d+-([a-z0-9]+)-(.*)", os.path.basename(d))
        if not m:
            continue
        try:
            rt = open(os.path.join(d, "run.txt")).read()
        except OSError:
            continue
        if "map=DM-NetBench" not in rt or "secs=240" not in rt or not os.path.exists(os.path.join(d, "result.json")):
            continue
        out[m.group(2)][m.group(3)] = (d, m.group(1))
    return out


def jget(o, path):
    for p in path.split("/"):
        if not isinstance(o, dict) or p not in o:
            return None
        o = o[p]
    return o.get("v") if isinstance(o, dict) and "v" in o else o


def sec_host(D, summaries):
    print("== host: TAM (TUS) against xDeathMatch + UTComp, and the same for every netcode of the period")
    # start delay and LG fire interval from our own logs
    for s in (0, 1):
        first, iv = [], []
        for r in D.rows:
            if group(r) not in ("lag-body", "lag-head", "lag-miss"):
                continue
            c = [float(x["t"]) for x in lines(D.dir(s, r), "client.log", "NBSHOT")]
            if c:
                first.append(c[0])
                iv += [round(1000 * (b - a)) for a, b in zip(c, c[1:]) if b - a < 2.4]
        print(f"   {SIDE[s]:4s} LG rows: first shot at game second {S.dist(first)}")
        print(f"        LG interval ms: {dict(sorted(Counter(iv).most_common(6)))} (n={len(iv)})")
    if not summaries or not os.path.isdir(summaries):
        print("   (no --summaries directory: cross-netcode tables skipped)")
        print()
        return
    runs = summary_runs(summaries)
    pat = r"^lag-(body|head|miss)-(jit|bad)-s"
    mets = (("ping_ms", "ping"), ("w/metrics/ack.ms", "ack"), ("w/metrics/ack.minus_ping_ms", "ack-ping"),
            ("tick", "tick"), ("w/metrics/srv.tick_p5", "tick_p5"), ("w/metrics/net.client_rx_kbps", "rx kbps"),
            ("w/metrics/net.client_tx_kbps", "tx kbps"), ("w/metrics/shot.rof_client", "LG rof"), ("shots", "shots"))
    print(f"-- medians over the LG rows {pat} of the summaries ({summaries})")
    print(f"   {'netcode':14s} host {'rows':>4s} {'days':12s} " + " ".join(f"{n:>8s}" for _, n in mets))
    order = sorted(runs, key=lambda n: (n in TAM_LABELS, n))
    for nc in order:
        rows = [r for r in runs[nc] if re.search(pat, r)]
        if not rows:
            continue
        days = sorted({runs[nc][r][1][6:] for r in rows})
        js = [json.load(open(os.path.join(runs[nc][r][0], "result.json"))) for r in rows]
        cells = []
        for path, _ in mets:
            v = [x for x in (jget(j, path) for j in js) if isinstance(x, (int, float))]
            cells.append(f"{statistics.median(v):8.2f}" if v else " " * 8)
        print(f"   {nc:14s} {'TAM ' if nc in TAM_LABELS else 'DM  '} {len(rows):4d} {','.join(days):12s} " + " ".join(cells))

    def pooled(nc, pat, fn):
        k = n = 0
        for r, (d, _) in runs[nc].items():
            if re.search(pat, r):
                a = fn(json.load(open(os.path.join(d, "result.json"))))
                if a:
                    k += a[0]
                    n += a[1]
        return k, n

    def wm(name):
        def f(j):
            m = ((j.get("w") or {}).get("metrics") or {}).get(name)
            if m and m.get("k") is not None:
                return m["k"], m["n"]
        return f

    tests = (("LG miss rows: hits", r"^lag-miss", lambda j: (min(j["hits"], j["shots"]), j["shots"])),
             ("LG head: head lost", r"^lag-head", lambda j: (round(j["head_lost_pct"] * j["head_shots"] / 100), j["head_shots"]) if j.get("head_shots") else None),
             ("shield unreg", r"^w-shield-body", wm("hit.unreg_pct")),
             ("shield unpaired", r"^w-shield-body", wm("shot.lost_pct")),
             ("mini-alt unreg", r"^w-mini-alt", wm("hit.unreg_pct")),
             ("knock srv lost", r"^w-rocket-knock", wm("kb.other_srv_lost_pct")),
             ("shock core direct", r"^w-shock-alt", wm("proj.direct_pct")))
    print("-- pooled counts per netcode (k/n and %)")
    print(f"   {'netcode':14s} host " + " ".join(f"{t[0]:>21s}" for t in tests))
    for nc in order:
        cells = []
        for _, pat_, fn in tests:
            k, n = pooled(nc, pat_, fn)
            cells.append(f"{k:5d}/{n:<5d} {100 * k / n:6.2f}%" if n else " " * 21)
        print(f"   {nc:14s} {'TAM ' if nc in TAM_LABELS else 'DM  '} " + " ".join(cells))

    def mean_of(nc, pat_, path):
        v = []
        for r, (d, _) in runs[nc].items():
            if re.search(pat_, r):
                x = jget(json.load(open(os.path.join(d, "result.json"))), path)
                if isinstance(x, (int, float)):
                    v.append(x)
        return v

    vt = (("duel snaps/min", r"^lag-(duel|wall)", "smooth/snaps_min"), ("duel view snaps", r"^lag-(duel|wall)", "duel/view/snaps_min"),
          ("move snaps/min", r"^lag-move", "smooth/snaps_min"), ("mini shots", r"^w-mini-body", "shots"),
          ("mini reg ratio", r"^w-mini-body", "w/metrics/hit.reg_ratio"), ("shield jitter ms", r"^w-shield-body", "w/metrics/shot.cmd_jitter_ms"),
          ("core end div uu", r"^w-shock-alt", "w/metrics/proj.end_div_uu"))
    print("-- means per netcode")
    print(f"   {'netcode':14s} host " + " ".join(f"{t[0]:>16s}" for t in vt))
    for nc in order:
        cells = []
        for _, pat_, path in vt:
            v = mean_of(nc, pat_, path)
            cells.append(f"{statistics.mean(v):9.3f} (n={len(v):2d})" if v else " " * 16)
        print(f"   {nc:14s} {'TAM ' if nc in TAM_LABELS else 'DM  '} " + " ".join(cells))
    print()



# ---------------------------------------------------------------- section: push

def sec_push(D):
    print("== push: rocket knockback on the target, server side (NBPUSH, w-rocket-knock rows)")
    print("   own move = the target's ServerMove ran since the last tick (stamp=1) and it moved: it ran into the rocket")
    print("   kept = the server's target velocity took at least half of the push (wmetrics.server_pushes)")
    tot = {}
    for s in (0, 1):
        c = Counter()
        for r in D.rows:
            if not r.startswith("w-rocket-knock"):
                continue
            for x in lines(D.dir(s, r), "server.log", "NBPUSH"):
                try:
                    pre, push, v0 = int(x["pre"]), int(x["push"]), int(x["v0"].split("/")[0])
                except (KeyError, ValueError):
                    continue
                if push <= 0:
                    continue
                own = x.get("stamp") == "1" and num(x.get("moved"), 0) > 0.5
                c[(own, v0 - pre > 0.5 * push)] += 1
        tot[s] = c
        print(f"   {SIDE[s]:4s} own move: kept {c[(True, True)]:3d} lost {c[(True, False)]:3d}   "
              f"server tick: kept {c[(False, True)]:3d} lost {c[(False, False)]:3d}")
    a, b = tot[0], tot[1]
    print("   " + fisher_line("own-move pushes lost", a[(True, False)], a[(True, False)] + a[(True, True)],
                            b[(True, False)], b[(True, False)] + b[(True, True)]).strip())
    print("   Cause: TAM's clients send moves with RePlayer.UTComp_ServerMove; the RC2 ChoicePlayer bracketed only")
    print("   ServerMove, so the v15 push restoration never ran on the TUS bench (fixed in ChoicePlayer).")
    print()


# ---------------------------------------------------------------- section: minigun

def sec_minigun(D, summaries):
    print("== minigun: registration per run (hit.reg_ratio = server hits / client expected hits)")
    print("   NewNet_MiniGun takes the rewind (PingDT) once, from the stamp of NewNet_ServerStartFire, and uses it for")
    print("   every bullet of the hold. Each std2 Minigun run is one hold of 240 s, so a run is one draw of the rewind.")
    for side in (0, 1):
        holds = []
        for r in D.rows:
            if r.startswith("w-mini"):
                t = [float(x["t"]) for x in lines(D.dir(side, r), "client.log", "NBSHOT")]
                holds.append(1 + sum(1 for a, b in zip(t, t[1:]) if b - a > 0.3))
        print(f"   {SIDE[side]:4s} holds per Minigun run (client shot gaps > 0.3 s): {holds}")
    runs = summary_runs(summaries) if summaries and os.path.isdir(summaries) else {}
    vals = defaultdict(list)
    for nc, rows in sorted(runs.items()):
        for r, (d, _) in sorted(rows.items()):
            if not r.startswith("w-mini"):
                continue
            v = jget(json.load(open(os.path.join(d, "result.json"))), "w/metrics/hit.reg_ratio")
            if isinstance(v, (int, float)):
                vals[nc].append((r, v))
    for nc in sorted(vals, key=lambda n: (n in TAM_LABELS, n)):
        xs = [v for _, v in vals[nc]]
        print(f"   {nc:14s} {'TAM' if nc in TAM_LABELS else 'DM '} runs={len(xs)} mean={statistics.mean(xs):.3f} "
              + " ".join(f"{r.replace('w-mini-', '')}={v:.3f}" for r, v in vals[nc]))
    a = [v for _, v in vals.get("trunet19", [])]
    b = [v for _, v in vals.get("tustru", [])]
    if a and b:
        print(f"   v15 vs tus, runs as the unit: mean {statistics.mean(a):.3f} vs {statistics.mean(b):.3f}, "
              f"exact permutation p={S.permutation_mean(a, b):.3f}")
    a2 = a + [v for _, v in vals.get("ws", [])]
    if b and len(a2) > len(a):
        print(f"   v15 + ws (same Minigun code) vs tus: mean {statistics.mean(a2):.3f} vs {statistics.mean(b):.3f}, "
              f"exact permutation p={S.permutation_mean(a2, b):.3f}")
    dm = [v for nc in vals if nc in ("hexed", "miahexed", "ws", "trunet19", "utc18b", "utc20") for _, v in vals[nc]]
    tam = [v for nc in vals if nc in ("tushex", "tustru", "tamlegacy", "tamsoftmax") for _, v in vals[nc]]
    if dm and tam:
        print(f"   lag-compensated netcodes without outlier runs, DM host (hexed miahexed ws trunet19 utc18b utc20) vs TAM host"
              f" (tushex tustru tamlegacy tamsoftmax): mean {statistics.mean(dm):.3f} "
              f"(runs {len(dm)}) vs {statistics.mean(tam):.3f} (runs {len(tam)}), Mann-Whitney p={S.mannwhitney(dm, tam)[0]:.4f}")
    print()

# ---------------------------------------------------------------- section: detect

def runs_needed(p1, p2, n_per_run, alpha=0.05, power=0.8):
    """Runs per netcode for a two-sided two-proportion test (normal approximation) to see p1 against p2."""
    if p1 == p2:
        return None
    za, zb = 1.959964, 0.841621
    pb = (p1 + p2) / 2
    n = (za * (2 * pb * (1 - pb)) ** 0.5 + zb * (p1 * (1 - p1) + p2 * (1 - p2)) ** 0.5) ** 2 / (p1 - p2) ** 2
    return n / n_per_run


def sec_detect(D):
    print("== detect: how many runs of a row it takes to see each difference again (80 % power, two-sided 5 %)")
    per_row = {r: (extract(D.result(0, r)), extract(D.result(1, r))) for r in D.rows}
    cands = (("lag-miss-* (all 10)", r"^lag-miss", "ghost hits/shots"),
             ("lag-miss-jit-s*", r"^lag-miss-jit", "ghost hits/shots"),
             ("lag-head-* (22)", r"^lag-head", "trust.head_tol/head_seen"),
             ("lag-head-bad-move-s*", r"^lag-head-bad-move", "trust.head_tol/head_seen"),
             ("lag-head-* (22)", r"^lag-head", "head_lost/head_shots"),
             ("w-rocket-knock-*", r"^w-rocket-knock", "w.metrics.kb.other_srv_lost_pct"),
             ("w-shield-body-*", r"^w-shield-body", "w.metrics.hit.unreg_pct"),
             ("w-mini-alt-body-*", r"^w-mini-alt-body", "unreg (shots-hits)/shots"),
             ("w-shock-alt-body-*", r"^w-shock-alt-body", "w.metrics.proj.direct_pct"),
             ("net-* and in-* (37)", r"^(net|in)-", "tel.MISS/shots"))
    print(f"   {'rows':24s} {'metric':34s} {A_NAME:>18s} {B_NAME:>18s} {'rows':>4s} {'shots/run':>9s} {'p':>8s} {'runs needed':>11s}")
    for name, pat, m in cands:
        k1 = n1 = k2 = n2 = rows = 0
        for r, (a, b) in per_row.items():
            if re.search(pat, r) and m in a and m in b:
                k1 += a[m][1]; n1 += a[m][2]; k2 += b[m][1]; n2 += b[m][2]; rows += 1
        if not rows:
            continue
        p = S.fisher(k1, n1, k2, n2)
        need = runs_needed(k1 / n1, k2 / n2, (n1 + n2) / 2 / rows)
        print(f"   {name:24s} {m:34s} {fmt_bin(k1, n1):>18s} {fmt_bin(k2, n2):>18s} {rows:4d} {(n1 + n2) / 2 / rows:9.0f} "
              f"{fmt_p(p):>8s} {'-' if need is None else f'{need:.1f}':>11s}")
    print("   runs needed = runs of each netcode with the shots per run shown, if the true rates were the ones measured here.")
    print()


# ---------------------------------------------------------------- main

SECTIONS = {"runs": sec_runs, "metrics": sec_metrics, "telemetry": sec_telemetry, "client": sec_client,
            "weapons": sec_weapons, "push": sec_push, "host": None, "minigun": None, "detect": sec_detect}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--results", default=os.environ.get("NB_RESULTS", os.path.expanduser("~/netbench-results")),
                    help="run directories of both netcodes")
    ap.add_argument("--summaries", default=None,
                    help="result.json/run.txt of all netcodes of the period, for the host section (default: --results)")
    ap.add_argument("sections", nargs="*", help=" ".join(SECTIONS))
    a = ap.parse_args()
    D = Data(a.results)
    if not D.rows:
        sys.exit(f"no runs of both netcodes under {a.results}")
    for name in a.sections or list(SECTIONS):
        if name not in SECTIONS:
            sys.exit(f"unknown section {name}")
        if name == "host":
            sec_host(D, a.summaries or a.results)
        elif name == "minigun":
            sec_minigun(D, a.summaries or a.results)
        else:
            SECTIONS[name](D)


if __name__ == "__main__":
    main()

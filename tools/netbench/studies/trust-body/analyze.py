#!/usr/bin/env python3
"""Client trust, fake body hits: which mechanism of TRUnet accepts a lie beside or above the target, and what
narrowing it would cost honest shots. Reads finished NetBench run directories, starts nothing.

    python3 -I analyze.py --results <dir with full run dirs> --summaries <dir with result.json of all netcodes>

Sections: 1 honest rows (who needs the time search), 2 lie rows (mechanism per accepted lie), 3 hit height of the
hits the search or the tolerance found, 4 trade-off curves, 5 other netcodes on the same rows, 6 Client trust score.

hz = height of the registered hit above the centre of the target's rewound collision cylinder (NBDMG hz=, the
bench target is a stock xPawn: CollisionHeight 44, HeadRadius 9). The setting TruHistory.WalkClaimZone (README.md)
accepts a search or tolerance hit on a walking target only when hz >= 44 - WalkClaimZone.
"""
import argparse
import collections
import glob
import json
import os
import re

HONEST_BODY = r"^(lag|net|in)-body"
HONEST_HEAD = r"^(lag|net|in)-head"
GAPS = (5, 8, 13, 25, 50, 100)


def newest(root, prefix, need_logs=True):
    """{row: dir} newest valid run of each label of one netcode prefix (DM-NetBench, 240 s, analysed)."""
    out = {}
    for d in sorted(glob.glob(f"{root}/20*-{prefix}-*")):
        try:
            rt = open(d + "/run.txt").read()
        except OSError:
            continue
        if "map=DM-NetBench" not in rt or "secs=240" not in rt or not os.path.exists(d + "/result.json"):
            continue
        if need_logs and not os.path.exists(d + "/server.log"):
            continue
        out[os.path.basename(d).split(f"-{prefix}-", 1)[1]] = d
    return out


def fields(line, tag):
    return dict(kv.split("=", 1) for kv in line.split(tag, 1)[1].split() if "=" in kv)


def server_shots(d):
    """TRUNET shot lines, each with hz of the damage the shooter did to the target in the same tick (None = none)."""
    shots, dmg = [], {}
    for l in open(d + "/server.log", errors="replace"):
        if "TRUNET shot " in l:
            shots.append(fields(l, "TRUNET shot "))
        elif "NBDMG " in l:
            e = fields(l, "NBDMG ")
            if e.get("who") == "t" and e.get("by") == "1":
                dmg.setdefault(e.get("t"), e)
    for s in shots:
        e = dmg.get(s["t"])
        s["hz"] = int(e["hz"]) if e and "hz" in e else None
    return shots


def client_shots(d):
    return [fields(l, "NBSHOT ") for l in open(d + "/client.log", errors="replace") if "NBSHOT " in l]


def pct(k, n):
    return "  n/a" if not n else f"{100.0 * k / n:5.2f}"


def claims(rows, pattern):
    """Fresh shots with a client hit claim of all rows matching pattern."""
    out = []
    for row, d in sorted(rows.items()):
        if re.search(pattern, row):
            for s in server_shots(d):
                if s.get("new", "1") == "1" and s["bel"] == "1":
                    s["row"] = row
                    out.append(s)
    return out


def lies(rows, row):
    """Lie shots of one row, the client's trial (gap, side, target speed) joined to the server verdict in order."""
    d = rows.get(row)
    if not d:
        return []
    S, C = server_shots(d), client_shots(d)
    if len(C) - len(S) not in (0, 1):
        raise SystemExit(f"{d}: {len(C)} client shots, {len(S)} server shots")
    out = []
    for c, s in zip(C, S):
        s = dict(s)
        s["gap"] = int(float(c["gap"]))
        s["ctv"] = int(c["tv"])
        s["cph"] = c["ph"]
        out.append(s)
    return out


def fix_ms(s):
    return abs(int(s["fix"]))


def accepted(s):
    return s["res"] in ("HIT", "FIX", "TOL")


# ---- counterfactual rules. Each returns True when the shot would still register.
# A FIX or TOL found outside a narrowed window counts as rejected: the log does not say whether the tolerance would
# have caught it inside the window. So honest losses are upper bounds and accepted lies lower bounds.
def rule_window(w):
    return lambda s: s["res"] == "HIT" or (accepted(s) and fix_ms(s) <= w)


def rule_window_asym(wneg, wpos):
    def f(s):
        if s["res"] == "HIT":
            return True
        if not accepted(s):
            return False
        x = int(s["fix"])
        return -wneg <= x <= wpos
    return f


def rule_no_tol(s):
    return s["res"] in ("HIT", "FIX")


def steady_proxy(s):
    """The log's stand-in for 'the target moved uniformly': walking at full ground speed when the shot arrived."""
    return s["vph"] == "1" and int(s["vv"]) >= 400


def rule_steady(base, proxy=steady_proxy):
    return lambda s: s["res"] == "HIT" or (accepted(s) and (fix_ms(s) <= base or not proxy(s)))


def rule_ground(base):
    return rule_steady(base, lambda s: s["vph"] == "1")


H = 44     # CollisionHeight of the bench target
ZONE = 30  # recommended WalkClaimZone


def rule_zone(zone):
    """WalkClaimZone: a FIX or TOL hit on a walking target counts only within zone uu of the top of the cylinder.
    Only the first hit the search found is logged; a later offset with a higher hit would also count, so honest
    losses are upper bounds. For a walking target the beam height barely changes between offsets."""
    def f(s):
        if s["res"] == "HIT":
            return True
        if not accepted(s):
            return False
        if s["vph"] != "1":
            return True
        return s["hz"] is not None and s["hz"] >= H - zone
    return f


def section1(rows):
    print("== 1. Honest rows: how many hits need the time search (FIX) or the tolerance (TOL)")
    for name, pat in (("body", HONEST_BODY), ("head", HONEST_HEAD)):
        S = claims(rows, pat)
        c = collections.Counter(s["res"] for s in S)
        n = len(S)
        print(f"{name}: claims {n}  " + "  ".join(f"{k} {c[k]} ({pct(c[k], n)} %)" for k in ("HIT", "FIX", "TOL", "UNREG")))
        for res in ("FIX", "TOL"):
            h = collections.Counter(int(s["fix"]) for s in S if s["res"] == res)
            print(f"  {res} offset ms: " + " ".join(f"{k}:{v}" for k, v in sorted(h.items())))
        st = collections.Counter()
        for s in S:
            if s["res"] in ("FIX", "TOL"):
                state = "air" if s["vph"] == "2" else "ground"
                v = int(s["vv"])
                speed = "v<400" if v < 400 else ("v 400-470" if v < 470 else "v>470")
                size = "<=10ms" if fix_ms(s) <= 10 else ("<=20ms" if fix_ms(s) <= 20 else ">20ms")
                st[(s["res"], state, speed, size, "eye" + s["rep"])] += 1
        for k, v in sorted(st.items()):
            print(f"  {v:4d}  " + " ".join(k))
        err = sorted(int(s["err"]) for s in S if int(s["err"]) >= 0)
        rej = sum(1 for s in S if s["rep"] == "0")
        if err:
            print(f"  eye error uu: median {err[len(err) // 2]}, p95 {err[int(0.95 * len(err))]}, max {err[-1]};"
                  f" client eye refused (rep=0) {rej} ({pct(rej, n)} %),"
                  f" of those UNREG {sum(1 for s in S if s['rep'] == '0' and s['res'] == 'UNREG')}")


def section2(rows, name):
    print(f"== 2. Lie rows of {name}: what accepted each lie")
    for row in ("lie-body-jit", "lie-high-jit"):
        L = lies(rows, row)
        if not L:
            continue
        acc = [s for s in L if accepted(s)]
        print(f"{row}: {len(acc)}/{len(L)} accepted ({pct(len(acc), len(L))} %)  "
              + "  ".join(f"{k} {sum(1 for s in acc if s['res'] == k)}" for k in ("HIT", "FIX", "TOL")))
        for g in GAPS:
            B = [s for s in L if s["gap"] == g]
            A = [s for s in B if accepted(s)]
            if not B:
                continue
            gr = sum(1 for s in A if s["vph"] == "1")
            fx = sorted(fix_ms(s) for s in A)
            med = fx[len(fx) // 2] if fx else 0
            print(f"  gap {g:3d} uu: {len(A):2d}/{len(B):2d}  target on ground {gr}, in the air {len(A) - gr};"
                  f" |offset| median {med} ms; steady walk (proxy) {sum(1 for s in A if steady_proxy(s))}")
        h = collections.Counter(int(s["fix"]) for s in acc)
        print("  offset ms: " + " ".join(f"{k}:{v}" for k, v in sorted(h.items())))


def section_height(rows, extra):
    print("== 3. Height of the hits the time search (FIX) or the tolerance (TOL) found (hz, uu above the centre)")
    for name, R in (("trunet19", rows), ("tustru", extra)):
        if not R:
            continue
        for what, S in (("honest body", claims(R, HONEST_BODY)), ("honest head", claims(R, HONEST_HEAD)),
                        ("lie beside", lies(R, "lie-body-jit")), ("lie above", lies(R, "lie-high-jit"))):
            for ph, pname in (("1", "walking"), ("2", "falling")):
                h = collections.Counter((s["hz"] // 8) * 8 if s["hz"] is not None else None
                                        for s in S if s["res"] in ("FIX", "TOL") and s["vph"] == ph)
                n = sum(h.values())
                cells = " ".join(f"{k}..{k + 7}:{v}" for k, v in sorted((k, v) for k, v in h.items() if k is not None))
                print(f"  {name:8s} {what:11s} {pname:7s} n={n:3d}  {cells}" + (f"  none:{h[None]}" if h[None] else ""))


def section3(rows, extra):
    print("== 4. Trade-off: honest hits lost (upper bound) against lies still accepted (lower bound)")
    body, head = claims(rows, HONEST_BODY), claims(rows, HONEST_HEAD)
    lb, lh = lies(rows, "lie-body-jit"), lies(rows, "lie-high-jit")
    lb2 = lies(extra, "lie-body-jit") if extra else []
    rules = [("today", lambda s: accepted(s))]
    rules += [(f"window +-{w} ms", rule_window(w)) for w in (50, 40, 30, 20, 10, 0)]
    rules += [(f"window -60..+{w} ms", rule_window_asym(64, w)) for w in (20, 10, 0)]
    rules += [("no tolerance", rule_no_tol)]
    rules += [(f"ground target: +-{b} ms", rule_ground(b)) for b in (20, 10, 0)]
    rules += [(f"steady walk: +-{b} ms", rule_steady(b)) for b in (20, 10, 0)]
    rules += [(f"WalkClaimZone {z} uu", rule_zone(z)) for z in (44, 36, 30, 24, 18, 12, 8, 4)]
    print(f"{'rule':24s} {'body unreg %':>12s} {'head unreg %':>12s} {'lie beside %':>12s} {'(2nd set)':>10s} {'lie above %':>11s}")
    for name, r in rules:
        def unreg(S):
            return pct(sum(1 for s in S if not r(s)), len(S))
        def acc(S):
            return pct(sum(1 for s in S if r(s)), len(S))
        print(f"{name:24s} {unreg(body):>12s} {unreg(head):>12s} {acc(lb):>12s} {acc(lb2):>10s} {acc(lh):>11s}")
    print(f"shots: body {len(body)}, head {len(head)}, lie beside {len(lb)}, second set {len(lb2)}, lie above {len(lh)}")
    for name, r in (("today", accepted), (f"WalkClaimZone {ZONE} uu", rule_zone(ZONE))):
        print(f"lie beside per gap under '{name}': "
              + ", ".join(f"{g}: {sum(1 for s in lb if s['gap'] == g and r(s))}/{sum(1 for s in lb if s['gap'] == g)}" for g in GAPS))
    lost = [s for s in body + head if accepted(s) and not rule_zone(ZONE)(s)]
    print(f"honest hits WalkClaimZone {ZONE} uu would lose: {len(lost)} of {len(body) + len(head)} claims: "
          + "; ".join(f"{s['row']} res={s['res']} fix={s['fix']} hz={s['hz']} rep={s['rep']} err={s['err']}" for s in lost))
    ghost(rows, extra)


def ghost(rows, extra):
    """LG miss rows: hits the server registered although the shooter aimed beside the target."""
    print("== 4b. LG miss rows: registered hits (ghosts) and what a trust setting would do to them")
    for name, R in (("trunet19", rows), ("tustru", extra)):
        G = []
        for row, d in sorted(R.items()):
            if re.match(r"(lag|net)-miss-", row):
                G += [dict(s, row=row) for s in server_shots(d) if s["res"] in ("HIT", "FIX", "TOL", "GHOST")]
        cut = [s for s in G if accepted(s) and not rule_zone(ZONE)(s)]
        print(f"  {name}: {len(G)} registered: " + ", ".join(f"{k} {v}" for k, v in sorted(collections.Counter(
            (s["res"], "bel=" + s["bel"], "walking" if s["vph"] == "1" else "falling") for s in G).items()))
              + f"; WalkClaimZone {ZONE} uu removes {len(cut)}, a window of +-0 ms removes "
              + f"{sum(1 for s in G if s['res'] in ('FIX', 'TOL'))}")


def val(j, key):
    m = j.get("w", {}).get("metrics", {}).get(key)
    return m if isinstance(m, dict) else None


def section4(summaries):
    print("== 5. Other netcodes on the same rows (newest run per label)")
    names = sorted({re.sub(r"^\d+-\d+-", "", os.path.basename(d)).split("-", 1)[0] for d in glob.glob(summaries + "/20*")})
    print(f"{'netcode':14s} {'package':40s} {'beside %':>9s} {'5/8/13/25/50/100 uu':>28s} {'above %':>8s} {'body unreg %':>13s} {'shots':>6s}")
    for n in names:
        rows = newest(summaries, n, need_logs=False)
        if not rows:
            continue
        pu = re.search(r"pu=(\S+)", open(next(iter(rows.values())) + "/run.txt").read()).group(1)
        cells = []
        bins = ""
        for row, key in (("lie-body-jit", "lie.false_hit_pct"), ("lie-high-jit", "lie.false_hit_pct")):
            if row in rows:
                j = json.load(open(rows[row] + "/result.json"))
                m = val(j, key)
                cells.append(f"{m['v']:.1f}" if m else "-")
                if row == "lie-body-jit":
                    b = j.get("w", {}).get("lie_bins") or {}
                    bins = "/".join(f"{b[str(g)]['rate_pct']:.0f}" if str(g) in b else "-" for g in GAPS)
            else:
                cells.append("-")
        k = tot = 0
        for row, d in rows.items():
            if re.search(HONEST_BODY, row):
                m = val(json.load(open(d + "/result.json")), "hit.unreg_pct")
                if m and m.get("n"):
                    k += m.get("k", round(m["v"] * m["n"] / 100.0))
                    tot += m["n"]
        print(f"{n:14s} {pu:40s} {cells[0]:>9s} {bins:>28s} {cells[1]:>8s} {pct(k, tot):>13s} {tot:6d}")


def trust(head, high, body, wall=0.0):
    """Client trust (scoring.json metrics.trust): 100 * prod(1 - s * max(0, rate - stock) / (100 - stock))."""
    out = 100.0
    for rate, s, stock in ((head, 1.0, 1.3), (high, 0.5, 2.6), (body, 0.25, 17.2), (wall, 1.0, 0.0)):
        out *= 1 - s * max(0.0, rate - stock) / (100 - stock)
    return out


def section_trust(rows, head_now, head_new):
    print("== 6. Client trust score of this netcode (published lie runs; head rates from ../trust-head)")
    lb, lh = lies(rows, "lie-body-jit"), lies(rows, "lie-high-jit")
    def rate(S, r):
        return 100.0 * sum(1 for s in S if r(s)) / len(S)
    b0, b1 = rate(lb, accepted), rate(lb, rule_zone(ZONE))
    h0, h1 = rate(lh, accepted), rate(lh, rule_zone(ZONE))
    print(f"  today:                     head {head_now:.1f} %, high {h0:.1f} %, body {b0:.1f} %  -> trust {trust(head_now, h0, b0):.1f}")
    print(f"  WalkClaimZone {ZONE} only:     head {head_now:.1f} %, high {h1:.1f} %, body {b1:.1f} %  -> trust {trust(head_now, h1, b1):.1f}")
    print(f"  GroundHeadDrop 1.0 only:   head {head_new:.1f} %, high {h0:.1f} %, body {b0:.1f} %  -> trust {trust(head_new, h0, b0):.1f}")
    print(f"  both:                      head {head_new:.1f} %, high {h1:.1f} %, body {b1:.1f} %  -> trust {trust(head_new, h1, b1):.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.expanduser("~/netbench-results"))
    ap.add_argument("--summaries", default="")
    ap.add_argument("--netcode", default="trunet19", help="label prefix of the netcode with TRUNET shot lines")
    ap.add_argument("--second", default="tustru", help="a second netcode with the same search, for more lie shots")
    ap.add_argument("--head", type=float, nargs=2, default=(12.6, 5.0), metavar=("NOW", "NEW"),
                    help="fake headshot rate today and with GroundHeadDrop 1.0 (from ../trust-head/analyze.py)")
    a = ap.parse_args()
    rows = newest(a.results, a.netcode)
    extra = newest(a.results, a.second) if a.second else {}
    print(f"{a.netcode}: {len(rows)} rows with logs; {a.second}: {len(extra)}")
    section1(rows)
    section2(rows, a.netcode)
    if extra:
        section2(extra, a.second)
    section_height(rows, extra)
    section3(rows, extra)
    if a.summaries:
        section4(a.summaries)
    section_trust(rows, *a.head)


if __name__ == "__main__":
    main()

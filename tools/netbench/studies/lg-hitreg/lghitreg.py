#!/usr/bin/env python3
"""Lightning Gun hit registration study: every shot a netcode still loses, with its cause.

lghitreg.py RESULTS [--slug trunet19] [--pu TRUUTComp_v19] [--summaries DIR] [--list] [--json OUT]

RESULTS holds NetBench run directories (<date>-<time>-<slug>-<row>, with run.txt, result.json, server.log,
client.log). For each lag-* and net-* LG row (body, head, miss) the newest run of the netcode with result.json,
map=DM-NetBench and secs=240 is read. Server lines "TRUNET shot" (one per enhanced-netcode LG shot) are paired in
order with the shooter's NBSHOT lines.

Losses:
  UNREG   the client saw a hit (bel=1), the server did not
  HLOST   the client saw a headshot (belh=1), the server dealt a body hit
  NOCLAIM the bench aimed on the target (head row: on the head), but the weapon's own client trace did not report it
  REV     miss rows: the first server trace hit, the time search removed it (not a loss, a ghost avoided)
  GHOST   miss rows: the server hit a target the client missed

Each loss gets one cause (first rule that matches, see cause()). --summaries DIR compares the published
unreg and lost-headshot counts per row with every other netcode (result.json only).
"""
import argparse
import collections
import glob
import json
import os
import re
import statistics
import sys

KV = re.compile(r'(\w+)=(\S+)')
ROW = re.compile(r'^((?:lag|net)-(?:body|head|miss)-[a-z0-9-]+?)-([sd]\d+)$')
HEAD_R = 9.0            # xPawn HeadRadius * HeadScale
HEAD_TOL = 1.45         # NewNet_SniperFire.TRUHeadTolerance (walking)
HEAD_TOL_AIR = 1.90     # TRUHeadToleranceAir (PHYS_Falling)
BODY_TOL = 2.0          # TRUBodyTolerance (uu)
BODY_TOL_AIR = 4.0      # TRUBodyToleranceAir
EYE_BOUND = 1250 ** 0.5  # TruHistory.IsReasonableFireStart, horizontal (uu)


def newest(results, slug, pu):
    out = {}
    for d in sorted(glob.glob(os.path.join(results, f"2026*-{slug}-*"))):
        try:
            rt = open(os.path.join(d, "run.txt")).read()
        except OSError:
            continue
        if f"pu={pu} " not in rt and f"pu={pu}\n" not in rt:
            continue
        if "map=DM-NetBench" not in rt or "secs=240" not in rt or not os.path.exists(os.path.join(d, "result.json")):
            continue
        label = os.path.basename(d).split(f"-{slug}-", 1)[1]
        if ROW.match(label):
            out[label] = d    # sorted by date: the newest wins
    return out


def lines(path, tag):
    out = []
    try:
        for ln in open(path, errors="replace"):
            if tag in ln:
                out.append(dict(KV.findall(ln.split(tag, 1)[1])))
    except OSError:
        pass
    return out


def run_info(d):
    info = dict(KV.findall(open(os.path.join(d, "run.txt")).read()))
    return info


def pair(sv, cl):
    """Server shot i <-> client shot i. Where the counts differ, pair by the time offset of the first shots."""
    if len(sv) == len(cl):
        return list(zip(sv, cl))
    off = statistics.median(float(s["t"]) - float(c["t"]) for s, c in zip(sv[:10], cl[:10]))
    out, j = [], 0
    for s in sv:
        best = None
        for k in range(j, min(j + 4, len(cl))):
            dt = abs(float(s["t"]) - float(cl[k]["t"]) - off)
            if dt < 0.3 and (best is None or dt < best[0]):
                best = (dt, k)
        if best:
            out.append((s, cl[best[1]]))
            j = best[1] + 1
        else:
            out.append((s, None))
    return out


def num(s, k, dflt=-1):
    try:
        return float(s.get(k, dflt))
    except ValueError:
        return dflt


def cause(kind, s, c, aim):
    """One cause per lost shot. Thresholds are the v15 defaults above."""
    rep, err, md, hd = s.get("rep"), num(s, "err"), num(s, "md"), num(s, "hd")
    vph, sph = s.get("vph"), s.get("sph")
    excess = num(s, "pdt") - num(s, "ping")
    cph = c.get("ph", "?") if c else "?"
    if kind == "UNREG":
        if rep == "0":
            return f"eye rejected (server traced from its own eye, client eye {int(err)} uu away)"
        if num(s, "ping") < 20 and excess > 60:
            return "first shots: ping not measured yet, rewind far above it"
        if excess > 120:
            return "rewind far longer than ping (stamp late, loss/burst)"
        if md < 0:
            return "no copy of the target to search"
        if aim == "head" and md <= 6:
            return "head aim: beam passed 2-6 uu over/beside the rewound cylinder (grazing the top)"
        if md <= 6:
            return "body: beam passed 2-6 uu beside the rewound cylinder"
        return f"beam {int(md)} uu from the rewound cylinder"
    if kind == "HLOST":
        air_now = vph == "2"
        air_cl = cph == "PHYS_Falling"
        lim = HEAD_R * (HEAD_TOL_AIR if air_now else HEAD_TOL)
        if s.get("hgate") == "1":
            return "head vetoed by body claim"
        if air_now != air_cl and cph != "?":
            return "target physics differ: client " + ("air" if air_cl else "ground") + ", server now " + ("air" if air_now else "ground")
        if hd < 0:
            return "head not checked (no head claim reached the check)"
        band = "air" if air_now else "ground"
        if hd < lim + 4:
            return f"{band}: server head estimate just past tolerance ({lim:.0f} uu < hd < {lim + 4:.0f})"
        return f"{band}: server head estimate far off (hd >= {lim + 4:.0f} uu)"
    if kind == "NOCLAIM":
        return "client weapon trace disagreed with the bench aim" + (" (head)" if s.get("bel") == "1" else " (body)")
    if kind in ("REV", "GHOST"):
        return f"{kind.lower()}: first server trace on the target, client missed by {c.get('gap', '?') if c else '?'} uu"
    return "?"


def classify(s, c, aim):
    res = s.get("res")
    if aim == "miss":
        return res if res in ("REV", "GHOST") else None
    if res == "UNREG":
        return "UNREG"
    if s.get("bel") != "1":
        return "NOCLAIM"
    if aim == "head":
        if s.get("belh") != "1":
            return "NOCLAIM"
        if s.get("head") != "1":
            return "HLOST"
    return None


def study(results, slug, pu):
    runs = newest(results, slug, pu)
    rows = collections.OrderedDict()
    events = []
    for label, d in sorted(runs.items()):
        m = ROW.match(label)
        row, aim = m.group(1), label.split("-")[1]
        sv = lines(os.path.join(d, "server.log"), "TRUNET shot")
        if not sv:
            continue
        cl = lines(os.path.join(d, "client.log"), "NBSHOT")
        r = rows.setdefault(row, collections.Counter())
        r["runs"] += 1
        r["shots"] += len(sv)
        for i, (s, c) in enumerate(pair(sv, cl)):
            r[s.get("res")] += 1
            if aim == "head" and s.get("head") == "1":
                r["headok"] += 1
            kind = classify(s, c, aim)
            if not kind:
                continue
            r[kind] += 1
            events.append({"row": row, "label": label, "idx": i + 1, "kind": kind, "cause": cause(kind, s, c, aim),
                           "s": s, "c": c or {}})
    return runs, rows, events


def summaries_table(sdir):
    """Published unreg / lost headshots per (netcode slug, row), summed over the repeats."""
    agg = collections.defaultdict(lambda: [0, 0, 0, 0])
    for d in sorted(glob.glob(os.path.join(sdir, "2026*"))):
        m = re.match(r'\d+-\d+-([a-z0-9]+)-((?:lag|net)-(?:body|head)-.*)$', os.path.basename(d))
        if not m:
            continue
        try:
            rt = open(os.path.join(d, "run.txt")).read()
            j = json.load(open(os.path.join(d, "result.json")))
        except (OSError, ValueError):
            continue
        if "map=DM-NetBench" not in rt or "secs=240" not in rt:
            continue
        rm = ROW.match(m.group(2))
        if not rm:
            continue
        key = (m.group(1), rm.group(1))
        sh = j.get("shots") or 0
        a = agg[key]
        a[0] += sh
        a[1] += round((j.get("unreg_pct") or 0) * sh / 100)
        hs = j.get("head_shots") or 0
        a[2] += hs
        a[3] += round((j.get("head_lost_pct") or 0) * hs / 100)
    return agg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results")
    ap.add_argument("--slug", default="trunet19")
    ap.add_argument("--pu", default="TRUUTComp_v19")
    ap.add_argument("--summaries")
    ap.add_argument("--list", action="store_true", help="print every lost shot")
    ap.add_argument("--json")
    a = ap.parse_args()

    runs, rows, events = study(a.results, a.slug, a.pu)
    print(f"{a.slug} ({a.pu}): {len(runs)} runs, {sum(r['shots'] for r in rows.values())} LG shots\n")
    print(f"{'row':22s} {'runs':>4s} {'shots':>6s} {'UNREG':>6s} {'HLOST':>6s} {'NOCLM':>6s} {'REV':>5s} {'GHOST':>6s} {'TOL':>5s} {'FIX':>5s}")
    tot = collections.Counter()
    for row, r in rows.items():
        tot.update(r)
        print(f"{row:22s} {r['runs']:4d} {r['shots']:6d} {r['UNREG']:6d} {r['HLOST']:6d} {r['NOCLAIM']:6d} {r['REV']:5d} {r['GHOST']:6d} {r['TOL']:5d} {r['FIX']:5d}")
    print(f"{'total':22s} {tot['runs']:4d} {tot['shots']:6d} {tot['UNREG']:6d} {tot['HLOST']:6d} {tot['NOCLAIM']:6d} {tot['REV']:5d} {tot['GHOST']:6d} {tot['TOL']:5d} {tot['FIX']:5d}")

    print("\nCauses (count, kind, cause):")
    cc = collections.Counter((e["kind"], e["cause"]) for e in events)
    for kind in ("UNREG", "HLOST", "NOCLAIM", "GHOST", "REV"):
        for (k, why), n in sorted(cc.items(), key=lambda x: -x[1]):
            if k == kind:
                print(f"  {n:4d}  {k:7s} {why}")

    # field distributions behind the causes
    def dist(name, vals):
        if vals:
            q = statistics.quantiles(vals, n=4) if len(vals) > 1 else [vals[0]] * 3
            print(f"  {name:44s} n={len(vals):3d} min={min(vals):.0f} q1={q[0]:.0f} med={q[1]:.0f} q3={q[2]:.0f} max={max(vals):.0f}")
    print("\nDistributions:")
    un = [e for e in events if e["kind"] == "UNREG"]
    dist("UNREG rep=1: md (uu, beam to cylinder)", [num(e["s"], "md") for e in un if e["s"].get("rep") == "1"])
    dist("UNREG rep=0: err (uu, client eye to server eye)", [num(e["s"], "err") for e in un if e["s"].get("rep") == "0"])
    dist("UNREG rep=0: md", [num(e["s"], "md") for e in un if e["s"].get("rep") == "0"])
    dist("UNREG: pdt - ping (ms)", [num(e["s"], "pdt") - num(e["s"], "ping") for e in un])
    dist("UNREG: shot index in run", [e["idx"] for e in un])
    hl = [e for e in events if e["kind"] == "HLOST"]
    dist("HLOST ground: hd (uu)", [num(e["s"], "hd") for e in hl if e["s"].get("vph") != "2"])
    dist("HLOST air: hd (uu)", [num(e["s"], "hd") for e in hl if e["s"].get("vph") == "2"])
    dist("HLOST: target speed vv", [num(e["s"], "vv") for e in hl])
    allsh = []
    for label, d in runs.items():
        if "-head-" in label:
            allsh += [s for s in lines(os.path.join(d, "server.log"), "TRUNET shot") if s.get("belh") == "1" and s.get("head") == "1"]
    dist("registered headshots with tolerance: hd", [num(s, "hd") for s in allsh if num(s, "hd") >= 0])
    print(f"  registered headshots: {len(allsh)}, by stock check (hd=-1): {sum(1 for s in allsh if num(s, 'hd') < 0)}, "
          f"by time search (hfix!=0): {sum(1 for s in allsh if s.get('hfix') not in ('0', None))}")
    rep0 = collections.Counter()
    for label, d in runs.items():
        for s in lines(os.path.join(d, "server.log"), "TRUNET shot"):
            rep0[(s.get("rep"), s.get("res"))] += 1
    print("\nrep (client eye used) x res, all rows:", dict(sorted(rep0.items())))

    if a.list:
        print("\nLost shots:")
        for e in events:
            s, c = e["s"], e["c"]
            print(f"  {e['label']:22s} #{e['idx']:<3d} {e['kind']:7s} " + " ".join(f"{k}={s[k]}" for k in
                  "t ping pdt rep err bel belh first fix res head hfix hd md dist sv sph vv vph".split() if k in s)
                  + f" | cl ph={c.get('ph', '?')} tv={c.get('tv', '?')} gap={c.get('gap', '?')} :: {e['cause']}")

    if a.summaries:
        agg = summaries_table(a.summaries)
        ncs = sorted({k[0] for k in agg})
        for title, idx in (("unregistered hits (unreg / shots)", (1, 0)), ("lost headshots (lost / head shots)", (3, 2))):
            print(f"\nPublished {title}, all repeats summed:")
            rws = sorted({k[1] for k in agg if idx[0] == 1 or "-head-" in k[1]})
            print(f"{'row':18s}" + "".join(f"{n[:9]:>10s}" for n in ncs))
            for rw in rws:
                ln = f"{rw:18s}"
                for n in ncs:
                    v = agg.get((n, rw))
                    ln += f"{(str(v[idx[0]]) + '/' + str(v[idx[1]])) if v and v[idx[1]] else '-':>10s}"
                print(ln)

    if a.json:
        json.dump({"rows": rows, "events": [{k: e[k] for k in ("label", "idx", "kind", "cause", "s", "c")} for e in events]},
                  open(a.json, "w"), indent=1)


if __name__ == "__main__":
    sys.exit(main())

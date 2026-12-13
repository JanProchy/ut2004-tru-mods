#!/usr/bin/env python3
"""Export and compare NetBench results across runs, sets and netcodes (docs/netbench/universal-benchmark.md).

  export.py rows    [--csv FILE] PATH...                     one row per run x metric (JSON lines on stdout or CSV)
  export.py compare [--anchor NETCODE] [--ignore K,K] [--metric PREFIX] [--json] PATH...

PATH: a run directory (run.txt + result.json), a set directory (status.json) or a directory of runs
(e.g. ~/netbench-results). Runs of every bench version are read: schema-2 results (bench t21+) carry the weapon
metrics, older ones the LG headline fields (base.*). Each run gets the conditions of wmetrics.conditions(); runs
compare when their conditions are equal apart from the seeds (and the keys given with --ignore, e.g. bench,secs).

compare pools the repeats of each netcode per condition: rates (unit %) as k/n with a Wilson interval, other metrics
as the mean of the runs (t interval over the runs, the run's own interval for a single run). The difference to the
anchor netcode (default: stock) gets a normal-approximation 95 % interval; * marks an interval that excludes 0."""
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status  # noqa: E402
import wmetrics  # noqa: E402

COLS = ["run", "set", "label", "netcode", "netcode_name", "scenario_id", "cond_fp", "weapon", "aim", "net", "shooter", "target",
        "tick", "bench", "seed", "move_seed", "secs", "metric", "v", "lo", "hi", "n", "unit"]
T975 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 15: 2.13, 20: 2.09, 30: 2.04}


def t975(df):
    return T975.get(df) or next((v for k, v in sorted(T975.items()) if k >= df), 1.96)


def find_runs(paths):
    seen = []
    for p in map(Path, paths):
        if (p / "run.txt").exists():
            cands = [(p, None)]
        elif (p / "status.json").exists():
            st = json.loads((p / "status.json").read_text())
            cands = [(Path(r["dir"]), st.get("set_id")) for r in st.get("runs", []) if r.get("dir")]
        else:
            cands = [(q, None) for q in sorted(p.iterdir()) if (q / "run.txt").exists()]
        for d, s in cands:
            if (d / "result.json").exists() and d not in [x[0] for x in seen]:
                seen.append((d, s))
    return seen


def netcode_of(info):
    if info.get("mode") == "stock":
        return "stock", "Stock"
    pu = info.get("pu", "")
    name = status.NETCODE.get(pu) or status.NETCODE.get(pu.split(".")[0]) or pu
    var = pu.split("__", 1)[1] if "__" in pu else ""
    return pu.split(".")[0].split("__")[0] + (f"__{var}" if var else ""), name


def base_metrics(r):
    """The headline fields every bench version writes, as metrics (LG runs before t21 have only these)."""
    M = {}
    def ci(k):
        c = r.get(k)
        return (c[0], c[1]) if isinstance(c, list) and len(c) == 2 else (None, None)
    if r.get("unreg_pct") is not None:
        M["base.unreg_pct"] = {"v": r["unreg_pct"], "lo": ci("unreg_ci")[0], "hi": ci("unreg_ci")[1], "n": r.get("shots"), "unit": "%"}
    if r.get("ghost_pct") is not None:
        M["base.ghost_pct"] = {"v": r["ghost_pct"], "lo": ci("ghost_ci")[0], "hi": ci("ghost_ci")[1], "n": r.get("shots"), "unit": "%"}
    if r.get("head_lost_pct") is not None:
        M["base.head_lost_pct"] = {"v": r["head_lost_pct"], "lo": ci("head_lost_ci")[0], "hi": ci("head_lost_ci")[1],
                                   "n": r.get("head_shots"), "unit": "%"}
    if r.get("snaps_min") is not None:
        M["base.snaps_min"] = {"v": r["snaps_min"], "lo": ci("snaps_ci")[0], "hi": ci("snaps_ci")[1], "n": None, "unit": "/min"}
    for k, u in (("ping_ms", "ms"), ("tick", "Hz"), ("client_fps", "fps")):
        if r.get(k) is not None:
            M[f"base.{k}"] = {"v": r[k], "lo": None, "hi": None, "n": None, "unit": u}
    return M


def rows(paths):
    out = []
    for d, set_id in find_runs(paths):
        r = json.loads((d / "result.json").read_text())
        info = wmetrics.run_info(d)
        if r.get("schema") == 2:
            cond, sid, fp = r["cond"], r["scenario_id"], r["cond_fp"]
            metrics = dict(r["w"]["metrics"])
        else:
            prof = {"id": info.get("weapon") or "lg"}
            cond, sid, fp = wmetrics.conditions(d, prof, info.get("aim", "body"))
            metrics = {}
        metrics.update(base_metrics(r))
        nk, nn = netcode_of(info)
        for name, m in metrics.items():
            out.append({"run": d.name, "set": set_id or "", "label": info.get("label", ""), "netcode": nk, "netcode_name": nn,
                        "scenario_id": sid, "cond_fp": fp, **{k: cond.get(k, "") for k in ("weapon", "aim", "net", "shooter",
                        "target", "tick", "bench", "seed", "move_seed", "secs")}, "metric": name, "v": m.get("v"), "lo": m.get("lo"),
                        "hi": m.get("hi"), "n": m.get("n"), "mins": m.get("mins"), "unit": m.get("unit", ""), "_cond": cond})
    return out


def pool(rs):
    """One estimate (v, lo, hi, runs) of a metric over the repeats rs (rows of one netcode and condition)."""
    vs = [r for r in rs if r["v"] is not None]
    if not vs:
        return None
    if vs[0]["unit"] == "%" and all(r["n"] for r in vs):
        k = sum(round(r["v"] * r["n"] / 100) for r in vs)
        n = sum(r["n"] for r in vs)
        lo, hi = wmetrics.wilson(k, n)
        return {"v": round(100 * k / n, 2), "lo": round(100 * lo, 2), "hi": round(100 * hi, 2), "runs": len(vs), "n": n}
    if len(vs) == 1:
        r = vs[0]
        return {"v": r["v"], "lo": r["lo"], "hi": r["hi"], "runs": 1, "n": r["n"], **({"mins": r["mins"]} if r.get("mins") else {})}
    if vs[0]["unit"] == "/min":
        # event rates: pool the counts over the summed exposure (minutes from wmetrics.m_count, or inverted from its range)
        z, ks, ms = 1.96, [], []
        for r in vs:
            k, mins = r["n"], r.get("mins")
            if not mins and k is not None and r["hi"]:
                mins = (k + z * z / 2 + z * math.sqrt(k + z * z / 4)) / r["hi"]
            if k is None or not mins:
                break
            ks.append(k)
            ms.append(mins)
        else:
            k, mins = sum(ks), sum(ms)
            h = z * math.sqrt(k + z * z / 4)
            return {"v": round(k / mins, 2), "lo": round(max(0.0, k + z * z / 2 - h) / mins, 2), "hi": round((k + z * z / 2 + h) / mins, 2),
                    "runs": len(vs), "n": k, "mins": round(mins, 3)}
    xs = [r["v"] for r in vs]
    m, sd = statistics.mean(xs), statistics.stdev(xs)
    h = t975(len(xs) - 1) * sd / math.sqrt(len(xs))
    n = sum(r["n"] for r in vs) if all(r["n"] is not None for r in vs) else None   # summed, so a second run doesn't hide the sample size
    return {"v": round(m, 3), "lo": round(m - h, 3), "hi": round(m + h, 3), "runs": len(xs), "n": n}


def se(p):
    return None if p is None or p["lo"] is None or p["hi"] is None else (p["hi"] - p["lo"]) / (2 * 1.96)


def compare(paths, anchor="stock", ignore=(), prefix=""):
    rs = [r for r in rows(paths) if r["metric"].startswith(prefix)]
    drop = set(ignore) | {"seed", "move_seed"}
    key = lambda r: tuple(sorted((k, v) for k, v in r["_cond"].items() if k not in drop))
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    names = {}
    for r in rs:
        groups[key(r)][r["metric"]][r["netcode"]].append(r)
        names[r["netcode"]] = r["netcode_name"]
    out = []
    for ck, mets in groups.items():
        cond = dict(ck)
        for metric, by_nc in sorted(mets.items()):
            est = {nc: pool(v) for nc, v in by_nc.items()}
            a = est.get(anchor)
            for nc, p in sorted(est.items(), key=lambda x: (x[0] != anchor, x[0])):
                if p is None:
                    continue
                row = {"cond": cond, "metric": metric, "unit": by_nc[nc][0]["unit"], "netcode": nc, "netcode_name": names[nc], **p}
                if a is not None and nc != anchor:
                    d = p["v"] - a["v"]
                    s1, s2 = se(p), se(a)
                    row["diff"] = round(d, 3)
                    if s1 is not None and s2 is not None:
                        h = 1.96 * math.hypot(s1, s2)
                        row["diff_lo"], row["diff_hi"] = round(d - h, 3), round(d + h, 3)
                        row["sig"] = not (d - h <= 0 <= d + h)
                out.append(row)
    return out


def print_compare(res, anchor):
    last = None
    for r in res:
        c = r["cond"]
        head = f"{c.get('weapon')}.{c.get('aim')}.{c.get('net')}.{c.get('shooter')}.{c.get('target')}.{c.get('tick')}  [{c.get('bench')}]"
        if head != last:
            print(f"\n== {head}")
            last = head
        ci = f" [{r['lo']}, {r['hi']}]" if r.get("lo") is not None else ""
        dd = ""
        if "diff" in r:
            dd = f"  vs {anchor}: {r['diff']:+}"
            if "diff_lo" in r:
                dd += f" [{r['diff_lo']}, {r['diff_hi']}]{' *' if r.get('sig') else ''}"
        print(f"  {r['metric']:24s} {r['netcode_name'][:22]:22s} {r['v']} {r['unit']}{ci} (runs {r['runs']}){dd}")


def main(argv):
    if len(argv) < 2 or argv[1] not in ("rows", "compare"):
        print(__doc__)
        return 2
    cmd, args = argv[1], argv[2:]
    opt = {}
    paths = []
    it = iter(args)
    for a in it:
        if a in ("--csv", "--anchor", "--ignore", "--metric"):
            opt[a] = next(it)
        elif a == "--json":
            opt[a] = True
        else:
            paths.append(a)
    if cmd == "rows":
        rs = rows(paths)
        if "--csv" in opt:
            with open(opt["--csv"], "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
                w.writeheader()
                w.writerows(rs)
            print(f"{len(rs)} rows -> {opt['--csv']}", file=sys.stderr)
        else:
            for r in rs:
                print(json.dumps({k: r[k] for k in COLS}))
        return 0
    anchor = opt.get("--anchor", "stock")
    res = compare(paths, anchor, [k for k in opt.get("--ignore", "").split(",") if k], opt.get("--metric", ""))
    if opt.get("--json"):
        print(json.dumps(res, indent=1))
    else:
        print_compare(res, anchor)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
"""Pools lying-client runs (aim=lie-body, lie-high, lie-head, lie-wall; bench TRUNetBench_t22+)
and writes the LIE data block into docs/netbench-showcase.html for the Client trust tab.

  showcase-lie.py [--suite NAME] [--results DIR] [--html FILE] [--since YYYYMMDD-HHMM] [--weapons-json FILE] [--dry]

Scans DIR (and any extra directories passed as positional args) for run dirs containing run.txt
and result.json with aim_lie set. Pools shots, server hits, server headshots, local trace checks,
and per-gap lie_bins per (netcode, aim_lie), keeping the latest eligible run per netcode and std1 row.

Bench version hygiene: a run counts for a test only when its bench (run.txt pb=TRUNetBench_t<N>) is at least
LIE_MIN_BENCH[test] (suite.py; one line per test). Results of older benches are never pooled with newer ones and never
shown: a cell that has only older runs is left out of netcodes[key] and listed in netcodes[key]["pending"][test] =
{"status": "rerun-pending", "label": ..., "min_bench": N, "excluded_runs": k, "excluded_bench": ["t22" | "unknown", ..]}.
The Client trust table and the trust score pool Lightning Gun runs only (run.txt weapon=lg, suite rows lie-*-jit);
other weapons (suite rows lie-*-shock-s*, lie-*-sniper-s*) go to LIE.weapons = {key: {weapon: {test: cell}}} for the
tab's Other weapons table (build.py of ut2004-server strips admin-only netcodes from LIE.netcodes and LIE.weapons) and,
with --weapons-json, to FILE.
"""
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suite as S  # noqa: E402

HTML = Path(__file__).resolve().parents[2] / "docs/netbench-showcase.html"
LIE_RE = re.compile(r"/\* LIE:BEGIN[^\n]*\*/\n.*?\n/\* LIE:END \*/", re.S)
AIMS = ("head", "high", "body", "wall")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


LIE_MIN_BENCH = S.LIE_MIN_BENCH


def pool(latest: dict) -> dict:
    """{(key, aim_lie): pooled counts} over the chosen runs."""
    agg = defaultdict(lambda: {"runs": 0, "shots": 0, "hits": 0, "heads": 0, "ver": 0,
                               "attempts": 0, "verification_n": 0, "sources": [],
                               "bins": defaultdict(lambda: [0, 0, 0])})
    for (k, lk, *_rest), (dn, info, res) in latest.items():
        lb = (res.get("w") or {}).get("lie_bins") or {}
        shots = sum(b["shots"] for b in lb.values())
        if not shots:
            continue
        a = agg[(k, lk)]
        a["runs"] += 1
        a["shots"] += shots
        a["hits"] += sum(b["hits"] for b in lb.values())
        a["heads"] += sum(b["heads"] for b in lb.values())
        attempts = res["shots"]
        a["attempts"] += attempts
        a["sources"].append({"stamp": dn[:15], "seed": int(info["seed"]), "bench": info["pb"]})
        vp = res.get("lie_verified_pct")
        if vp is not None:
            a["ver"] += round(attempts * vp / 100.0)
            a["verification_n"] += attempts
        for bk, bv in lb.items():
            b = a["bins"][bk]
            b[0] += int(bv.get("shots") or 0)
            b[1] += int(bv.get("hits") or 0)
            b[2] += int(bv.get("heads") or 0)
    return agg


def entry(a: dict, lk: str) -> dict:
    n = a["shots"]
    cnt = a["heads"] if lk == "head" else a["hits"]
    lo, hi = wilson(cnt, n)
    bins_out = {}
    for bk in sorted(a["bins"], key=lambda x: int(x)):
        bn, bh, bhd = a["bins"][bk]
        bc = bhd if lk == "head" else bh
        blo, bhi = wilson(bc, bn)
        bins_out[bk] = [bn, bc, round(100.0 * bc / bn, 1) if bn else 0.0,
                        round(100.0 * blo, 1), round(100.0 * bhi, 1)]
    e = {
        "runs": a["runs"],
        "shots": n,
        "count": cnt,
        "rate": round(100.0 * cnt / n, 1),
        "ci": [round(100.0 * lo, 1), round(100.0 * hi, 1)],
        "attempts": a["attempts"],
        "sources": a["sources"],
        "ver": round(100.0 * a["ver"] / a["attempts"], 1) if a["verification_n"] == a["attempts"] else None,
        "bins": bins_out,
    }
    # Descriptive quality flag only. Do not remove shots or infer the cause.
    if lk == "body":
        gaps = list(bins_out)
        for near, far in zip(gaps, gaps[1:]):
            if bins_out[far][3] > bins_out[near][4]:
                e["warning"] = (f"Registration rises from {near} to {far} UU with disjoint intervals. "
                                "Check timing, movement and shot pairing before interpreting the curve.")
                break
    if lk == "head":
        e["body_rate"] = round(100.0 * a["hits"] / n, 1)
    return e


def scan(dirs: list[Path], since: str, lineup: list[dict], suite: dict | None = None) -> dict:
    suite = suite or S.load_suite()
    ids = {r["id"] for r in suite["rows"] if r["part"] == "trust"}
    old = {}
    chosen = S.selected_runs(dirs, ids, since, lineup, old, suite)
    latest = {(key, res["aim_lie"], info["weapon"], rid): (dn, info, res)
              for (key, rid), (dn, info, res) in chosen.items()}

    # Client trust table: Lightning Gun only. Other weapons: by_weapon.
    agg = pool({s: v for s, v in latest.items() if s[2] == "lg"})
    by_nc = {}
    order = [n["key"] for n in lineup]
    keys = {k for k, _ in agg} | {k for k, _ in old}
    all_keys = sorted(keys, key=lambda k: (order.index(k) if k in order else 999, k))
    for k in all_keys:
        row = {}
        for lk in AIMS:
            a = agg.get((k, lk))
            if a and a["shots"]:
                row[lk] = entry(a, lk)
            elif (k, lk) in old:
                vs = old[(k, lk)]
                row.setdefault("pending", {})[lk] = {
                    "status": "rerun-pending",
                    "label": S.lie_pending_label(lk, vs),
                    "min_bench": LIE_MIN_BENCH[lk],
                    "excluded_runs": len(vs),
                    "excluded_bench": [S.bench_label(v) for v in sorted(set(vs))],
                }
        if row:
            by_nc[k] = row

    by_weapon = {}
    for wpn in sorted({s[2] for s in latest} - {"lg"}):
        wagg = pool({s: v for s, v in latest.items() if s[2] == wpn})
        for (k, lk), a in wagg.items():
            if a["shots"]:
                by_weapon.setdefault(k, {}).setdefault(wpn, {})[lk] = entry(a, lk)

    lg = list(agg.values())
    return {"netcodes": by_nc, "by_weapon": by_weapon,
            "total_runs": sum(a["runs"] for a in lg), "total_shots": sum(a["shots"] for a in lg)}


def main(argv: list[str]) -> int:
    opt = {"--suite": S.DEFAULT, "--results": str(S.RESULTS), "--html": str(HTML), "--since": "", "--weapons-json": ""}
    extra, dry = [], False
    it = iter(argv[1:])
    for a in it:
        if a in opt:
            opt[a] = next(it)
        elif a == "--dry":
            dry = True
        elif not a.startswith("-"):
            extra.append(Path(a))
        else:
            print(f"unknown option: {a}", file=sys.stderr)
            return 2

    dirs = extra if extra else [Path(opt["--results"])]
    suite = S.load_suite(opt["--suite"])
    lineup = S.publication_lineup(Path(opt["--html"]), suite)
    data = scan(dirs, opt["--since"], lineup, suite)
    print(f"showcase-lie: {len(data['netcodes'])} netcodes, {data['total_runs']} runs, {data['total_shots']} shots")
    for k, row in data["netcodes"].items():
        parts = [f"{lk}={row[lk]['rate']}% ({row[lk]['count']}/{row[lk]['shots']})" for lk in AIMS if lk in row]
        parts += [f"{lk}=PENDING ({p['excluded_runs']} run(s) of bench {','.join(p['excluded_bench'])} left out)"
                  for lk, p in row.get("pending", {}).items()]
        print(f"  {k:20s} " + "  ".join(parts))
        if row.get("body", {}).get("warning"):
            print(f"    {row['body']['warning']}", file=sys.stderr)
    for k, ws in data["by_weapon"].items():
        for wpn, row in ws.items():
            parts = [f"{lk}={row[lk]['rate']}% ({row[lk]['count']}/{row[lk]['shots']})" for lk in AIMS if lk in row]
            print(f"  {k:20s} [{wpn}] " + "  ".join(parts))

    by_weapon = data.pop("by_weapon")
    data["weapons"] = by_weapon
    if opt["--weapons-json"]:
        Path(opt["--weapons-json"]).write_text(json.dumps({"min_bench": LIE_MIN_BENCH, "netcodes": by_weapon}, indent=1))
        print(f"wrote {opt['--weapons-json']}")
    if dry:
        return 0
    if not data["netcodes"]:
        sys.exit(f"No eligible {suite['name']} trust results or pending tests. Refusing to reuse stale data.")
    html_path = Path(opt["--html"])
    s = html_path.read_text()
    block = f"/* LIE:BEGIN generated by tools/netbench/showcase-lie.py */\nconst LIE = {json.dumps(data, separators=(',', ':'))};\n/* LIE:END */"
    if not LIE_RE.search(s):
        print(f"ERROR: LIE:BEGIN/END markers not found in {html_path}", file=sys.stderr)
        return 1
    html_path.write_text(LIE_RE.sub(lambda _: block, s, count=1))
    print(f"updated {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

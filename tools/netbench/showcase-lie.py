#!/usr/bin/env python3
"""Pools lying-client runs (aim=lie-body, lie-high, lie-head, lie-wall; bench TRUNetBench_t22+)
and writes the LIE data block into docs/netbench-showcase.html for the Client trust tab.

  showcase-lie.py [--results DIR] [--html FILE] [--since YYYYMMDD-HHMM] [--dry]

Scans DIR (and any extra directories passed as positional args) for run dirs containing run.txt
and result.json with aim_lie set. Pools shots, server hits, server headshots, verified spoofs,
and per-gap lie_bins per (netcode, aim_lie), keeping the latest run per (netcode, aim_lie, seed, netem).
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
AIMS = ("head", "high", "body", "eye", "wall")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def parse_run_txt(p: Path) -> dict:
    txt = p.read_text(errors="replace")
    out = {}
    for k in ("label", "mode", "aim", "secs", "seed", "tick", "pu", "pb", "weapon", "date"):
        m = re.search(rf"\b{k}=(\S+)", txt)
        if m:
            out[k] = m.group(1)
    m = re.search(r"\bnetem=(.*?)\s+seed=", txt)
    out["netem"] = m.group(1).strip() if m else ""
    return out


def netcode_key(info: dict, lineup_keys: set[str]) -> str:
    if info.get("mode") == "stock" or not info.get("pu"):
        return "stock"
    pu = info["pu"]
    # match lineup.json key convention: package without mutator class, config variant (__suffix) kept
    if "." in pu:
        pkg, rest = pu.split(".", 1)
        suf = ("__" + rest.split("__", 1)[1]) if "__" in rest else ""
        k = pkg + suf
    else:
        k = pu
    if k in lineup_keys:
        return k
    return k


def scan(dirs: list[Path], since: str, lineup: list[dict]) -> dict:
    lineup_keys = {n["key"] for n in lineup}
    latest = {}  # (key, aim_lie, seed, netem) -> (dir_name, info, res)
    for root in dirs:
        if not root.exists():
            continue
        for rp in sorted(root.rglob("result.json")):
            d = rp.parent
            if since and d.name[:len(since)] < since:
                continue
            rt = d / "run.txt"
            if not rt.exists():
                continue
            try:
                res = json.loads(rp.read_text())
            except Exception:
                continue
            lk = res.get("aim_lie")
            if lk not in AIMS:
                continue
            info = parse_run_txt(rt)
            k = netcode_key(info, lineup_keys)
            slot = (k, lk, info.get("seed", "1"), info.get("netem", ""))
            prev = latest.get(slot)
            if prev is None or d.name > prev[0]:
                latest[slot] = (d.name, info, res)

    # Pool by (netcode_key, aim_lie)
    agg = defaultdict(lambda: {"runs": 0, "shots": 0, "hits": 0, "heads": 0, "ver": 0,
                               "bins": defaultdict(lambda: [0, 0, 0])})
    for (k, lk, _seed, _netem), (_dn, _info, res) in latest.items():
        a = agg[(k, lk)]
        lb = (res.get("w") or {}).get("lie_bins") or {}
        if lb:
            shots = sum(int(bv.get("shots") or 0) for bv in lb.values())
            hits = sum(int(bv.get("hits") or 0) for bv in lb.values())
            heads = sum(int(bv.get("heads") or 0) for bv in lb.values())
        else:
            shots = int(res.get("shots") or 0)
            hits = int(res.get("hits") or 0)
            heads = int(res.get("head_hits") or 0)
        vp = res.get("lie_verified_pct")
        a["runs"] += 1
        a["shots"] += shots
        a["hits"] += min(hits, shots)
        a["heads"] += min(heads, shots)
        if vp is not None:
            a["ver"] += round(shots * vp / 100.0)
        for bk, bv in ((res.get("w") or {}).get("lie_bins") or {}).items():
            b = a["bins"][bk]
            b[0] += int(bv.get("shots") or 0)
            b[1] += int(bv.get("hits") or 0)
            b[2] += int(bv.get("heads") or 0)

    by_nc = {}
    order = [n["key"] for n in lineup]
    all_keys = sorted({k for k, _ in agg}, key=lambda k: order.index(k) if k in order else 999)
    for k in all_keys:
        row = {}
        for lk in AIMS:
            a = agg.get((k, lk))
            if not a or not a["shots"]:
                continue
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
            entry = {
                "runs": a["runs"],
                "shots": n,
                "count": cnt,
                "rate": round(100.0 * cnt / n, 1),
                "ci": [round(100.0 * lo, 1), round(100.0 * hi, 1)],
                "ver": round(100.0 * a["ver"] / n, 1),
                "bins": bins_out,
            }
            if lk == "head":
                entry["body_rate"] = round(100.0 * a["hits"] / n, 1)
            row[lk] = entry
        if row:
            by_nc[k] = row

    return {"netcodes": by_nc, "total_runs": sum(a["runs"] for a in agg.values()),
            "total_shots": sum(a["shots"] for a in agg.values())}


def main(argv: list[str]) -> int:
    opt = {"--results": str(S.RESULTS), "--html": str(HTML), "--since": ""}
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
    lineup = S.load_lineup()
    data = scan(dirs, opt["--since"], lineup)
    print(f"showcase-lie: {len(data['netcodes'])} netcodes, {data['total_runs']} runs, {data['total_shots']} shots")
    for k, row in data["netcodes"].items():
        parts = [f"{lk}={row[lk]['rate']}% ({row[lk]['count']}/{row[lk]['shots']})" for lk in AIMS if lk in row]
        print(f"  {k:20s} " + "  ".join(parts))

    if dry or not data["total_runs"]:
        return 0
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

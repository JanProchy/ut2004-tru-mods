#!/usr/bin/env python3
"""Pools inbound/asymmetric netem runs (netem_in set in run.txt; labels ending in
in-body-const, in-body-sym, in-body-asym, in-head-sym, in-head-asym) and writes the
INGRESS data block into docs/netbench-showcase.html for the Inbound / Asym tab.

  showcase-ingress.py [--results DIR] [--html FILE] [--since YYYYMMDD-HHMM] [--dry]
"""
import argparse
import json
import math
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suite as S  # noqa: E402

HTML = Path(__file__).resolve().parents[2] / "docs/netbench-showcase.html"
ING_RE = re.compile(r"/\* INGRESS:BEGIN[^\n]*\*/\n.*?\n/\* INGRESS:END \*/", re.S)
PROFILES = ("in-body-const", "in-body-sym", "in-body-asym", "in-head-sym", "in-head-asym")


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
    m = re.search(r"\bnetem_in=(.*?)(?:\s+target_in=|\n|$)", txt)
    out["netem_in"] = m.group(1).strip() if m else ""
    return out


def netcode_key(info: dict) -> str:
    if info.get("mode") == "stock" or not info.get("pu"):
        return "stock"
    pu = info["pu"]
    if "." in pu:
        pkg, rest = pu.split(".", 1)
        suf = ("__" + rest.split("__", 1)[1]) if "__" in rest else ""
        return pkg + suf
    return pu


def match_profile(label: str) -> str | None:
    for p in PROFILES:
        if label.endswith("-" + p):
            return p
    return None


def scan(dirs: list[Path], since: str, lineup: list[dict]) -> dict:
    latest = {}  # (key, profile, seed) -> (dir_name, info, res)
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
            info = parse_run_txt(rt)
            if not info.get("netem_in"):
                continue
            prof = match_profile(info.get("label", ""))
            if not prof:
                continue
            try:
                res = json.loads(rp.read_text())
            except Exception:
                continue
            if not res.get("shots"):
                continue
            k = netcode_key(info)
            slot = (k, prof, info.get("seed", "1"))
            prev = latest.get(slot)
            if prev is None or d.name > prev[0]:
                latest[slot] = (d.name, info, res)

    agg = defaultdict(lambda: {"runs": 0, "shots": 0, "unreg": 0, "head_shots": 0, "head_lost": 0, "pings": []})
    for (k, prof, _seed), (_dn, _info, res) in latest.items():
        a = agg[(k, prof)]
        shots = int(res.get("shots") or 0)
        hits = min(int(res.get("hits") or 0), shots)
        a["runs"] += 1
        a["shots"] += shots
        a["unreg"] += max(0, shots - hits)
        hs = res.get("head_shots")
        hl = res.get("head_lost_pct")
        if hs and hl is not None:
            a["head_shots"] += int(hs)
            a["head_lost"] += round(int(hs) * float(hl) / 100.0)
        if res.get("ping_ms") is not None:
            a["pings"].append(float(res["ping_ms"]))

    order = [n["key"] for n in lineup]
    all_keys = sorted({k for k, _ in agg}, key=lambda k: order.index(k) if k in order else 999)
    by_nc = {}
    total_runs = 0
    total_shots = 0
    for k in all_keys:
        row = {}
        for prof in PROFILES:
            a = agg.get((k, prof))
            if not a or a["shots"] <= 0:
                continue
            lo, hi = wilson(a["unreg"], a["shots"])
            entry = {
                "runs": a["runs"],
                "shots": a["shots"],
                "unreg": round(100.0 * a["unreg"] / a["shots"], 1),
                "ci": [round(100.0 * lo, 1), round(100.0 * hi, 1)],
                "ping": round(sum(a["pings"]) / len(a["pings"])) if a["pings"] else None,
            }
            if a["head_shots"] > 0:
                hlo, hhi = wilson(a["head_lost"], a["head_shots"])
                entry["hl"] = round(100.0 * a["head_lost"] / a["head_shots"], 1)
                entry["hl_ci"] = [round(100.0 * hlo, 1), round(100.0 * hhi, 1)]
            row[prof] = entry
            total_runs += a["runs"]
            total_shots += a["shots"]
        if row:
            by_nc[k] = row

    return {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "netcodes": by_nc,
        "total_runs": total_runs,
        "total_shots": total_shots,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(Path.home() / "netbench-results"))
    ap.add_argument("--html", default=str(HTML))
    ap.add_argument("--since", default="")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("extra", nargs="*")
    args = ap.parse_args()

    lineup = S.load_lineup()
    dirs = [Path(args.results)] + [Path(x) for x in args.extra]
    data = scan(dirs, args.since, lineup)

    print(f"showcase-ingress: {len(data['netcodes'])} netcodes, {data['total_runs']} runs, {data['total_shots']} shots")
    for k, row in data["netcodes"].items():
        parts = []
        for p in PROFILES:
            e = row.get(p)
            if not e:
                continue
            s = f"{p.removeprefix('in-')}={e['unreg']}%"
            if "hl" in e:
                s += f" (hl={e['hl']}%)"
            parts.append(s)
        print(f"  {k:<22} " + "  ".join(parts))

    if args.dry:
        return

    hp = Path(args.html)
    html = hp.read_text()
    block = (
        "/* INGRESS:BEGIN generated by tools/netbench/showcase-ingress.py */\n"
        f"const INGRESS = {json.dumps(data, separators=(',', ':'))};\n"
        "/* INGRESS:END */"
    )
    if not ING_RE.search(html):
        sys.exit(f"INGRESS markers not found in {hp}")
    hp.write_text(ING_RE.sub(lambda _: block, html, count=1))
    print(f"updated {hp}")


if __name__ == "__main__":
    main()

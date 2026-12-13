#!/usr/bin/env python3
"""Pools symmetric high-ping runs (~100 ms & ~150 ms RTT: lag-*-100-s1, lag-*-150-s1)
and writes the HIGHPING data block into docs/netbench-showcase.html for the High Ping tab
and the Results ranking.

  showcase-highping.py [--results DIR] [--html FILE] [--since YYYYMMDD-HHMM] [--dry]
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
HP_RE = re.compile(r"/\* HIGHPING:BEGIN[^\n]*\*/\n.*?\n/\* HIGHPING:END \*/", re.S)
PROFILES = (
    "lag-body-100-s1",
    "lag-head-100-s1",
    "lag-miss-100-s1",
    "lag-move-100-s1",
    "lag-body-150-s1",
    "lag-head-150-s1",
    "lag-miss-150-s1",
    "lag-move-150-s1",
)
# Short keys stored in HIGHPING.netcodes[nk]
SHORT_KEY = {
    "lag-body-100-s1": "body100",
    "lag-head-100-s1": "head100",
    "lag-miss-100-s1": "miss100",
    "lag-move-100-s1": "move100",
    "lag-body-150-s1": "body150",
    "lag-head-150-s1": "head150",
    "lag-miss-150-s1": "miss150",
    "lag-move-150-s1": "move150",
}


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt(max(0.0, p * (1.0 - p) / n + z * z / (4.0 * n * n))) / d
    return (max(0.0, c - h), min(1.0, c + h))


def poisson_rate(k: float, mins: float, z: float = 1.96) -> tuple[float, float]:
    if mins <= 0:
        return (0.0, 0.0)
    h = z * math.sqrt(k + (z * z) / 4.0)
    return (max(0.0, k + (z * z) / 2.0 - h) / mins, (k + (z * z) / 2.0 + h) / mins)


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
    since_by_key = {n["key"]: n.get("since", "") for n in lineup}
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
            is_move = info.get("aim") == "move"
            sm = res.get("smooth") or {}
            if is_move:
                if not sm.get("secs"):
                    continue
            else:
                if not res.get("shots"):
                    continue
            k = netcode_key(info)
            nc_since = since_by_key.get(k, "")
            if nc_since and d.name[:len(nc_since)] < nc_since:
                continue
            slot = (k, prof, info.get("seed", "1"))
            prev = latest.get(slot)
            if prev is None or d.name > prev[0]:
                latest[slot] = (d.name, info, res)

    agg = defaultdict(lambda: {
        "runs": 0, "shots": 0, "unreg": 0.0, "head_shots": 0, "head_lost": 0.0,
        "ghost": 0.0, "snaps": 0, "secs": 0.0, "pings": [],
    })
    for (k, prof, _seed), (_dn, info, res) in latest.items():
        a = agg[(k, prof)]
        a["runs"] += 1
        if info.get("aim") == "move":
            sm = res.get("smooth") or {}
            a["snaps"] += int(sm.get("snaps") or 0)
            a["secs"] += float(sm.get("secs") or 0)
        else:
            shots = int(res.get("shots") or 0)
            a["shots"] += shots
            if info.get("aim") == "miss":
                gp = res.get("ghost_pct")
                if gp is not None:
                    a["ghost"] += shots * float(gp) / 100.0
            else:
                hits = min(int(res.get("hits") or 0), shots)
                a["unreg"] += max(0, shots - hits)
                hs = res.get("head_shots")
                hl = res.get("head_lost_pct")
                if hs and hl is not None:
                    a["head_shots"] += int(hs)
                    a["head_lost"] += int(hs) * float(hl) / 100.0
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
            if not a or a["runs"] <= 0:
                continue
            sk = SHORT_KEY[prof]
            ping = round(sum(a["pings"]) / len(a["pings"])) if a["pings"] else None
            if sk.startswith("move"):
                if a["secs"] <= 0:
                    continue
                mins = a["secs"] / 60.0
                rate = a["snaps"] / mins
                lo, hi = poisson_rate(a["snaps"], mins)
                row[sk] = {
                    "runs": a["runs"],
                    "snaps": round(rate, 1),
                    "ci": [round(lo, 1), round(hi, 1)],
                    "secs": round(a["secs"]),
                    "ping": ping,
                }
            elif sk.startswith("miss"):
                if a["shots"] <= 0:
                    continue
                lo, hi = wilson(a["ghost"], a["shots"])
                row[sk] = {
                    "runs": a["runs"],
                    "shots": a["shots"],
                    "ghost": round(100.0 * a["ghost"] / a["shots"], 1),
                    "ci": [round(100.0 * lo, 1), round(100.0 * hi, 1)],
                    "ping": ping,
                }
                total_shots += a["shots"]
            else:
                if a["shots"] <= 0:
                    continue
                lo, hi = wilson(a["unreg"], a["shots"])
                entry = {
                    "runs": a["runs"],
                    "shots": a["shots"],
                    "unreg": round(100.0 * a["unreg"] / a["shots"], 1),
                    "ci": [round(100.0 * lo, 1), round(100.0 * hi, 1)],
                    "ping": ping,
                }
                if a["head_shots"] > 0:
                    hlo, hhi = wilson(a["head_lost"], a["head_shots"])
                    entry["hl"] = round(100.0 * a["head_lost"] / a["head_shots"], 1)
                    entry["hl_ci"] = [round(100.0 * hlo, 1), round(100.0 * hhi, 1)]
                row[sk] = entry
                total_shots += a["shots"]
            total_runs += a["runs"]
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

    print(f"showcase-highping: {len(data['netcodes'])} netcodes, {data['total_runs']} runs, {data['total_shots']} shots")
    for k, row in data["netcodes"].items():
        parts = []
        for tier in ("100", "150"):
            b, h = row.get("body" + tier), row.get("head" + tier)
            if b:
                parts.append(f"{tier}ms:body={b['unreg']}%")
            if h and "hl" in h:
                parts.append(f"{tier}ms:hl={h['hl']}%")
        print(f"  {k:<22} " + "  ".join(parts))

    if args.dry:
        return

    hp = Path(args.html)
    html = hp.read_text()
    block = (
        "/* HIGHPING:BEGIN generated by tools/netbench/showcase-highping.py */\n"
        f"const HIGHPING = {json.dumps(data, separators=(',', ':'))};\n"
        "/* HIGHPING:END */"
    )
    if not HP_RE.search(html):
        sys.exit(f"HIGHPING markers not found in {hp}")
    hp.write_text(HP_RE.sub(lambda _: block, html, count=1))
    print(f"updated {hp}")


if __name__ == "__main__":
    main()

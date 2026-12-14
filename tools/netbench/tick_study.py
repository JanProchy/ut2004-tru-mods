"""Fixed 90/120 Hz comparisons. Only compare matching runs of the current package."""
from collections import defaultdict
from pathlib import Path
from statistics import mean

import suite
from lag_metrics import counts_of, valid_movement

PILOT = tuple(f"lag-{aim}-{profile}-s1" for aim in ("body", "head", "miss", "move")
              for profile in ("jit", "bad" if aim == "move" else "bad-move"))


def matched_run(run, row, key):
    if not run:
        return None
    try:
        info = suite.parse_run_txt(Path(run["dir"]) / "run.txt")
        if key == "stock" and info.get("mode") != "stock":
            return None
        if not suite.matches(info, row, 240) or suite.key_from_info(info) != key or not info.get("pb"):
            return None
        if (info["map"], info["fps"], info["netspeed"]) != ("DM-Rankin", "120", "25000"):
            return None
        v = run["result"]
        tick = v["tick"]
        if not tick or abs(tick - row["tick"]) > row["tick"] * .05 or v.get("weapon_state_wrong"):
            return None
        metric = {"body": "dmg", "head": "dmg", "move": "snaps", "miss": "ghost"}[row["aim"]]
        if metric == "snaps" and not valid_movement(v):
            return None
        counts = counts_of({**v, **(v.get("smooth") or {}), "aim": row["aim"]}, metric)
        if not counts or counts[0] is None or (metric != "snaps" and counts[1] < 30):
            return None
        return info["pb"], tick, counts
    except (OSError, KeyError, TypeError, ValueError):
        return None


def matched_pair(row, idx90, idx120, n):
    rid = row["id"]
    a = matched_run(suite.pick(idx90, n, rid), dict(row, tick=90), n["key"])
    b = matched_run(suite.pick(idx120, n, rid), row, n["key"])
    if a and b and a[0] == b[0]:
        return a, b
    return None


def compare(rows, idx90, idx120, n):
    pairs = {rid: pair for rid, row in rows.items() if (pair := matched_pair(row, idx90, idx120, n))}

    def summarize(ids):
        out = {"matched": sum(rid in pairs for rid in ids), "required": len(ids)}
        if out["matched"] != len(ids):
            return out
        for side, hz in enumerate(("90", "120")):
            groups = defaultdict(list)
            for rid in ids:
                r = rows[rid]
                groups[r["aim"], r["netem"], bool(r["move"]), r["target"]].append(pairs[rid][side][2])
            stats = {"tick": round(mean(pairs[rid][side][1] for rid in ids), 2)}
            for metric, aims in (("dmg", ("body", "head")), ("ghost", ("miss",)), ("snaps", ("move",))):
                cells = [v for k, v in groups.items() if k[0] in aims]
                rates = [sum(k for k, _ in v) / sum(count for _, count in v) for v in cells]
                stats[metric] = {"value": round(mean(rates) * (1 if metric == "snaps" else 100), 3),
                                 "n": round(sum(count for v in cells for _, count in v), 2)}
            out[hz] = stats
        return out

    return {"pilot": summarize(PILOT), "core": summarize(rows)}

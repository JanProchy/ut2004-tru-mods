#!/usr/bin/env python3
"""Check each staged join against its plan and emit per-join CSV, never a pooled verdict."""
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status
import suite
import wmetrics
from lag_metrics import valid_movement


def verify_observations(row, res):
    aim, weapon = row["aim"], row["weapon"]
    if aim in suite.MOVE_AIMS:
        if not valid_movement(res):
            raise ValueError("need a snap count and at least 60 seconds of movement")
        return
    if weapon != "lg" or aim == "block":
        w = res.get("w") or {}
        metrics = w.get("metrics") or {}
        if res.get("weapon") != weapon or w.get("aim") != aim:
            raise ValueError("wrong or missing weapon profile")
        # A low-rate profile can legitimately have fewer than 30 shots.
        if (res.get("shots") or 0) <= 0 or any(metrics.get(k, {}).get("v", 0) <= 0 for k in ("shot.client", "shot.server")):
            raise ValueError("missing weapon shots")
        if not any(metrics.get(k, {}).get("v") is not None for k in wmetrics.headline(weapon, aim)):
            raise ValueError("missing weapon outcome")
    if weapon == "lg" and aim in ("body", "head", "miss"):
        hits = res.get("hits")
        if not isinstance(hits, int) or not 0 <= hits <= res.get("shots", 0):
            raise ValueError("invalid LG hit count")
    if (weapon == "lg" and aim != "block") or re.search(r"-check[1-4]$", row["label"]):
        if res.get("shots", 0) < 30 or (aim in ("body", "head") and res.get("unreg_pct") is None):
            raise ValueError("insufficient hit data")
        if aim == "head" and res.get("head_lost_pct") is None:
            raise ValueError("missing head data")
        if aim == "miss" and res.get("ghost_pct") is None:
            raise ValueError("missing ghost data")


def verify(row, path, instance):
    info = suite.parse_run_txt(path / "run.txt")
    res = json.loads((path / "result.json").read_text())
    for key in ("label", "mode", "aim", "weapon", "tick", "move", "seed", "target", "netem", "netem_in", "target_in"):
        if info.get(key, "") != str(row.get(key, "")):
            raise ValueError(f"{key} differs from plan")
    if suite.key_from_info(info) != (row["package"] or "stock"):
        raise ValueError("wrong package")
    if (info["bench_instance"], info["secs"], info["map"], info["netspeed"], info["fps"]) != (str(instance), "240", "DM-Rankin", "25000", "120"):
        raise ValueError("wrong bench conditions")
    for field, log in (("netem", "client-netem"), ("netem_in", "client-netem-in"),
                       ("target", "target-netem"), ("target_in", "target-netem-in")):
        profile = row.get(field)
        if not profile or profile in ("bot", "none"):
            continue
        actual = (path / (log + ".txt")).read_text()
        seed = re.search(r"seed (\d+)", profile)
        recorded = re.search(r"seed (\d+)", actual)
        if "netem" not in actual or (seed and (not recorded or seed[1] != recorded[1])):
            raise ValueError(f"unverified {field}")
    if row["package"].startswith("UTCompv20__"):
        cap = 0.2 if row["package"].endswith("__fleet") else 0.125
        settings = (path / "server-start.txt").read_text()
        found = re.findall(r"^MaxHitscanRewind=([0-9.]+)", settings, re.M)
        if len(found) != 1 or float(found[0]) != cap:
            raise ValueError("installed rewind cap differs from plan")
    if not res.get("client_fps") or not res.get("tick") or res.get("weapon_state_wrong"):
        raise ValueError("missing telemetry or incorrect weapon")
    if abs(res["tick"] - row["tick"]) > 0.05 * row["tick"]:
        raise ValueError("measured tick rate differs by more than 5%")
    verify_observations(row, res)
    return dict(instance=instance, label=row["label"], package=row["package"] or "stock", stamp=path.name[:15],
                **{k: res.get(k) for k in ("shots", "hits", "unreg_pct", "head_lost_pct", "ghost_pct", "snaps_min", "tick", "ping_ms", "client_fps")})


def check(plan, batch):
    root = plan / f"results-{batch}"
    good, errors = [], []
    for part in sorted(plan.glob(f"{batch}-[1-4].txt")):
        instance = int(part.stem[-1])
        for row in status.scenarios(part):
            paths = list(root.glob("????????-??????-" + row["label"]))
            try:
                if len(paths) != 1:
                    raise ValueError(f"found {len(paths)} joins")
                good.append(verify(row, paths[0], instance))
            except (OSError, KeyError, ValueError, TypeError) as e:
                errors.append(f"{row['label']}: {e}")
    if good:
        with (root / "joins.csv").open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(good[0]))
            writer.writeheader()
            writer.writerows(good)
    print(f"{len(good)} verified joins, {len(errors)} errors")
    if errors or not good:
        sys.exit("\n".join(errors) or "No planned joins")


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])

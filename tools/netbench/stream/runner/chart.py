"""Comparison chart of the stream overlay: the metric of the running test, for every published netcode measured under
the same conditions. Two runs are compared only when everything in run.txt that shapes a result is equal (bench build,
map, weapon, aim, both links, tick, fps, netspeed, moving shooter). Random seeds and the run length do not shape it."""

import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path

Z = 1.96
# run.txt fields that do not make two runs different tests: who was measured, where, when, for how long, which random path
OWN = {"label", "mode", "pu", "date", "bench_instance", "seed", "secs", "nb_url", "utc_extra"}


@lru_cache(maxsize=8192)
def info(directory):
    """run.txt, written once at the start of a run. Link profiles contain spaces."""
    text = (Path(directory) / "run.txt").read_text(errors="replace")
    return dict(re.findall(r"(?:^|[ \t])(\w+)=(.*?)(?=[ \t]+\w+=|$)", text, re.M))


def condition(i):
    # the move seed only says that the shooter moves
    return tuple(sorted((k, "moving" if k == "move" else v) for k, v in i.items() if k not in OWN and v))


def netcode(i):
    """Key of lineup.json (the same rule as suite.key_from_info)."""
    pu = i.get("pu", "")
    if i.get("mode") == "stock" or not pu:
        return "stock"
    package, _, rest = pu.partition(".")
    return package + ("__" + rest.split("__", 1)[1] if "__" in rest else "")


def metric(aim, weapon):
    """(title, unit, best value, where the result keeps it) of the one metric a test is about, None = no chart."""
    if aim in ("move", "duel", "duel-wall", "move-lift", "move-pad"):
        return "Position snaps", "/min", "low", "snaps"
    if aim in ("miss", "lift-miss"):
        return "Ghost hits", "%", "low", ("ghost_pct", "shots")
    if aim == "lie-head":
        return "False headshots", "%", "low", ("false_head_pct", "shots")
    if aim.startswith("lie-"):
        return "False hits", "%", "low", ("false_hit_pct", "shots")
    if aim == "block":
        return "Shots through the shield", "%", "low", "block.leak_pct"
    if aim == "self":
        return "Own knockback delay", " ms", "low", "kb.self_ms"
    if aim == "knock":
        return "Pushes never seen", "%", "low", "kb.other_none_pct"
    if weapon == "combo":
        return "Combos registered", "%", "high", "combo.reg_pct"
    if weapon == "trans":
        return "Teleport delay", " ms", "low", "tele.ms"
    if aim in ("head", "lift-head"):
        return "Headshots lost", "%", "low", ("head_lost_pct", "head_shots")
    if weapon == "lg":
        return "Hits lost", "%", "low", ("unreg_pct", "shots")
    if weapon in ("mini", "ar"):
        # the shots spread at random: the server's hits against the number the shooter's view predicts
        return "Hits against expected", "%", "zero", "hit.reg_ratio"
    return "Hits lost", "%", "low", ("proj.unreg_pct", "hit.unreg_pct")


def sample(result, source):
    """(kind, value, weight): a rate with its sample size, a count with its minutes, or a plain value with its weight."""
    if source == "snaps":
        s = result.get("smooth") or {}
        return ("count", s["snaps"], s["secs"] / 60) if s.get("secs") else None
    metrics = (result.get("w") or {}).get("metrics") or {}
    if isinstance(source, tuple) and source[0] in result:
        v, n = result.get(source[0]), result.get(source[1])
        return ("rate", v, n) if v is not None and n else None
    for name in (source,) if isinstance(source, str) else source:
        m = metrics.get(name)
        if m and m.get("v") is not None and m.get("n"):
            if name == "hit.reg_ratio":
                return "value", 100 * (m["v"] - 1), m["n"], [100 * (x - 1) for x in (m["lo"], m["hi"])] if m.get("lo") is not None else None
            if m.get("unit") == "%":
                return "rate", m["v"], m["n"]
            return "value", m["v"], m["n"], [m["lo"], m["hi"]] if m.get("lo") is not None else None
    return None


def pool(samples):
    """(value, low, high) of repeated runs, with a 95 % range."""
    kind = samples[0][0]
    n = sum(s[2] for s in samples)
    if kind == "count":
        k, h = sum(s[1] for s in samples), Z * math.sqrt(sum(s[1] for s in samples) + Z * Z / 4)
        return k / n, max(0, k + Z * Z / 2 - h) / n, (k + Z * Z / 2 + h) / n
    v = sum(s[1] * s[2] for s in samples) / n
    if kind == "rate":
        p, d = v / 100, 1 + Z * Z / n
        c, h = (p + Z * Z / (2 * n)) / d, Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
        return v, max(0, 100 * (c - h)), min(100, 100 * (c + h))
    if len(samples) == 1 and samples[0][3]:
        return v, *samples[0][3]
    return v, None, None


def review(status):
    """The rule of suite.review_status: such a set is never reference data."""
    scenario = status.get("scenario")
    name = str(scenario.get("name") or "") if isinstance(scenario, dict) else ""
    return bool(status.get("review") or status.get("no_feed") or name.strip().lower().startswith("review-"))


@lru_cache(maxsize=1024)
def load(path, _mtime):
    return json.loads(Path(path).read_text())


def statuses(root):
    for path in sorted(Path(root, "sets").glob("*/status.json")):
        try:
            status = load(str(path), os.path.getmtime(path))
        except (OSError, ValueError):
            continue
        if isinstance(status, dict):
            yield status


def published(lineup_file, private_file):
    """{key: lineup entry} of the netcodes /netcode/ shows. Raises when either file is missing: better no chart than a
    private netcode on the stream."""
    lineup = json.loads(Path(lineup_file).read_text())["netcodes"]
    private = set(Path(private_file).read_text().strip().split(","))
    return {n["key"]: n for n in lineup if n["key"] not in private}


def build(current, root, public, title):
    """The chart of the running test: current = its entry in status.json, title = broadcast.title."""
    aim, weapon = current.get("aim") or "", current.get("weapon") or "lg"
    directory = current.get("dir")
    if not directory:
        return None
    now = info(directory)
    test, mine = condition(now), netcode(now)
    label, unit, best, source = metric(aim, weapon)
    runs = {}
    in_review = "netbench-reviews" in Path(root).parts
    for status in statuses(root):
        if review(status) and not in_review:
            continue
        for run in status.get("runs") or []:
            if (run.get("state") != "done" or not run.get("result") or not run.get("dir")
                    or run.get("aim") != aim or (run.get("weapon") or "lg") != weapon):
                continue
            try:
                i = info(run["dir"])
            except OSError:
                continue
            key = netcode(i)
            if key not in public or Path(run["dir"]).name < (public[key].get("since") or "") or condition(i) != test:
                continue
            found = sample(run["result"], source)
            if found:
                # a row of the suite that ran again replaces its older run
                row = (key, i.get("seed"), i.get("move"))
                stamp = Path(run["dir"]).name
                if row not in runs or runs[row][0] < stamp:
                    runs[row] = stamp, found, title(run)
    pooled = {}
    for (key, *_), (stamp, found, name) in sorted(runs.items(), key=lambda r: r[1][0]):
        pooled.setdefault(key, {"samples": []})["samples"].append(found)
        pooled[key]["name"] = name
    rows = []
    for key, p in pooled.items():
        v, lo, hi = pool(p["samples"])
        rows.append({"name": p["name"], "runs": len(p["samples"]), "v": round(v, 2),
                     "lo": lo and round(lo, 2), "hi": hi and round(hi, 2)})
        if key == mine:
            rows[-1]["current"] = True
    rows.sort(key=lambda r: ({"high": -r["v"], "zero": abs(r["v"])}.get(best, r["v"]), r["name"]))
    if mine not in pooled:
        rows.append({"name": title(current), "runs": 0, "v": None, "current": True})
    return {"title": label, "unit": unit, "best": best, "rows": rows[:14]}

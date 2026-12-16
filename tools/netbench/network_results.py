"""Recompute both presets from the complete cal7 ledger and a frozen public export."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analyze
import network_study as study
import scoring

BASELINE = "50ee3759bf62b28b2dd25786cfb5ae5e5a9b497d3a6838e3bb8808483405e75b"
DRAWS = range(4)
SAMPLES = 20_000


def observations(rows):
    expected = {p["label"]: p for p in study.design()}
    cells = {}
    for row in rows:
        plan = expected.pop(row["label"], None)
        if not plan or row["review"] or row["build"] != study.BUILD:
            raise ValueError(f"unplanned, duplicate or flagged row: {row['label']}")
        for key in ("slug", "network", "aim", "draw", "wave", "bench_instance"):
            if str(plan[key]) != str(row[key]):
                raise ValueError(f"unexpected {key} for {row['label']}")
        counts = {k: int(row[k]) for k in ("shots", "hits", "head_hits", "below_cutoff_records", "any_damage_events")}
        if not (0 <= counts["head_hits"] <= counts["hits"] <= counts["any_damage_events"] <= counts["shots"]
                and counts["shots"] > 0 and counts["below_cutoff_records"] >= counts["any_damage_events"] - counts["hits"]):
            raise ValueError(f"inconsistent counts for {row['label']}")
        cell = cells.setdefault(plan["slug"], {}).setdefault((plan["network"], plan["aim"]), {})
        cell[plan["draw"] - 1] = counts
    if expected:
        raise ValueError(f"missing {len(expected)} planned connections")
    return cells


def entry(cell, indices, head, detail=False):
    runs = [cell[i] for i in indices]
    n = sum(r["shots"] for r in runs)
    missed = n - sum(r["hits"] for r in runs)
    result = dict(runs=len(runs), shots=n, unreg=100 * missed / n)
    if head:
        lost = n - sum(r["head_hits"] for r in runs)
        result["hl"] = 100 * lost / n
    if detail:
        result["ci"] = [100 * x for x in analyze.wilson(missed, n)]
        if head:
            result["hl_ci"] = [100 * x for x in analyze.wilson(lost, n)]
        result["connections"] = runs
        for key in ("below_cutoff_records", "any_damage_events"):
            result[key] = sum(r[key] for r in runs)
    return result


def inputs(cells, selections, detail=False):
    inbound, highping = {}, {}
    for profile, indices in zip(study.PROFILES, selections, strict=True):
        for aim in ("body", "head"):
            value = entry(cells[profile, aim], indices, aim == "head", detail)
            if profile.isdigit():
                highping[aim + profile] = value
            else:
                inbound[study.scenario(profile, aim)] = value
    return inbound, highping


def interval(values):
    ordered = sorted(values)
    return [ordered[math.ceil(q * len(ordered)) - 1] for q in (0.025, 0.975)]


def resample(cells, spec, samples):
    rng = random.Random(20261215)
    out = {k: [] for k in cells}
    for _ in range(samples):
        # One matched block per sampled index, including both aims and all packages.
        selections = [[rng.randrange(4) for _ in DRAWS] for _ in study.PROFILES]
        for k, group in cells.items():
            net = scoring.network(*inputs(group, selections), spec)
            out[k].append(net["points"])
    return out


def unlabelled(spec):
    """The scoring spec without preset display labels: renaming a preset changes no score."""
    out = json.loads(json.dumps(spec))
    for cfg in out.get("presets", {}).values():
        if isinstance(cfg, dict):
            cfg.pop("label", None)
    return out


def summarize(rows, baseline, samples=SAMPLES):
    # a replay of the frozen study: the baseline's own scoring, whose Network scale the study was computed under
    spec = baseline["scoring"]["spec"]
    if spec["metrics"]["net"] != study.study_spec()["metrics"]["net"]:
        raise ValueError("the baseline's Network scoring differs from the one the study was frozen with")
    groups = observations(rows)
    keys = {p["slug"]: p["key"] for p in study.lineup()}
    cells = {keys[slug]: data for slug, data in groups.items()}
    metrics = {k: dict(v) for k, v in baseline["metrics_by_netcode"].items()}
    if cells.keys() != metrics.keys():
        raise ValueError("baseline lineup differs from plan")
    draws = resample(cells, spec, samples)
    network = {}
    for k, group in cells.items():
        ing, hp = inputs(group, [DRAWS] * 4, detail=True)
        net = scoring.network(ing, hp, spec)
        finite = net["points_range"]
        spread = interval(draws[k])
        net["points_range"] = [min(finite[0], spread[0]), max(finite[1], spread[1])]
        metrics[k]["net"] = net
        network[k] = dict(inbound=ing, highping=hp, points=net["points"], points_range=net["points_range"],
                          bootstrap=spread, finite_count=finite)
    rankings = {}
    differences = {}
    for preset, cfg in spec["presets"].items():
        weights = cfg["weights"]
        w = weights["net"] / sum(weights.values())
        ranked = scoring.score_rows(metrics, weights)
        scores = {r["netcode"]: r["score"] for r in ranked}
        simulated = {k: [score + w * (x - network[k]["points"]) for x in draws[k]] for k, score in scores.items()}
        for r in ranked:
            k = r["netcode"]
            places = [1 + sum(other[i] > value for other in simulated.values())
                      for i, value in enumerate(simulated[k])]
            r.update(network_only_range=interval(simulated[k]), rank_range=interval(places),
                     first_share=places.count(1) / samples)
        rankings[preset] = ranked
        differences[preset] = [
            dict(a=a, b=b, difference=scores[a] - scores[b],
                 network_only_range=interval(x - y for x, y in zip(simulated[a], simulated[b])))
            for a, b in itertools.combinations(scores, 2)
        ]
    return dict(samples=samples, seed=20261215, baseline_exported=baseline["exported"],
                network=network, rankings=rankings, differences=differences)


def load_baseline(root):
    baseline = (root / "baseline.json").read_bytes()
    if hashlib.sha256(baseline).hexdigest() != BASELINE:
        raise ValueError("unexpected baseline export")
    return json.loads(baseline)


def from_ledger(ledger, baseline):
    return summarize(csv.DictReader(io.StringIO(ledger.decode())), baseline)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    root = parser.parse_args().archive
    print(json.dumps(from_ledger((root / "ledger.csv").read_bytes(), load_baseline(root)), allow_nan=False, indent=2))

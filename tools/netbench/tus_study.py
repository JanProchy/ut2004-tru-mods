"""Plan, launch, audit and score the TUS original-package study, paired with the cal7 Network study.

The four TUS netcode modes run in TUS's own game type (TAMv45_Alpha.ReTAM, mode game). Every connection reuses the
directional netem seeds and the bench instance of the cal7 connection with the same profile, aim and draw, so each
original mode pairs with its WSUTComp formula rebuild and with every other cal7 package.
"""

import argparse
import csv
import hashlib
import io
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import network_results
import network_study
import repeatability
import scoring
import timing

BUILD = network_study.BUILD
GAME = "TAMv45_Alpha.ReTAM"
# variant -> the cal7 rebuild of the same TUS mode (lineup slug)
MODES = (("legacy", "tuslegacy"), ("softmax", "tussoftmax"), ("clamp", "tusclamp"), ("clampultra", "tusultra"))
CAL7_LEDGER = "97e1c56bd11a3b7409054a7d991d1d0978209e6a083e5bfc61919669f20753f6"


def design():
    cal7 = {(r["network"], r["aim"], r["draw"]): r for r in network_study.design() if r["slug"] == "stock"}
    for draw in range(1, 5):
        for half in range(2):
            for step in range(4):
                wave = 8 * (draw - 1) + 4 * half + step + 1
                for slot, profile in enumerate(network_study.PROFILES):
                    aim = ("body", "head")[(slot + half + draw) % 2]
                    variant, _ = MODES[(step + slot) % 4]
                    twin = cal7[profile, aim, draw]
                    yield dict(
                        label=f"tus5-w{wave:03d}-i{twin['bench_instance']}-tam{variant}-{aim}",
                        wave=wave, bench_instance=twin["bench_instance"], slug=f"tam{variant}",
                        mode="game", pu=f"{GAME}__{variant}", aim=aim, draw=draw, network=profile,
                        seed=twin["seed"], move=twin["move"], **{k: twin[k] for k in timing.DIRECTIONS},
                    )


def frozen_plan():
    plan = list(design())
    stream = io.StringIO()
    timing.write_csv(plan, stream)
    if stream.getvalue().encode() != (HERE / "tus-plan.csv").read_bytes():
        raise ValueError("design differs from the committed TUS plan")
    if (HERE / "timing.sha256").read_bytes() != (HERE / "tus.sha256").read_bytes():
        raise ValueError("use the isolated study copy with TUS pins")
    return plan


def audit(root, plan):
    paths = {}
    for path in repeatability.planned_paths(root, plan):
        paths.setdefault(path.name[16:], []).append(path)
    for r in plan:
        base = {k: r[k] for k in ("label", "wave", "bench_instance", "slug", "network", "aim", "draw")}
        try:
            candidates = paths.get(r["label"], [])
            if len(candidates) != 1:
                raise ValueError("missing or duplicate connection")
            row = repeatability.inspect_join(candidates[0], r, build=BUILD)
        except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
            row = {"review": str(exc) or type(exc).__name__}
        yield {**base, **row}


def cells_of(rows, plan):
    """Pooled counts per slug, (profile, aim) and draw index, as network_results.observations."""
    expected = {p["label"]: p for p in plan}
    cells = {}
    for row in rows:
        p = expected.pop(row["label"], None)
        if not p or row["review"] or row["build"] != BUILD:
            raise ValueError(f"unplanned, duplicate or flagged row: {row['label']}")
        counts = {k: int(row[k]) for k in ("shots", "hits", "head_hits", "below_cutoff_records", "any_damage_events")}
        if not (0 <= counts["head_hits"] <= counts["hits"] <= counts["any_damage_events"] <= counts["shots"]
                and counts["shots"] > 0 and counts["below_cutoff_records"] >= counts["any_damage_events"] - counts["hits"]):
            raise ValueError(f"inconsistent counts for {row['label']}")
        cells.setdefault(p["slug"], {}).setdefault((p["network"], p["aim"]), {})[p["draw"] - 1] = counts
    if expected:
        raise ValueError(f"missing {len(expected)} planned connections")
    return cells


def results(tus_ledger, cal7_ledger, samples=network_results.SAMPLES):
    if hashlib.sha256(cal7_ledger).hexdigest() != CAL7_LEDGER:
        raise ValueError("unexpected cal7 ledger")
    spec = network_study.study_spec()
    cells = network_results.observations(csv.DictReader(io.StringIO(cal7_ledger.decode())))
    # the pinned cal7 ledger must reproduce the published Network points
    published = json.loads((HERE / "network-cal7.json").read_text())["network"]
    keys = {p["slug"]: p["key"] for p in network_study.lineup()}
    for slug, group in cells.items():
        points = scoring.network(*network_results.inputs(group, [network_results.DRAWS] * 4), spec)["points"]
        if points != published[keys[slug]]["points"]:
            raise ValueError(f"cal7 points for {slug} differ from the published study")
    cells.update(cells_of(csv.DictReader(io.StringIO(tus_ledger.decode())), list(design())))
    # the cal7 resampling: one index per profile and draw, shared by every package and both aims
    rng = random.Random(20261215)
    draws = {k: [] for k in cells}
    for _ in range(samples):
        selections = [[rng.randrange(4) for _ in network_results.DRAWS] for _ in network_study.PROFILES]
        for k, group in cells.items():
            draws[k].append(scoring.network(*network_results.inputs(group, selections), spec)["points"])
    network = {}
    for k, group in cells.items():
        ing, hp = network_results.inputs(group, [network_results.DRAWS] * 4, detail=True)
        net = scoring.network(ing, hp, spec)
        network[k] = dict(inbound=ing, highping=hp, points=net["points"], bootstrap=network_results.interval(draws[k]),
                          finite_count=net["points_range"])
    pairs = [(f"tam{v}", rebuild) for v, rebuild in MODES]
    pairs += [(f"tam{v}", other) for v, _ in MODES for other in ("trunet", "miahexed", "ws")]
    differences = [
        dict(a=a, b=b, difference=network[a]["points"] - network[b]["points"],
             bootstrap=network_results.interval(x - y for x, y in zip(draws[a], draws[b])))
        for a, b in pairs
    ]
    return dict(samples=samples, seed=20261215, cal7_ledger_sha256=CAL7_LEDGER,
                tus_ledger_sha256=hashlib.sha256(tus_ledger).hexdigest(), network=network, differences=differences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--launch", type=Path)
    action.add_argument("--audit", type=Path)
    action.add_argument("--results", nargs=2, type=Path, metavar=("TUS_ROOT", "CAL7_ROOT"))
    args = parser.parse_args()
    if args.launch:
        repeatability.run_waves(args.launch, frozen_plan(), wide=True, prefix="tus5.")
    elif args.audit:
        rows = list(audit(args.audit, frozen_plan()))
        timing.write_csv(rows, sys.stdout)
        sys.exit(int(any(r["review"] for r in rows)))
    elif args.results:
        tus, cal7 = args.results
        print(json.dumps(results((tus / "ledger.csv").read_bytes(), (cal7 / "ledger.csv").read_bytes()),
                         allow_nan=False, indent=2))
    else:
        timing.write_csv(list(design()), sys.stdout)

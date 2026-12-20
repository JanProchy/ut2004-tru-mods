#!/usr/bin/env python3
"""Prepare isolated four-instance batches. Does not launch jobs or modify public results."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import suite as S
import status
from tick_study import PILOT, matched_pair


def seeded(row, instance, rid):
    """Match draws across packages within a block. Keep directions and joins independent."""
    row = dict(row)
    for field in ("netem", "netem_in", "target", "target_in"):
        if row[field] in ("", "bot", "none"):
            continue
        key = f"netbench-1/{instance}/{rid}/{field}".encode()
        seed = int.from_bytes(hashlib.sha256(key).digest()[:4], "big") or 1
        row[field] += f" seed {seed}"
    return row


def paired(name):
    fleet = name == "fleet"
    suite = S.load_suite("v20-fleet" if fleet else "std1")
    lineup = S.suite_lineup(suite, S.load_lineup())
    rows = [r for r in suite["rows"] if fleet or
            (r["netem_in"] and r["aim"] in ("body", "head") and r["id"] != "in-body-const"
             and not r["id"].startswith("net-"))]   # the suite's own Network draws are seeded already
    packages = [dict(zip((r["id"] for r in suite["rows"]), S.scenario_rows(suite, n))) for n in lineup]
    parts = []
    for instance in range(1, 5):
        rng = random.Random(f"{name}/{instance}")
        order = [r["id"] for r in rows]
        rng.shuffle(order)
        part = []
        for rid in order:
            block = [p[rid] for p in packages]
            if fleet:
                # Two AB and two BA pairs per scenario, randomized across instances.
                first = [1, 2, 3, 4]
                random.Random(rid).shuffle(first)
                if instance in first[:2]:
                    block.reverse()
            else:
                rng.shuffle(block)
            for row in block:
                label = f"{row['label']}-check{instance}"
                part.append(seeded({**row, "label": label}, instance, rid))
        parts.append(part)
    return parts


def remaining(results):
    study = S.load_suite("std1-120")
    idx = S.index(study, results)
    controls = S.index(S.load_suite("std1"), results)
    batches = {"pilot": [], "core": [], "weapons": []}
    for n in S.load_lineup():
        for row, r in zip(study["rows"], S.scenario_rows(study, n)):
            rid = row["id"]
            prior = S.pick(idx, n, rid)
            if prior and (row["part"] == "weapons" or matched_pair(row, controls, idx, n)):
                continue
            batch = "pilot" if rid in PILOT else "core" if rid.startswith("lag-") else "weapons"
            batches[batch].append(r)
    return {name: S.split(rows) for name, rows in batches.items()}


def prepare(out, results):
    if out.resolve().is_relative_to(results.resolve()) or out.resolve().is_relative_to(HERE):
        raise ValueError("use a separate staging directory outside the results and scripts")
    batches = {**remaining(results), "fleet": paired("fleet"), "network": paired("network")}
    out.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for batch, parts in batches.items():
        for i, rows in enumerate(parts, 1):
            path = out / f"{batch}-{i}.txt"
            path.write_text(S.scenario_file(rows, f"{batch} instance {i}, 240 seconds, isolated"))
            parsed = status.scenarios(path)
            if len(parsed) != len(rows) or len({r["label"] for r in parsed}) != len(rows):
                raise ValueError(f"invalid or duplicate rows in {path}")
            manifest[path.name] = {"runs": len(rows), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for name, parts in batches.items():
        print(name, sum(map(len, parts)), "runs", list(map(len, parts)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--results", type=Path, default=S.RESULTS)
    args = ap.parse_args()
    prepare(args.out, args.results)

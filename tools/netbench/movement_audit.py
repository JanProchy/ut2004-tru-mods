#!/usr/bin/env python3
"""Measure realized target motion in t19 live-target trials. Flags never alter scores."""
import argparse
import csv
from itertools import groupby
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze
import suite


def movement(shots, samples):
    """tv is observed 3D speed at each shot. sv is sampled horizontal speed on the target."""
    speeds = [int(s["tv"]) for s in shots if "tv" in s]
    own = [int(s["sv"]) for s in samples if "sv" in s]
    longest = max((sum(1 for _ in group) for stopped, group in groupby(speeds, lambda v: v == 0) if stopped), default=0)
    if not speeds or len(speeds) != len(shots) or not own:
        flag = "missing telemetry"
    elif speeds.count(0) * 2 >= len(speeds):
        flag = "review motion"
    else:
        flag = ""
    return dict(speed_samples=len(speeds), zero_speed_shots=speeds.count(0), longest_zero_run=longest,
                target_samples=len(own), target_zero_samples=own.count(0), motion_flag=flag)


def audit(root):
    manifest = suite.load_suite("std1")
    index = suite.index(manifest, root)
    for package in suite.load_lineup():
        for row in manifest["rows"]:
            if row["weapon"] != "lg" or row["target"] == "bot" or row["aim"] not in ("body", "head", "miss"):
                continue
            run = suite.pick(index, package, row["id"])
            if not run:
                raise ValueError(f"missing {package['key']} {row['id']}")
            d = root / Path(run["dir"]).name
            if suite.parse_run_txt(d / "run.txt").get("pb") != "TRUNetBench_t19":
                raise ValueError(f"unexpected benchmark version for {d.name}")
            shots = analyze.lines(d / "client.log", "NBSHOT")
            samples = analyze.lines(d / "target.log", "NBCSTAT")
            yield dict(run=d.name, package=package["key"], scenario=row["id"], aim=row["aim"],
                       shooter_moves=int(bool(row["move"])), **movement(shots, samples))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=suite.RESULTS)
    rows = list(audit(parser.parse_args().archive))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

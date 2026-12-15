#!/usr/bin/env python3
"""Replay selected NetBench logs without rewriting the archive or its status feeds."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze
import suite


def changes(old, new, prefix=""):
    """Field paths only. Never include log contents or connection details."""
    if old == new:
        return []
    if isinstance(old, dict) and isinstance(new, dict):
        out = []
        for key in sorted(old.keys() | new.keys()):
            field = f"{prefix}.{key}" if prefix else key
            if key not in old or key not in new:
                out.append(field)
            else:
                out.extend(changes(old[key], new[key], field))
        return out
    return [prefix]


def compare(path, selected):
    missing = [file for file in ("run.txt", "client.log", "server.log", "result.json")
               if not (path / file).is_file() or not (path / file).stat().st_size]
    if missing:
        return {"missing_files": missing}
    stored = json.loads((path / "result.json").read_text())
    errors = {}
    if selected != stored:
        errors["selection_vs_disk"] = changes(selected, stored)
    try:
        observed = analyze.result(path)
    except analyze.InvalidObservation as exc:
        return {**errors, "invalid_observation": str(exc)}
    if stored != observed:
        errors["disk_vs_replay"] = changes(stored, observed)
    return errors


def audit(root):
    manifest = suite.load_suite("std1")
    index = suite.index(manifest, root)
    counts, differences = Counter(), []
    for package in suite.load_lineup():
        for row in manifest["rows"]:
            run = suite.pick(index, package, row["id"])
            entry = dict(package=package["key"], scenario=row["id"])
            counts["expected"] += 1
            if not run:
                errors = {"missing_row": True}
            else:
                # A copied status feed still names the original machine's absolute path.
                name = Path(run["dir"]).name
                entry["run"] = name
                try:
                    errors = compare(root / name, run["result"])
                except (OSError, KeyError, ValueError, TypeError, ArithmeticError, IndexError) as e:
                    errors = {"read_error": type(e).__name__}
            if errors:
                counts.update(errors.keys())
                differences.append({**entry, **errors})
            else:
                counts["identical"] += 1
    return {"counts": dict(counts), "differences": differences}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=suite.RESULTS)
    report = audit(parser.parse_args().archive)
    print(json.dumps(report, indent=2))
    sys.exit(1 if report["differences"] else 0)

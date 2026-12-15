"""Apply the validated Network study only to the matching historical inputs."""

import argparse
import hashlib
import json
import re
import runpy
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import network_results

export = runpy.run_path(str(HERE / "showcase-export.py"))


def fingerprint(raw, extra):
    # The publisher updates timestamps, coverage and labels independently of scoring.
    sources = [raw[k] for k in ("runs", "targets", "netems", "ranked_lag")]
    sources.extend([extra["SCORING"], extra["LIE"]["netcodes"]])
    return hashlib.sha256(json.dumps(sources, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def prepare(root):
    if not (root / "validated").is_file():
        raise ValueError("the archive did not pass replay")
    report = network_results.report(root)
    raw, _, extra = export["load"]((root / "baseline.html").read_text())
    for preset, rows in report["rankings"].items():
        for r in rows:
            net = report["network"][r["netcode"]]
            net.setdefault("presets", {})[preset] = {
                k: r[k] for k in ("score", "network_only_range", "rank_range", "first_share")
            }
    return dict(source=fingerprint(raw, extra), commit=(root / "commit").read_text().strip(),
                samples=report["samples"], seed=report["seed"], network=report["network"])


def apply(html, study):
    raw, _, extra = export["load"](html)
    if fingerprint(raw, extra) != study["source"]:
        raise ValueError("historical scoring inputs changed, review before combining with cal7")
    for block, metric in (("INGRESS", "inbound"), ("HIGHPING", "highping")):
        data = extra[block]
        if data["netcodes"].keys() != study["network"].keys():
            raise ValueError("Network lineup mismatch")
        for key, row in data["netcodes"].items():
            net = study["network"][key]
            row.update(net[metric])
            if block == "INGRESS":
                row["cal7"] = {k: net[k] for k in ("bootstrap", "finite_count", "presets")}
        data["cal7"] = {k: study[k] for k in ("commit", "samples", "seed")}
        for field in ("runs", "shots"):
            data["total_" + field] = sum(e.get(field, 0) for row in data["netcodes"].values() for e in row.values())
        encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
        html, count = re.subn(rf"^const {block} = \{{.*\}};$", lambda _: f"const {block} = {encoded};", html, flags=re.M)
        if count != 1:
            raise ValueError(f"expected exactly one {block} block")
    return html


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path)
    action.add_argument("--html", type=Path)
    args = parser.parse_args()
    if args.prepare:
        print(json.dumps(prepare(args.prepare), indent=2, allow_nan=False))
    else:
        study = json.loads((HERE / "network-cal7.json").read_text())
        args.html.write_text(apply(args.html.read_text(), study))

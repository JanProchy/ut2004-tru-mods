"""Apply the validated Network study only to the matching historical inputs."""

import argparse
import hashlib
import json
import re
import runpy
import sys
import subprocess
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import network_results

export = runpy.run_path(str(HERE / "showcase-export.py"))


COMMIT = "f5c941e7b80275c606f882f80f0138e49ad7f9e2"
PLAN = "93bf89fd527b93b5bfd8d12d0d931ad0614876d1f47e342b1f5634dac4e9d859"


def verify_archive(root):
    """Replay the logs using trusted code extracted from the prelaunch commit."""
    if not (root / "validated").is_file():
        raise ValueError("the archive did not pass replay")
    if (root / "commit").read_text().strip() != COMMIT:
        raise ValueError("unexpected study commit")
    if hashlib.sha256((root / "plan.csv").read_bytes()).hexdigest() != PLAN:
        raise ValueError("unexpected launch plan")
    with tempfile.TemporaryDirectory() as tmp:
        scripts = Path(tmp)
        archive = subprocess.check_output(
            ["git", "archive", COMMIT + ":tools/netbench"], cwd=HERE.parents[1]
        )
        subprocess.run(["tar", "-xf", "-", "-C", tmp], input=archive, check=True)
        (scripts / "timing.sha256").write_bytes((scripts / "network.sha256").read_bytes())
        for path in scripts.rglob("*"):
            if path.is_file() and (root / "scripts" / path.relative_to(scripts)).read_bytes() != path.read_bytes():
                raise ValueError(f"archive script differs from merged commit: {path.name}")
        ledger = subprocess.check_output(
            [sys.executable, "-IB", str(scripts / "network_study.py"), "--audit", str(root.resolve())]
        )
    if ledger != (root / "ledger.csv").read_bytes():
        raise ValueError("ledger differs from raw log replay")
    return ledger


def fingerprint(raw, extra):
    # The publisher updates timestamps, coverage and labels independently of scoring.
    sources = [raw[k] for k in ("runs", "targets", "netems", "ranked_lag")]
    sources.append([(n["key"], n.get("version")) for n in raw["lineup"]])
    sources.extend([extra["SCORING"], extra["LIE"]["netcodes"]])
    return hashlib.sha256(json.dumps(sources, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def prepare(root):
    ledger = verify_archive(root)
    baseline = network_results.load_baseline(root)
    raw, weapons, extra = export["load"]((root / "baseline.html").read_text())
    _, rebuilt = export["build"](raw, weapons, extra)
    if any(rebuilt[k] != baseline[k] for k in ("metrics_by_netcode", "rankings", "network_inputs", "netcodes")):
        raise ValueError("the archived HTML and JSON describe different baselines")
    report = network_results.from_ledger(ledger, baseline)
    for preset, rows in report["rankings"].items():
        for r in rows:
            net = report["network"][r["netcode"]]
            net.setdefault("presets", {})[preset] = {
                k: r[k] for k in ("score", "network_only_range", "rank_range", "first_share")
            }
    return dict(source=fingerprint(raw, extra), commit=COMMIT, plan_sha256=PLAN,
                ledger_sha256=hashlib.sha256(ledger).hexdigest(), differences=report["differences"],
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
        data["cal7"] = {k: study[k] for k in ("commit", "samples", "seed", "plan_sha256", "ledger_sha256")}
        if block == "INGRESS":
            data["cal7"]["differences"] = study["differences"]
            data["cal7"]["packages"] = len(study["network"])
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
        try:
            updated = apply(args.html.read_text(), study)
        except (ValueError, KeyError) as exc:
            sys.exit(f"NetBench publication blocked. Live data retained. Review cal7 compatibility: {exc}")
        args.html.write_text(updated)

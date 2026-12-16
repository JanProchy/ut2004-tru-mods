"""Overlay the matched-connection Network studies (cal7 and the paired TUS original-package study) onto the page.

The Network inputs come from network-study.json. Every other score component comes from the page as published, so
the Network-only resampling of the rankings is recomputed for each publication. Publication stops when a netcode has
no paired study, changed version since it, or the Network scoring rules changed."""

import argparse
import hashlib
import itertools
import json
import random
import re
import runpy
import sys
import subprocess
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import network_results
import network_study
import scoring
import suite

export = runpy.run_path(str(HERE / "showcase-export.py"))


COMMIT = "f5c941e7b80275c606f882f80f0138e49ad7f9e2"
PLAN = "93bf89fd527b93b5bfd8d12d0d931ad0614876d1f47e342b1f5634dac4e9d859"
TUS_PLAN = "910aff8d39648092aa357a0d56ce6abaebbf525ffb222277814a58343ae493dd"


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


STUDY = HERE / "network-study.json"
DRAWS = network_results.DRAWS


def net_spec_sha256(spec):
    return hashlib.sha256(json.dumps(spec["metrics"]["net"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def combine(tus_results, cal7=None, lineup=None):
    """network-study.json: the cal7 packages still in the lineup plus TUS's own package from the paired TUS study."""
    cal7 = cal7 or json.loads((HERE / "network-cal7.json").read_text())
    lineup = lineup or suite.load_lineup()
    if tus_results["cal7_ledger_sha256"] != cal7["ledger_sha256"]:
        raise ValueError("the TUS study was paired with another cal7 ledger")
    if (tus_results["samples"], tus_results["seed"]) != (cal7["samples"], cal7["seed"]):
        raise ValueError("the TUS study resampled differently from cal7")
    old = {p["slug"]: p["key"] for p in network_study.lineup()}
    network, versions = {}, {}
    for n in lineup:
        if n["key"] in cal7["network"]:
            row = cal7["network"][n["key"]]
            twin = tus_results["network"][next(s for s, k in old.items() if k == n["key"])]
            if any(twin[f] != row[f] for f in ("inbound", "highping", "points", "bootstrap", "finite_count")):
                raise ValueError(f"the TUS study's cal7 row for {n['key']} differs from network-cal7.json")
        elif n["slug"] in tus_results["network"] and n["slug"] not in old:
            row = tus_results["network"][n["slug"]]
        else:
            raise ValueError(f"no paired Network study for {n['key']}")
        network[n["key"]] = {f: row[f] for f in ("inbound", "highping", "points", "bootstrap", "finite_count")}
        versions[n["key"]] = n.get("version", "")
    return dict(
        doc="Network inputs of the published lineup: four matched connections per scored cell from the cal7 study "
            "(docs/netbench/network-cal7.md) and the paired TUS original-package study (docs/netbench/tus-original.md). "
            "network_publish.py overlays them and recomputes the rankings' Network-only resampling for every publication.",
        samples=cal7["samples"], seed=cal7["seed"], net_spec_sha256=net_spec_sha256(scoring.load()),
        studies={"cal7": {k: cal7[k] for k in ("commit", "plan_sha256", "ledger_sha256")},
                 "tus": {"ledger_sha256": tus_results["tus_ledger_sha256"], "plan_sha256": TUS_PLAN}},
        versions=versions, network=network)


def cells_of(row):
    """The per-draw counts stored with each scored cell, as network_results.inputs reads them."""
    cells = {}
    for profile in network_study.PROFILES:
        for aim in ("body", "head"):
            e = row["highping"][aim + profile] if profile.isdigit() else row["inbound"][network_study.scenario(profile, aim)]
            if len(e["connections"]) != len(DRAWS):
                raise ValueError("a scored cell lacks its four connections")
            cells[profile, aim] = dict(enumerate(e["connections"]))
    return cells


def resample(cells, spec, samples, seed):
    rng = random.Random(seed)
    out = {k: [] for k in cells}
    for _ in range(samples):
        # one matched block per sampled index, shared by every package and both aims (network_results.resample)
        selections = [[rng.randrange(4) for _ in DRAWS] for _ in network_study.PROFILES]
        for k, group in cells.items():
            out[k].append(scoring.network(*network_results.inputs(group, selections), spec)["points"])
    return out


def apply(html, study):
    raw, weapons, extra = export["load"](html)
    spec = extra["SCORING"]
    if net_spec_sha256(spec) != study["net_spec_sha256"]:
        raise ValueError("the Network scoring rules changed since the study")
    versions = {n["key"]: n.get("version", "") for n in raw["lineup"]}
    keys = list(extra["INGRESS"]["netcodes"])
    if set(extra["HIGHPING"]["netcodes"]) != set(keys):
        raise ValueError("Network lineup mismatch between inbound and high ping")
    for key in keys:
        if key not in study["network"]:
            raise ValueError(f"Network lineup mismatch: no paired study for {key}")
        if versions.get(key) != study["versions"][key]:
            raise ValueError(f"{key} changed version since its Network study, review before publishing")
    # Network inputs: the study's matched connections replace the single-connection rows
    for block, metric in (("INGRESS", "inbound"), ("HIGHPING", "highping")):
        data = extra[block]
        data.pop("cal7", None)
        for key, row in data["netcodes"].items():
            row.pop("cal7", None)
            row.update(study["network"][key][metric])
        for field in ("runs", "shots"):
            data["total_" + field] = sum(e.get(field, 0) for row in data["netcodes"].values() for e in row.values())
    cells = {k: cells_of(study["network"][k]) for k in keys}
    draws = resample(cells, spec, study["samples"], study["seed"])
    for k in keys:
        net = scoring.network(*network_results.inputs(cells[k], [DRAWS] * 4), spec)
        if net["points"] != study["network"][k]["points"] or network_results.interval(draws[k]) != study["network"][k]["bootstrap"]:
            raise ValueError(f"the stored connections of {k} do not reproduce its Network points")
    # rankings with every other component as published now; only Network varies across the resamples
    _, built = export["build"](raw, weapons, extra, spec)
    metrics = built["metrics_by_netcode"]
    presets, differences = {k: {} for k in keys}, {}
    for preset, cfg in spec["presets"].items():
        weights = cfg["weights"]
        w = weights["net"] / sum(weights.values())
        scores = {r["netcode"]: r["score"] for r in scoring.score_rows(metrics, weights)
                  if r["complete"] and r["netcode"] in cells}
        simulated = {k: [score + w * (x - study["network"][k]["points"]) for x in draws[k]] for k, score in scores.items()}
        for k, values in simulated.items():
            places = [1 + sum(other[i] > value for other in simulated.values()) for i, value in enumerate(values)]
            presets[k][preset] = dict(score=scores[k], network_only_range=network_results.interval(values),
                                      rank_range=network_results.interval(places),
                                      first_share=places.count(1) / study["samples"])
        differences[preset] = [
            dict(a=a, b=b, difference=scores[a] - scores[b],
                 network_only_range=network_results.interval(x - y for x, y in zip(simulated[a], simulated[b])))
            for a, b in itertools.combinations(scores, 2)
        ]
    for block in ("INGRESS", "HIGHPING"):
        data = extra[block]
        if block == "INGRESS":
            for key, row in data["netcodes"].items():
                row["cal7"] = dict(bootstrap=study["network"][key]["bootstrap"],
                                   finite_count=study["network"][key]["finite_count"], presets=presets[key])
        data["cal7"] = dict(commit=study["studies"]["cal7"]["commit"], samples=study["samples"], seed=study["seed"],
                            plan_sha256=study["studies"]["cal7"]["plan_sha256"],
                            ledger_sha256=study["studies"]["cal7"]["ledger_sha256"],
                            tus_ledger_sha256=study["studies"]["tus"]["ledger_sha256"])
        if block == "INGRESS":
            data["cal7"]["differences"] = differences
            data["cal7"]["packages"] = len(keys)
        encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
        html, count = re.subn(rf"^const {block} = \{{.*\}};$", lambda _: f"const {block} = {encoded};", html, flags=re.M)
        if count != 1:
            raise ValueError(f"expected exactly one {block} block")
    return html


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path, help="replay a cal7 archive and print network-cal7.json")
    action.add_argument("--combine", type=Path, metavar="TUS_RESULTS",
                        help="print network-study.json from network-cal7.json and tus_study.py --results output")
    action.add_argument("--html", type=Path, help="overlay network-study.json onto a staged page")
    args = parser.parse_args()
    if args.prepare:
        print(json.dumps(prepare(args.prepare), indent=2, allow_nan=False))
    elif args.combine:
        print(json.dumps(combine(json.loads(args.combine.read_text())), indent=2, allow_nan=False, ensure_ascii=False))
    else:
        study = json.loads(STUDY.read_text())
        try:
            updated = apply(args.html.read_text(), study)
        except (ValueError, KeyError) as exc:
            sys.exit(f"NetBench publication blocked. Live data retained. Review the Network study: {exc}")
        args.html.write_text(updated)

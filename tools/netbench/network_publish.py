"""Overlay the matched-connection Network studies (cal7 and the paired TUS original-package study) onto the page.

The Network inputs come from network-study.json. Every other score component comes from the page as published, so
the Network-only resampling of the rankings is recomputed for each publication. Publication stops when a netcode has
no paired study, changed version since it, or the Network scoring rules changed.

--suite NAME (with --html; a suite that measures Network itself, std2's net-* rows): the four connections per cell of
every netcode that has all 32 replace its single-connection rows; the others keep no scored Network entry and are not
ranked. Without any complete netcode the page is as --pending leaves it.

--pending (with --html): no Network inputs at all, so no netcode is ranked. A suite's single-connection rows never
stand in for matched connections."""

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
    _, rebuilt = export["build"](raw, weapons, extra, extra["SCORING"])   # the archived page's own scoring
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


# What the paired TUS study measured (tus-plan.csv: slug, pu), under the lineup key and version it is published as
TUS_MEASURED = {
    "tamlegacy": ("TAMv45_Alpha__legacy", "TAMv45_Alpha.ReTAM__legacy", "TAMv45 (19 Nov 2026), NetcodeMode Legacy"),
    "tamsoftmax": ("TAMv45_Alpha__softmax", "TAMv45_Alpha.ReTAM__softmax", "TAMv45 (19 Nov 2026), NetcodeMode Softmax"),
    "tamclamp": ("TAMv45_Alpha__clamp", "TAMv45_Alpha.ReTAM__clamp", "TAMv45 (19 Nov 2026), NetcodeMode Clamp"),
    "tamclampultra": ("TAMv45_Alpha__clampultra", "TAMv45_Alpha.ReTAM__clampultra",
                      "TAMv45 (19 Nov 2026), NetcodeMode Clamp Ultra"),
}
FIELDS = ("inbound", "highping", "points", "bootstrap", "finite_count")


def combine(tus_results, cal7=None):
    """network-study.json: every package the two studies measured, keyed by lineup key, with the frozen identity
    (package, version) each was measured as. The current lineup plays no part, so a version change stays visible."""
    cal7 = cal7 or json.loads((HERE / "network-cal7.json").read_text())
    if tus_results["cal7_ledger_sha256"] != cal7["ledger_sha256"]:
        raise ValueError("the TUS study was paired with another cal7 ledger")
    if (tus_results["samples"], tus_results["seed"]) != (cal7["samples"], cal7["seed"]):
        raise ValueError("the TUS study resampled differently from cal7")
    network, measured = {}, {}
    for p in network_study.lineup():
        row, twin = cal7["network"][p["key"]], tus_results["network"][p["slug"]]
        if any(twin[f] != row[f] for f in FIELDS):
            raise ValueError(f"the TUS study's cal7 row for {p['key']} differs from network-cal7.json")
        network[p["key"]] = {f: row[f] for f in FIELDS}
        measured[p["key"]] = dict(package=p["package"], version=p["version"], study="cal7")
    for slug, (key, package, version) in TUS_MEASURED.items():
        network[key] = {f: tus_results["network"][slug][f] for f in FIELDS}
        measured[key] = dict(package=package, version=version, study="tus")
    if set(tus_results["network"]) != {p["slug"] for p in network_study.lineup()} | set(TUS_MEASURED):
        raise ValueError("the TUS results hold packages this study does not know")
    return rescore(dict(
        doc="Network inputs from the cal7 study (docs/netbench/network-cal7.md) and the paired TUS original-package "
            "study (docs/netbench/tus-original.md): four matched connections per scored cell. network_publish.py "
            "overlays them and recomputes the rankings' Network-only resampling for every publication.",
        samples=cal7["samples"], seed=cal7["seed"], net_spec_sha256=None,
        studies={"cal7": {k: cal7[k] for k in ("commit", "plan_sha256", "ledger_sha256")},
                 "tus": {"ledger_sha256": tus_results["tus_ledger_sha256"], "plan_sha256": TUS_PLAN}},
        measured=measured, network=network), scoring.load())


def rescore(study, spec):
    """Points, finite-count range and bootstrap of every study row recomputed from its stored connections under spec.
    The measured counts (and the ledgers they came from) stay as they are; only the scoring applied to them changes."""
    rows = {k: measured_rows(study, k) for k in study["network"]}
    draws = resample({k: r[0] for k, r in rows.items()}, spec, study["samples"], study["seed"])
    out = json.loads(json.dumps(study))
    for k, (_, ing, hp) in rows.items():
        net = scoring.network(ing, hp, spec)
        out["network"][k].update(points=net["points"], finite_count=net["points_range"],
                                 bootstrap=network_results.interval(draws[k]))
    out["net_spec_sha256"] = net_spec_sha256(spec)
    out["scoring_version"] = spec["version"]
    return out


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


def study_key(n, src):
    """The study row behind a published netcode: its own, or while the page still shows the previous package's
    composite (showcase-lag.py "previous"), the old package's row, so Network never mixes with other components."""
    if not (src.get(n["key"]) or {}).get("previous"):
        return n["key"]
    if not n.get("was"):
        raise ValueError(f"{n['key']} shows a previous version of the same key, which has no separate Network study")
    return n["was"]


def measured_rows(study, key):
    """Recompute a study row's scored cells from its stored connections: the published numbers are never trusted
    separately from the counts they summarise."""
    row = study["network"][key]
    cells = cells_of(row)
    ing, hp = network_results.inputs(cells, [DRAWS] * 4, detail=True)
    if ing != row["inbound"] or hp != row["highping"]:
        raise ValueError(f"the stored cells of {key} do not match their connections")
    return cells, ing, hp


def apply(html, study):
    raw, weapons, extra = export["load"](html)
    spec = extra["SCORING"]
    if net_spec_sha256(spec) != study["net_spec_sha256"]:
        raise ValueError("the Network scoring rules changed since the study")
    src = raw.get("src") or {}
    # the lag stage's lineup decides what is published; Network rows of anything else (e.g. a new netcode whose
    # lag set is not complete yet) stay unpublished
    keys = [n["key"] for n in raw["lineup"]]
    rows = {}
    for n in raw["lineup"]:
        sk = study_key(n, src)
        if sk not in study["network"]:
            raise ValueError(f"Network lineup mismatch: no paired study for {n['key']}")
        if sk == n["key"] and study["measured"][sk]["version"] != n.get("version", ""):
            raise ValueError(f"{n['key']} changed version since its Network study, review before publishing")
        rows[n["key"]] = (sk, *measured_rows(study, sk))
    # Network inputs: the study's matched connections replace the single-connection rows of every published netcode
    for block, i in (("INGRESS", 2), ("HIGHPING", 3)):
        data = extra[block]
        data.pop("cal7", None)
        old = data.get("netcodes") or {}
        data["netcodes"] = {}
        for key in keys:
            row = {k: v for k, v in (old.get(key) or {}).items() if k != "cal7"}
            row.update(rows[key][i])
            data["netcodes"][key] = row
        for field in ("runs", "shots"):
            data["total_" + field] = sum(e.get(field, 0) for row in data["netcodes"].values() for e in row.values())
    cells = {k: rows[k][1] for k in keys}
    draws = resample(cells, spec, study["samples"], study["seed"])
    for k in keys:
        stored = study["network"][rows[k][0]]
        net = scoring.network(rows[k][2], rows[k][3], spec)
        if (net["points"] != stored["points"] or net["points_range"] != stored["finite_count"]
                or network_results.interval(draws[k]) != stored["bootstrap"]):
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
        # the draws are the shown study row's (previous package while its composite is shown), so is the centre
        simulated = {k: [score + w * (x - study["network"][rows[k][0]]["points"]) for x in draws[k]]
                     for k, score in scores.items()}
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
                stored = study["network"][rows[key][0]]
                row["cal7"] = dict(bootstrap=stored["bootstrap"], finite_count=stored["finite_count"], presets=presets[key])
        data["cal7"] = dict(commit=study["studies"]["cal7"]["commit"], samples=study["samples"], seed=study["seed"],
                            plan_sha256=study["studies"]["cal7"]["plan_sha256"],
                            ledger_sha256=study["studies"]["cal7"]["ledger_sha256"],
                            tus_ledger_sha256=study["studies"]["tus"]["ledger_sha256"])
        if block == "INGRESS":
            data["cal7"]["differences"] = differences
            data["cal7"]["packages"] = len(keys)
            # the netcodes each preset's resampling ranked (complete ones only)
            data["cal7"]["ranked"] = {preset: sum(preset in presets[k] for k in keys) for preset in differences}
        encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
        html, count = re.subn(rf"^const {block} = \{{.*\}};$", lambda _: f"const {block} = {encoded};", html, flags=re.M)
        if count != 1:
            raise ValueError(f"expected exactly one {block} block")
    return html


SUITE_SAMPLES, SUITE_SEED = 20_000, 20261219
SCORED = {"INGRESS": ("in-body-sym", "in-body-asym", "in-head-sym", "in-head-asym"),
          "HIGHPING": ("body100", "head100", "body150", "head150")}


def suite_cells(html, name, dirs):
    """The Network rows a suite measured itself (network_rows.py): {lineup key: {(profile, aim): {draw index: counts}}},
    only netcodes with every one of the 32 connections. The runs are picked as the page's other parts pick theirs."""
    import network_rows
    sd = suite.load_suite(name)
    ids = {network_rows.row_id(aim, profile, draw): (profile, aim, draw - 1)
           for profile in network_rows.PROFILES for aim in network_rows.AIMS for draw in network_rows.DRAWS}
    if not ids.keys() <= {r["id"] for r in sd["rows"]}:
        return {}
    cells = {}
    for (key, rid), (_, _, res) in suite.selected_runs(dirs, tuple(ids), "", suite.publication_lineup(html, sd), suite=sd).items():
        profile, aim, draw = ids[rid]
        shots = int(res.get("shots") or 0)
        hits = min(int(res.get("hits") or 0), shots)
        counts = dict(shots=shots, hits=hits)
        if aim == "head":
            seen = int(res.get("head_shots") or 0)
            # headshots the server registered: the client's head hits minus the ones it lost
            counts["head_hits"] = min(hits, seen - round(seen * float(res.get("head_lost_pct") or 0) / 100))
        if shots > 0:
            cells.setdefault(key, {}).setdefault((profile, aim), {})[draw] = counts
    return {k: c for k, c in cells.items() if sum(len(d) for d in c.values()) == len(ids)}


def suite_ready(html, cells):
    """Every netcode of the page has the suite's own Network runs. Until then a suite that also has a study (std1)
    stays on the study for all of them: the two sources come from different bench builds and never share a ranking."""
    raw, _, _ = export["load"](html)
    return bool(cells) and all(n["key"] in cells for n in raw["lineup"])


def suite_rows(cells):
    """INGRESS and HIGHPING entries of one netcode from its four connections per cell, as the studies store them
    (network_results.entry) without the cal7 bench's damage records, which a suite run does not log."""
    import analyze
    rows = ({}, {})
    for profile in network_study.PROFILES:
        for aim in ("body", "head"):
            runs = [cells[profile, aim][i] for i in DRAWS]
            n = sum(r["shots"] for r in runs)
            missed = n - sum(r["hits"] for r in runs)
            e = dict(runs=len(runs), shots=n, unreg=100 * missed / n, ci=[100 * x for x in analyze.wilson(missed, n)],
                     connections=runs)
            if aim == "head":
                lost = n - sum(r["head_hits"] for r in runs)
                e.update(hl=100 * lost / n, hl_ci=[100 * x for x in analyze.wilson(lost, n)])
            if profile.isdigit():
                rows[1][aim + profile] = e
            else:
                rows[0][network_study.scenario(profile, aim)] = e
    return rows


def apply_suite(html, cells, name, samples=SUITE_SAMPLES, seed=SUITE_SEED):
    """The page of a suite that measures Network itself: its four connections per cell replace the single-connection
    rows of every netcode that has them all. A netcode without them keeps no scored Network entry, so it is not
    ranked. No netcode with them: the page as pending() leaves it."""
    raw, weapons, extra = export["load"](html)
    spec = extra["SCORING"]
    keys = [n["key"] for n in raw["lineup"] if n["key"] in cells]
    if not keys:
        return pending(html)
    rows = {k: suite_rows(cells[k]) for k in keys}
    for i, block in enumerate(("INGRESS", "HIGHPING")):
        data = extra[block]
        for field in ("cal7", "pending"):
            data.pop(field, None)
        old = data.get("netcodes") or {}
        data["netcodes"] = {}
        for n in raw["lineup"]:
            row = {k: v for k, v in (old.get(n["key"]) or {}).items() if k != "cal7" and k not in SCORED[block]}
            if n["key"] in rows:
                row.update(rows[n["key"]][i])
            data["netcodes"][n["key"]] = row   # in both blocks, measured or not: the page reads them side by side
        for field in ("runs", "shots"):
            data["total_" + field] = sum(e.get(field, 0) for row in data["netcodes"].values() for e in row.values()
                                         if isinstance(e, dict))
    draws = resample({k: cells[k] for k in keys}, spec, samples, seed)
    nets = {k: scoring.network(*rows[k], spec) for k in keys}
    _, built = export["build"](raw, weapons, extra, spec)
    metrics = built["metrics_by_netcode"]
    presets, differences = {k: {} for k in keys}, {}
    for preset, cfg in spec["presets"].items():
        weights = cfg["weights"]
        w = weights["net"] / sum(weights.values())
        scores = {r["netcode"]: r["score"] for r in scoring.score_rows(metrics, weights)
                  if r["complete"] and r["netcode"] in keys}
        simulated = {k: [score + w * (x - nets[k]["points"]) for x in draws[k]] for k, score in scores.items()}
        for k, values in simulated.items():
            places = [1 + sum(other[i] > value for other in simulated.values()) for i, value in enumerate(values)]
            presets[k][preset] = dict(score=scores[k], network_only_range=network_results.interval(values),
                                      rank_range=network_results.interval(places),
                                      first_share=places.count(1) / samples)
        differences[preset] = [
            dict(a=a, b=b, difference=scores[a] - scores[b],
                 network_only_range=network_results.interval(x - y for x, y in zip(simulated[a], simulated[b])))
            for a, b in itertools.combinations(scores, 2)
        ]
    for block in ("INGRESS", "HIGHPING"):
        data = extra[block]
        data["cal7"] = dict(source="suite", suite=name, map=(raw.get("suite") or {}).get("map", ""), samples=samples, seed=seed)
        if block == "INGRESS":
            for key in keys:
                data["netcodes"][key]["cal7"] = dict(bootstrap=network_results.interval(draws[key]),
                                                     finite_count=nets[key]["points_range"], presets=presets[key])
            data["cal7"].update(differences=differences, packages=len(keys),
                                ranked={preset: sum(preset in presets[k] for k in keys) for preset in differences})
        encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
        html, count = re.subn(rf"^const {block} = \{{.*\}};$", lambda _: f"const {block} = {encoded};", html, flags=re.M)
        if count != 1:
            raise ValueError(f"expected exactly one {block} block")
    return html


def pending(html):
    """The page without Network inputs: INGRESS and HIGHPING keep no netcode rows and say why."""
    _, _, extra = export["load"](html)
    for block in ("INGRESS", "HIGHPING"):
        data = extra[block]
        data.pop("cal7", None)
        data.update(netcodes={}, total_runs=0, total_shots=0, pending=True)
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
    action.add_argument("--rescore", action="store_true",
                        help="rewrite network-study.json's points and bootstraps under the current scoring.json")
    parser.add_argument("--pending", action="store_true", help="with --html: publish no Network inputs (no study on this map yet)")
    parser.add_argument("--suite", help="with --html: Network from this suite's own net-* rows (four connections per "
                                        "cell), for the netcodes that have them all")
    parser.add_argument("--study-until-complete", action="store_true",
                        help="with --suite: keep network-study.json until every netcode of the page has all the "
                             "suite's Network runs (std1, which took the cal7 study in as rows)")
    parser.add_argument("--results", type=Path, default=suite.RESULTS)
    args = parser.parse_args()
    if args.prepare:
        print(json.dumps(prepare(args.prepare), indent=2, allow_nan=False))
    elif args.rescore:
        STUDY.write_text(json.dumps(rescore(json.loads(STUDY.read_text()), scoring.load()), indent=2, allow_nan=False,
                                    ensure_ascii=False) + "\n")
    elif args.combine:
        print(json.dumps(combine(json.loads(args.combine.read_text())), indent=2, allow_nan=False, ensure_ascii=False))
    else:
        study = json.loads(STUDY.read_text())
        try:
            if args.suite:
                cells = suite_cells(args.html, args.suite, [args.results])
                if args.study_until_complete and not suite_ready(args.html.read_text(), cells):
                    updated = apply(args.html.read_text(), study)
                else:
                    updated = apply_suite(args.html.read_text(), cells, args.suite)
            else:
                updated = pending(args.html.read_text()) if args.pending else apply(args.html.read_text(), study)
        except (ValueError, KeyError) as exc:
            sys.exit(f"NetBench publication blocked. Live data retained. Review the Network study: {exc}")
        args.html.write_text(updated)

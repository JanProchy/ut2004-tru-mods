#!/usr/bin/env python3
"""Read-only validation of the 32-join timing pilot. Emit CSV only for a complete design."""
import argparse
import csv
import json
from pathlib import Path
import re
import runpy
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze
import movement_audit
import reruns
import suite

verify = runpy.run_path(str(HERE / "check-staged.py"))["verify"]
PACKAGES = ("", "TRUUTComp_v16", "TRUUTComp_v17", "UTCompv20.UTCompv20_MutUTComp__nn")
DIRECTIONS = ("netem", "netem_in", "target", "target_in")
PINS = {name: digest for digest, name in (line.split() for line in (HERE / "timing.sha256").read_text().splitlines())}


def design():
    """Each package occupies each position once per instance. Use the original two network draws."""
    base = dict(mode="newnet", aim="body", tick=90, weapon="lg", seed=193, move="",
                **dict.fromkeys(DIRECTIONS, "delay 40ms 6ms distribution normal loss 0.25%"))
    order = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
    for instance in (2, 3):
        for block, draw in enumerate((2, 3, 3, 2) if instance == 2 else (3, 2, 2, 3)):
            repeat = 1 + block // 2
            row = reruns.seeded(base, draw, "lag-body-100-s1")
            for pos, k in enumerate(order[(block + 2 * (instance - 2)) % 4]):
                label = f"timing-i{instance}-d{draw}-r{repeat}-p{k}"
                yield dict(instance=instance, position=4 * block + pos + 1, source_draw=draw, repeat=repeat,
                           label=label, **{**row, "package": PACKAGES[k], "mode": "stock" if not k else "newnet"})


def verify_pins(text, expected):
    matches = re.findall(r"^PIN ([0-9a-f]{64}) (\S+)$", text, re.M)
    if sorted(matches) != sorted((PINS[name], name) for name in expected):
        raise ValueError("missing, duplicate or mismatched package evidence")


def windows(events):
    if len(events) < 60:
        raise ValueError("need two disjoint 30-shot windows")
    if any(float(a["t"]) >= float(b["t"]) for a, b in zip(events, events[1:])):
        raise ValueError("shot timestamps are not increasing")
    stats = {}
    for prefix, rows in (("early", events[:30]), ("late", events[-30:])):
        stats[prefix + "_ping_ms"] = median(int(r["ping"]) for r in rows)
        stats[prefix + "_pdt_ms"] = median(int(r["pdt"]) for r in rows)
        stats[prefix + "_excess_ms"] = median(int(r["pdt"]) - int(r["ping"]) for r in rows)
        stats[prefix + "_unreg"] = sum(r["res"] == "UNREG" for r in rows)
    return stats


def cadence(shots, events):
    """Compare elapsed game time. Absolute offsets between client and server are arbitrary."""
    if len(events) != len(shots) or len(events) < 60:
        raise ValueError("unpaired shot sequences")
    offsets = [round(1000 * (float(e["t"]) - float(s["t"]))) for s, e in zip(shots, events)]
    shift = median(offsets[-30:]) - median(offsets[:30])
    return dict(elapsed_shift_ms=shift, above_350ms=sum(int(e["pdt"]) > 350 for e in events),
                unreg_above_350ms=sum(int(e["pdt"]) > 350 and e["res"] == "UNREG" for e in events))


def inspect_join(row, path):
    key = row["package"].split(".")[0] or "TRUUTComp_t23"
    files = [key + ".u", "TRUNetBench_t19.u"]
    verify_pins((path / "client-pins.txt").read_text(), files)
    server = (path / "server-start.txt").read_text()
    verify_pins(server, files + ["ucc-bin"] + (["UTCompv20.ini"] if key == "UTCompv20" else []))
    if suite.parse_run_txt(path / "run.txt").get("pb") != "TRUNetBench_t19":
        raise ValueError("wrong benchmark build")
    for field, name in zip(DIRECTIONS, ("client-netem", "client-netem-in", "target-netem", "target-netem-in")):
        actual = " ".join((path / (name + ".txt")).read_text().split())
        profile = row[field].replace(" distribution normal", "")
        if not actual.endswith(" " + profile):
            raise ValueError(f"{field} settings differ")
    normalized = dict(row, package="UTCompv20__nn" if key == "UTCompv20" else row["package"])
    summary = verify(normalized, path, row["instance"])
    replay = analyze.result(path)
    if replay != json.loads((path / "result.json").read_text()):
        raise ValueError("result differs from log replay")
    shots = analyze.lines(path / "client.log", "NBSHOT")
    if [int(s["n"]) for s in shots] != list(range(1, replay["shots"] + 1)):
        raise ValueError("missing or duplicate client shots")
    if not 0 <= replay["hits"] <= len(shots) or float(shots[-1]["t"]) - float(shots[0]["t"]) < 220:
        raise ValueError("invalid totals or truncated run")
    if not 245 <= replay["client_fps"] <= 255 or not replay.get("target_ping_ms"):
        raise ValueError("unexpected client rate or missing live target")
    motion = movement_audit.movement(shots, analyze.lines(path / "target.log", "NBCSTAT"))
    events = analyze.lines(path / "server.log", "TRUNET shot")
    timing = {}
    if key in ("TRUUTComp_v16", "TRUUTComp_v17"):
        timing = {**windows(events), **cadence(shots, events)}
        if sum(e["res"] == "UNREG" for e in events) != len(shots) - replay["hits"]:
            raise ValueError("client, server and hit totals disagree")
    return dict(position=row["position"], source_draw=row["source_draw"], repeat=row["repeat"],
                **summary, unregistered=len(shots) - replay["hits"],
                excluded_rockets=replay.get("excluded_hit_types", {}).get("DamTypeRocket", 0), **motion, **timing)


def check(root):
    expected = list(design())
    with (root / "plan.csv").open() as f:
        if list(csv.DictReader(f)) != [{k: str(v) for k, v in r.items()} for r in expected]:
            raise ValueError("plan differs from the balanced timing design")
    dirs = [p for p in (root / "results-timing").glob("????????-??????-*") if p.is_dir()]
    if len(dirs) != len(expected):
        raise ValueError(f"expected 32 joins, found {len(dirs)}")
    output = []
    for i in (2, 3):
        rows = [r for r in expected if r["instance"] == i]
        labels = {r["label"] for r in rows}
        paths = sorted(p for p in dirs if p.name[16:] in labels)
        if [p.name[16:] for p in paths] != [r["label"] for r in rows]:
            raise ValueError(f"missing, repeated or out-of-order join on instance {i}")
        for row, path in zip(rows, paths):
            try:
                output.append(inspect_join(row, path))
            except (ValueError, KeyError, OSError, IndexError, TypeError) as exc:
                raise ValueError(f"{path.name}: {exc}") from exc
    return output


def write_csv(rows, stream):
    writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    rows = check(parser.parse_args().root)
    write_csv(rows, sys.stdout)

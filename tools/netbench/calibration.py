"""Read-only motion and timing calibration for isolated TRUnet v12 runs."""

import argparse
import itertools
import json
import math
import re
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyze
import suite
import timing

SHOOTER_BUILDS = ("TRUNetBench_cal5", "TRUNetBench_cal6", "TRUNetBench_cal7")


def seconds(rows, key="t"):
    values = [float(r[key]) for r in rows]
    if (
        not values
        or not all(map(math.isfinite, values))
        or values[0] <= 0
        or any(b <= a for a, b in itertools.pairwise(values))
    ):
        raise ValueError(f"missing or unordered {key} timestamps")
    return values


def clock(shots, clocks, events):
    n = len(shots)
    if (
        n < 40
        or len(events) != n
        or any([int(r["n"]) for r in rows] != list(range(1, n + 1)) for rows in (shots, clocks))
    ):
        raise ValueError("unpaired client, receipt or execution events")
    sent, received, executed = seconds(shots), seconds(clocks, "received"), seconds(events)
    observed = seconds(clocks, "observed")
    if any(r["new"] != "1" for r in events) or any(
        a > b + 0.006 or abs(b - c) > 0.04 for a, b, c in zip(received, executed, observed)
    ):
        raise ValueError("stale report or inconsistent server timestamps")
    if any(receipt <= prior for prior, receipt in zip(executed, received[1:])):
        raise ValueError("overlapping reports cannot be paired by order")
    wait = [1000 * (b - a) for a, b in zip(received, executed)]
    offsets = [1000 * (b - a) for a, b in zip(sent, received)]
    rewind = [int(r["pdt"]) for r in events]

    def shift(values):
        return round(median(values[-20:]) - median(values[:20]), 1)

    return {
        "receipt_shift_ms": shift(offsets),
        "wait_shift_ms": shift(wait),
        "wait_median_ms": round(median(wait), 1),
        "wait_max_ms": round(max(wait), 1),
        "rewind_shift_ms": shift(rewind),
        "rewind_max_ms": max(rewind),
    }


def motion(rows):
    times = seconds(rows)
    gaps = [b - a for a, b in itertools.pairwise(times)]
    if not gaps or max(gaps) > 0.5:
        raise ValueError("incomplete movement trace")
    distances = [
        math.hypot(int(b["x"]) - int(a["x"]), int(b["y"]) - int(a["y"])) for a, b in itertools.pairwise(rows)
    ]
    longest = current = 0
    for gap, dist in zip(gaps, distances):
        current = current + gap if dist <= 2 else 0
        longest = max(longest, current)
    return {
        "still_pct": round(100 * sum(d <= 2 for d in distances) / len(gaps), 1),
        "longest_still_s": round(longest, 2),
        "median_speed": median(int(r["speed"]) for r in rows),
    }


def verify_outcomes(events, shots, hits):
    if any(r["res"] not in {"HIT", "FIX", "TOL", "UNREG"} for r in events):
        raise ValueError("unexpected registration outcome")
    if len(shots) - len(hits) != sum(r["res"] == "UNREG" for r in events):
        raise ValueError("inconsistent hit totals")
    # TRUnet records a tolerance-assisted registration as TOL. Require
    # independent damage evidence on the same server tick.
    for event in events:
        if event["res"] == "TOL" and sum(h["t"] == event["t"] for h in hits) != 1:
            raise ValueError("unconfirmed tolerance registration")


def verify_window(windows, drains, presses, shots, moving):
    if len(windows) != 1 or len(drains) != 1:
        raise ValueError("missing or duplicate calibration window or drain")
    window, drain = windows[0], drains[0]
    start, stop, done = float(window["t"]), float(window["stop"]), float(drain["t"])
    if not all(map(math.isfinite, (start, stop, done))) or abs(stop - start - 240) > 0.011:
        raise ValueError("invalid calibration window")
    if moving and int(window["sv"]) < 100:
        raise ValueError("moving trial started before movement")
    if not presses or float(presses[0]["t"]) != start or float(presses[-1]["t"]) > stop:
        raise ValueError("press outside calibration window")
    if done - stop < 1.989 or int(drain["n"]) != len(shots) or float(shots[-1]["t"]) >= done:
        raise ValueError("incomplete calibration drain")


def shooter_trace(samples, resets, shots, start, end):
    """Check the full reset history, then measure motion in the server event window."""
    if any(int(r["leash"]) != 450 for r in samples):
        raise ValueError("unexpected shooter leash")
    if resets and [int(r["resets"]) for r in resets] != list(range(1, len(resets) + 1)):
        raise ValueError("incomplete shooter reset history")
    if any(
        int(r["reset"]) != sum(float(x["t"]) < float(r["t"]) for x in resets)
        for r in samples
        if not any(x["t"] == r["t"] for x in resets)
    ):
        raise ValueError("shooter reset log disagrees with position trace")
    window = [r for r in samples if start <= float(r["t"]) <= end]
    if not window or float(window[0]["t"]) - start > 0.5 or end - float(window[-1]["t"]) > 0.5:
        raise ValueError("truncated shooter measurement")
    radius = max(math.hypot(int(r["x"]), int(r["y"])) for r in window)
    hidden = [float(r["hidden"]) for r in window]
    if not all(math.isfinite(x) and x >= 0 for x in hidden):
        raise ValueError("invalid visibility samples")
    return {
        "shooter_total_resets": len(resets),
        "shooter_radius_uu": round(radius, 2),
        "shooter_hidden_s": max(hidden),
        "shooter_moving_events": sum(int(r["sv"]) > 0 for r in shots),
        **{"shooter_" + k: v for k, v in motion(window).items()},
    }


def review(row, *, receipt_timing=True):
    """Target criteria from C and shooter criteria from F. Retain all connections."""
    flags = []
    if row["resets"]:
        flags.append("reset")
    if row["still_pct"] > 10 or row["longest_still_s"] >= 1 or row["median_speed"] < 350:
        flags.append("motion")
    if row["max_depth_uu"] != "" and row["max_depth_uu"] > 100:
        flags.append("depth")
    if (
        receipt_timing
        and row["period"] == 2
        and (row["wait_max_ms"] >= 50 or abs(row["wait_shift_ms"]) >= 20)
    ):
        flags.append("wait")
    if row.get("build") in SHOOTER_BUILDS and row["probe"] == 3:
        if row["shooter_total_resets"]:
            flags.append("shooter reset")
        if row["shooter_hidden_s"] >= 1 or row["shooter_radius_uu"] >= 400:
            flags.append("shooter lane")
        if row["move"]:
            if (
                row["shooter_median_speed"] < 300
                or row["shooter_still_pct"] > 20
                or row["shooter_longest_still_s"] >= 1
                or 4 * row["shooter_moving_events"] < 3 * row["shots"]
            ):
                flags.append("shooter motion")
        elif row["shooter_radius_uu"] > 5:
            flags.append("stationary drift")
    return ",".join(flags)


def numbered_events(shots, events):
    expected = list(range(1, len(shots) + 1))
    if len(shots) < 40 or any([int(r["n"]) for r in rows] != expected for rows in (shots, events)):
        raise ValueError("unpaired client and server counts")
    seconds(shots)
    seconds(events)
    if any(r["mode"] != "0" for r in events):
        raise ValueError("unexpected server mode")


def inspect(path, *, package="TRUUTComp_v16", aim="body"):
    info = suite.parse_run_txt(path / "run.txt")
    if info["pb"] not in analyze.CALIBRATION_BUILDS:
        raise ValueError("unexpected calibration build")
    receipt_timing = package in ("TRUUTComp_v16", "TRUUTComp_v17")
    files = [package.split(".")[0] + ".u", info["pb"] + ".u"]
    companions = Path(__file__).parent / "netcodes" / (package.split(".")[0] + ".with")
    if companions.exists():   # the packages run.sh copies with this one (same rule as its sed)
        files += [m[1] + ".u" for m in re.finditer(r"^([A-Za-z0-9_]+)\.[A-Za-z0-9_]+$", companions.read_text(), re.M)]
    extra = [package.split(".")[0] + ".ini"] if "__" in package else []
    if info["mode"] == "game":   # the variant is a client setting; the game type's own ini files are pinned instead
        extra = sorted(p.name for p in (Path(__file__).parent / "netcodes" / (package.split(".")[0] + ".system")).glob("*"))
    timing.verify_pins((path / "client-pins.txt").read_text(), files)
    timing.verify_pins((path / "server-start.txt").read_text(), files + ["ucc-bin"] + extra)
    match = re.fullmatch(r"NBProbe=([123])\?NBPeriod=([02])", info["nb_url"])
    if not match or info["pu"] != package or info["aim"] != aim or info["weapon"] != "lg":
        raise ValueError("unexpected calibration options")
    mode, period = map(int, match.groups())
    for key, name in zip(
        timing.DIRECTIONS, ("client-netem", "client-netem-in", "target-netem", "target-netem-in")
    ):
        evidence = path / (name + ".txt")
        profile = re.sub(r" distribution (normal|pareto)", "", info.get(key, ""))
        if profile:
            if not " ".join(evidence.read_text().split()).endswith(" " + profile):
                raise ValueError(f"{key} settings differ")
        elif evidence.exists():
            raise ValueError(f"unexpected {key} shaping")
    result = analyze.result(path)
    if result != json.loads((path / "result.json").read_text()):
        raise ValueError("summary differs from replay")
    shots = analyze.lines(path / "client.log", "NBSHOT")
    presses = analyze.lines(path / "client.log", "NBPRESS")
    clocks = analyze.lines(path / "server.log", "NBCLOCK")
    events = analyze.lines(path / "server.log", "TRUNET shot")
    inputs = analyze.lines(path / "target.log", "NBINPUT")
    lane = analyze.lines(path / "server.log", "NBLANE")
    if info["pb"] in ("TRUNetBench_cal6", "TRUNetBench_cal7") and mode == 3:
        verify_window(
            analyze.lines(path / "client.log", "NBWINDOW"),
            analyze.lines(path / "client.log", "NBDRAIN"),
            presses,
            shots,
            bool(info["move"]),
        )
    press_times = seconds(presses)
    if any(float(r["period"]) != period for r in presses) or any(
        b - a < period - 0.011 for a, b in itertools.pairwise(press_times)
    ):
        raise ValueError("press spacing differs from configured minimum")
    axis = "axis" if info["pb"] in ("TRUNetBench_cal3", "TRUNetBench_cal4", *SHOOTER_BUILDS) else "yaw"
    if mode >= 2 and len({r[axis] for r in inputs}) != 1:
        raise ValueError("lane axis changed")
    if not inputs or float(inputs[-1]["t"]) - float(inputs[0]["t"]) < int(info["secs"]) - 30:
        raise ValueError("incomplete input evidence")
    # The initial switch can require more than one press for the first event.
    attempts = [int(r["n"]) for r in presses]
    if [n for n, _ in itertools.groupby(attempts)] != list(range(1, len(shots) + 1)):
        raise ValueError("press sequence differs from recorded shots")
    logged = analyze.lines(path / "server.log", "NBCFG cfg")
    config = {
        "map": info["map"],
        "seed": info["seed"],
        "move": info["move"] or "0",
        "aim": aim,
        "humantarget": "True",
        "tickmax": info["tick"],
    }
    if len(logged) != 1 or any(logged[0].get(k) != v for k, v in config.items()):
        raise ValueError("server configuration differs from run")
    if not any(
        line.startswith("URL: ") and line.endswith("?" + info["nb_url"])
        for line in (path / "server-start.txt").read_text().splitlines()
    ):
        raise ValueError("probe options differ from launch")
    if not receipt_timing:
        events = analyze.lines(path / "server.log", "NBSSHOT")
        numbered_events(shots, events)
    times = seconds(events)
    lane = [r for r in lane if times[0] <= float(r["t"]) <= times[-1]]
    if (
        times[-1] - times[0] < int(info["secs"]) - 30
        or not lane
        or float(lane[0]["t"]) - times[0] > 0.5
        or times[-1] - float(lane[-1]["t"]) > 0.5
    ):
        raise ValueError("truncated measurement")
    hits, _ = analyze.hit_events(path, shots)
    if receipt_timing:
        verify_outcomes(events, shots, hits)
    # Project actual server positions onto the initial facing axis.
    yaw = int(inputs[0][axis]) * math.tau / 65536
    depth = [abs(int(r["x"]) * math.cos(yaw) + int(r["y"]) * math.sin(yaw)) for r in lane]
    resets = analyze.lines(path / "server.log", "NBMOVE target reset")
    shooter_resets = analyze.lines(path / "server.log", "NBMOVE shooter reset")
    if any(
        int(r["reset"]) != sum(float(x["t"]) < float(r["t"]) for x in resets)
        for r in lane
        if not any(x["t"] == r["t"] for x in resets)
    ):
        raise ValueError("target reset log disagrees with position trace")
    row = dict(
        run=path.name,
        build=info["pb"],
        game_seed=info["seed"],
        move=info["move"],
        probe=mode,
        period=period,
        fps=result["client_fps"],
        tick=result["tick"],
        max_depth_uu=round(max(depth)) if mode >= 2 else "",
        shots=len(shots),
        hits=result["hits"],
        presses=len(presses),
        zero_at_shot=sum(int(r["tv"]) == 0 for r in shots),
        resets=sum(times[0] <= float(r["t"]) <= times[-1] for r in resets),
        total_resets=len(resets),
        shooter_resets=sum(times[0] <= float(r["t"]) <= times[-1] for r in shooter_resets),
        **motion(lane),
        target_still_pct=motion(inputs)["still_pct"],
        wall_samples=sum(int(r["wall"]) for r in inputs),
        **(clock(shots, clocks, events) if receipt_timing else {}),
    )
    if row["build"] in SHOOTER_BUILDS and mode == 3:
        samples = analyze.lines(path / "server.log", "NBSLANE")
        row.update(shooter_trace(samples, shooter_resets, shots, times[0], times[-1]))
    return dict(row, review=review(row, receipt_timing=receipt_timing))


def validate(paths, rows):
    expected = {1: ("193", "", 2), 2: ("164", "664", 0), 3: ("164", "664", 2), 4: ("193", "", 0)}
    labels = set()
    if len({r["build"] for r in rows}) > 1:
        raise ValueError("mixed validation builds")
    for path, row in zip(paths, rows):
        info = suite.parse_run_txt(path / "run.txt")
        instance = int(info["bench_instance"])
        match = re.fullmatch(r"cal-([a-z0-9-]+)-i([1-4])-m3-p([02])", info["label"])
        if not match or instance != int(match[2]) or row["period"] != int(match[3]):
            raise ValueError("wrong validation label")
        labels.add(match[1])
        if (
            row["build"] not in ("TRUNetBench_cal2", "TRUNetBench_cal3", "TRUNetBench_cal4", *SHOOTER_BUILDS)
            or row["probe"] != 3
            or info["secs"] != "240"
            or info["map"] != "DM-Rankin"
            or info["tick"] != "90"
            or info["mode"] != "newnet"
            or info["fps"] != "120"
            or info["netspeed"] != "25000"
            or expected.pop(instance, None) != (row["game_seed"], row["move"], row["period"])
        ):
            raise ValueError("unexpected validation conditions")
        if instance in (1, 4):
            profile = "delay 40ms 6ms distribution normal loss 0.25%"
            seeds = (2609660837, 3425551754, 154389177, 4064328004)
        else:
            profile = "delay 30ms 15ms distribution pareto loss 1% 25%"
            seeds = (2609660837, None, 154389177, None)
        for key, seed in zip(timing.DIRECTIONS, seeds):
            if info.get(key) != (f"{profile} seed {seed}" if seed else None):
                raise ValueError(f"{key} differs from validation plan")
    if expected or len(labels) != 1:
        raise ValueError("missing or mixed validation block")
    if any(row["review"] for row in rows):
        raise ValueError("validation requires review, see CSV")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument(
        "--validate", action="store_true", help="require a complete four-instance corrected block"
    )
    args = parser.parse_args()
    rows = []
    try:
        for path in args.paths:
            rows.append(inspect(path))
        timing.write_csv(rows, sys.stdout)
        if args.validate:
            validate(args.paths, rows)
    except (ValueError, KeyError, OSError, IndexError) as exc:
        source = args.paths[len(rows)].name if len(rows) < len(args.paths) else "block"
        parser.error(f"{source}: {exc}")

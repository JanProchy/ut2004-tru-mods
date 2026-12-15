"""Balanced, isolated validation of cal6 on four packages and two fresh seed sets."""

import argparse
import csv
import itertools
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analyze
import calibration
import suite
import timing

PACKAGES = ("TRUUTComp_v16", "TRUUTComp_v17", "UTCompv20.UTCompv20_MutUTComp__nn", "TRUUTComp_t23")
NAMES = dict(zip(PACKAGES, ("TRUnet v12", "TRUnet v13", "UTComp v20", "Stock"), strict=True))
PROFILE = "delay 40ms 6ms distribution normal loss 0.25%"
DRAWS = (
    (271, 817, 378195410, 1069948125, 3288639411, 2376149021),
    (379, 953, 1519268403, 2248321097, 419492816, 3741630291),
)


def design():
    for wave, draw in enumerate((0, 1, 1, 0), 1):
        seed, move, *seeds = DRAWS[draw]
        for instance in range(1, 5):
            index = (instance + wave - 2) % 4
            yield dict(
                label=f"repeat-w{wave}-i{instance}-p{index}",
                wave=wave,
                draw=draw + 1,
                bench_instance=instance,
                mode="stock" if index == 3 else "newnet",
                pu=PACKAGES[index],
                seed=seed,
                move=move,
                **{k: f"{PROFILE} seed {v}" for k, v in zip(timing.DIRECTIONS, seeds)},
            )


def launch(root):
    run_waves(root, list(design()), wide=False)


def run_waves(root, plan, *, wide, prefix=None):
    import fcntl

    root = root.resolve()
    if root.parent != Path.home() / "netbench-reviews" or not root.name.startswith(
        prefix or ("wide." if wide else "repeat.")
    ):
        raise ValueError("use a dedicated review directory")
    os.umask(0o077)
    locks = []
    for i in range(1, 5):
        lock = (root.parent / f".cal-instance-{i}.lock").open("a")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        locks.append(lock)
    out = root / "results"
    out.mkdir()
    with (root / "plan.csv").open("x") as stream:
        timing.write_csv(plan, stream)
    for wave in sorted({r["wave"] for r in plan}):
        jobs = []
        for r in plan:
            if r["wave"] != wave:
                continue
            env = {
                k: v
                for k, v in os.environ.items()
                if k in ("HOME", "USER", "PATH", "SSH_AUTH_SOCK", "XDG_RUNTIME_DIR", "DOCKER_HOST")
            }
            env.update(
                NB_NO_FEED="1",
                NB_TIMING="1",
                NB_REPEAT="1",
                OUT=str(out),
                NB_WIDE="1" if wide else "0",
                PB="TRUNetBench_cal7" if wide else "TRUNetBench_cal6",
                PU=r["pu"],
                BENCH_INSTANCE=str(r["bench_instance"]),
                TARGET=r["target"],
                NETEM_IN=r["netem_in"],
                TARGET_IN=r["target_in"],
                MOVE=str(r["move"]),
                WEAPON="lg",
                NB_URL="NBProbe=3?NBPeriod=2",
            )
            cmd = [
                "bash",
                HERE / "run.sh",
                r["label"],
                r["mode"],
                r.get("aim", "body"),
                "240",
                r["netem"],
                str(r["seed"]),
                "90",
                "DM-Rankin",
            ]
            with (root / (r["label"] + ".log")).open("x") as log:
                jobs.append(subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT))
        codes = [p.wait() for p in jobs]
        print(wave, codes, flush=True)
        if any(codes):
            raise RuntimeError("launch failed, preserve the partial block")


def damage_check(damage, hits, marked):
    """Audit the existing cutoff and a secondary, distinct-timestamp endpoint."""
    rows = [
        r
        for r in damage
        if r["who"] == "t" and r["by"] == "1" and r["type"] in ("DamTypeSniperShot", "DamTypeSniperHeadShot")
    ]
    recorded = [(r["t"], r["head"], r["type"]) for r in hits]
    primary = [(r["t"], r["head"], r["type"]) for r in rows if int(r["odmg"]) >= 50]
    times = {r["t"] for r in rows}
    if recorded != primary or not times <= marked or len({r["t"] for r in hits}) != len(hits):
        raise ValueError("damage records do not reconcile")
    return {"below_cutoff_records": len(rows) - len(primary), "any_damage_events": len(times)}


def game_mode_check(path, pu):
    """The client's variant setting reached the server for the shooter's whole connection (TUS: RePRI.NetCodeMode)."""
    package, variant = pu.split("__")
    setting = (HERE / "netcodes" / f"{package.split('.')[0]}__{variant}.ini").read_text()
    (mode,) = re.findall(r"^NetcodeMode=(\d+)$", setting, re.M)
    if f"NetcodeMode={mode}" not in (path / "client-variant.txt").read_text().split():
        raise ValueError("client variant setting missing")
    readings = re.findall(r"NBTUSMODE t=(\S+) .*?\[Bench RePRI mode=(\d+) ", (path / "server.log").read_text(errors="replace"))
    seen = [m for _, m in readings]
    # the first reading may precede the client's first PlayerTick, which sends the setting
    if mode in seen:
        start = float(readings[seen.index(mode)][0])
        seen = seen[seen.index(mode):]
        # every shot the server observed came after the mode was in place
        shots = analyze.lines(path / "server.log", "NBSSHOT")
        if not shots or min(float(s["t"]) for s in shots) < start:
            raise ValueError("server netcode mode set after the first shot")
    if len(seen) < 60 or set(seen) != {mode}:
        raise ValueError("server netcode mode differs from the variant")


def inspect_join(path, plan, *, build="TRUNetBench_cal6"):
    info = suite.parse_run_txt(path / "run.txt")
    expected = dict(
        plan,
        pb=build,
        aim=plan.get("aim", "body"),
        secs=240,
        tick=90,
        map="DM-Rankin",
        fps=120,
        netspeed=25000,
        weapon="lg",
        nb_url="NBProbe=3?NBPeriod=2",
    )
    for key, value in expected.items():
        if key not in ("draw", "wave", "slug", "network") and info.get(key) != str(value):
            raise ValueError(f"mismatched {key}")
    # Stock still has a pinned package on disk. Check what actually loaded.
    mut = "" if plan["mode"] == "stock" else plan["pu"].split("__")[0]
    if mut and "." not in mut:
        mut += ".MutUTComp"
    if plan["pu"] == "NetcodePlus_WS34.MutNetcodePlus":
        mut = "WSUTComp_V34.MutUTComp," + mut
    mutators = (mut + "," if mut else "") + build + ".NBMut"
    started = f"?mutator={mutators}?"
    if plan["mode"] == "game":   # a game type with its own netcode: only its companions and the bench mutator
        package = plan["pu"].split("__")[0]
        companions = HERE / "netcodes" / (package.split(".")[0] + ".with")
        names = companions.read_text().split() if companions.exists() else []
        started = f"?game={package}?mutator={','.join([*names, build + '.NBMut'])}?"
    if started not in (path / "server-start.txt").read_text():
        raise ValueError("unexpected mutator list")
    if plan["mode"] == "game":
        game_mode_check(path, plan["pu"])
    result = calibration.inspect(path, package=plan["pu"], aim=expected["aim"])
    # Supplement the preregistered checks with cadence and timestamp diagnostics.
    presses = calibration.seconds(analyze.lines(path / "client.log", "NBPRESS"))
    shots = analyze.lines(path / "client.log", "NBSHOT")
    hits, _ = analyze.hit_events(path, shots)
    observations = analyze.lines(path / "server.log", "NBSSHOT")
    marked = {event["t"] for event in observations}
    confirmed = {hit["t"] for hit in hits if hit["t"] in marked}
    if build == "TRUNetBench_cal7":
        calibration.numbered_events(shots, observations)
        if any(s["aimhead"] != str(int(expected["aim"] == "head")) for s in shots):
            raise ValueError("wrong client aim")
        if any(h["head"] != str(int(h["type"] == "DamTypeSniperHeadShot")) for h in hits):
            raise ValueError("inconsistent head registration evidence")
        result.update(damage_check(analyze.lines(path / "server.log", "NBDMG"), hits, marked))
        heads = sum(h["head"] == "1" for h in hits)
        result.update(
            head_hits=heads,
            head_pct=round(100 * heads / len(shots), 3) if expected["aim"] == "head" else "",
            body_hits=len(hits) - heads,
            missed=len(shots) - len(hits),
        )
    flags = [result.pop("review")]
    if not 245 <= result["fps"] <= 255 or not 88 <= result["tick"] <= 92:
        flags.append("rate")
    if result["total_resets"]:
        flags.append("target reset")
    return dict(
        result,
        server_events=len(observations),
        distinct_same_time_hits=len(confirmed),
        max_press_gap_s=round(max(b - a for a, b in itertools.pairwise(presses)), 2),
        registered_pct=round(100 * result["hits"] / result["shots"], 3),
        review=",".join(filter(None, flags)),
    )


def compare(a, b):
    if a["review"] or b["review"]:
        return {"review": "invalid pair"}
    gaps = {
        "registration_pp": abs(100 * (a["hits"] / a["shots"] - b["hits"] / b["shots"])),
        "event_gap": abs(a["shots"] - b["shots"]),
        "target_still_pp": abs(a["still_pct"] - b["still_pct"]),
        "shooter_still_pp": abs(a["shooter_still_pct"] - b["shooter_still_pct"]),
    }
    limits = {"registration_pp": 10, "event_gap": 2, "target_still_pp": 5, "shooter_still_pp": 5}
    if a.get("aim") == "head":
        gaps["head_pp"] = abs(100 * (a["head_hits"] / a["shots"] - b["head_hits"] / b["shots"]))
        limits["head_pp"] = 10
    flags = [key for key, gap in gaps.items() if gap > limits[key] + 1e-9]
    if "any_damage_events" in a:
        gaps["sensitivity_pp"] = abs(
            100 * (a["any_damage_events"] / a["shots"] - b["any_damage_events"] / b["shots"])
        )
    return {**{k: round(v, 3) for k, v in gaps.items()}, "review": ",".join(flags)}


def planned_paths(root, plan):
    with (root / "plan.csv").open() as stream:
        if list(csv.DictReader(stream)) != [{k: str(v) for k, v in r.items()} for r in plan]:
            raise ValueError("modified repeatability plan")
    dirs = sorted(p for p in (root / "results").iterdir() if p.is_dir())
    if any(p.name[16:] not in {r["label"] for r in plan} for p in dirs):
        raise ValueError("unexpected extra connection")
    return dirs


def audit(root):
    plan = list(design())
    dirs = planned_paths(root, plan)
    rows = []
    for r in plan:
        paths = [p for p in dirs if p.name[16:] == r["label"]]
        base = {key: r[key] for key in ("label", "draw", "wave", "bench_instance", "pu")}
        base["package"] = NAMES[r["pu"]]
        try:
            if len(paths) != 1:
                raise ValueError("missing or duplicate connection")
            rows.append({**base, **inspect_join(paths[0], r)})
        except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
            rows.append(dict(base, review=str(exc) or type(exc).__name__))
    pairs = []
    for draw in (1, 2):
        for pu in PACKAGES:
            a, b = [row for row in rows if row["draw"] == draw and row["pu"] == pu]
            pairs.append(
                dict(
                    draw=draw, pu=pu, package=NAMES[pu], first=a["label"], second=b["label"], **compare(a, b)
                )
            )
    return rows, pairs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--launch", action="store_true")
    group.add_argument("--pairs", action="store_true")
    args = parser.parse_args()
    if args.launch:
        launch(args.root)
    else:
        rows, pairs = audit(args.root)
        timing.write_csv(pairs if args.pairs else rows, sys.stdout)
        sys.exit(int(any(r["review"] for r in pairs)))

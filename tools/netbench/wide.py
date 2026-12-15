"""Isolated paired body/head study across the complete published lineup."""

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import repeatability
import suite
import timing

SYMMETRIC = "delay 65ms 8ms distribution normal loss 0.25%"
OUTBOUND = "delay 15ms 4ms distribution normal loss 0.25%"
INBOUND = "delay 30ms 8ms distribution normal loss 0.5%"
# Independently seeded directions, matched between aims and packages.
SEEDS = (
    (1973482461, 241930518, 3495617112, 384006521),
    (2165920407, 404171095, 1629663108, 427063719),
    (355428677, 1509918322, 925325730, 2755101061),
    (913778021, 302506004, 2158987094, 1400411069),
)


def design():
    lineup = suite.load_lineup()
    if len(lineup) != 13:
        raise ValueError("lineup changed")
    for draw in range(2):
        for step in range(13):
            wave = 13 * draw + step + 1
            for cell in range(4):
                profile = cell // 2
                aim = ("body", "head")[cell % 2]
                # Rotate instances and reverse package order for the second draw.
                index = ((12 - step if draw else step) + 3 * cell) % 13
                package = lineup[index]
                if package["slug"] == "trunet":   # the study ran TRUnet v12; the lineup has moved on
                    package = dict(package, key="TRUUTComp_v16", package="TRUUTComp_v16")
                # A permutation of conditions in every wave.
                instance = 1 + (cell + 2 * (step % 2) + draw) % 4
                profiles = (OUTBOUND, INBOUND) * 2 if profile else (SYMMETRIC,) * 4
                seeds = SEEDS[2 * profile + draw]
                yield dict(
                    label=f"wide-w{wave:02d}-i{instance}-{package['slug']}-{aim}",
                    wave=wave,
                    bench_instance=instance,
                    slug=package["slug"],
                    mode=package["mode"],
                    pu=package["package"] or "TRUUTComp_t23",
                    aim=aim,
                    draw=draw + 1,
                    network="asymmetric" if profile else "symmetric150",
                    seed=431,
                    move=887,
                    **{
                        key: f"{shape} seed {seed}"
                        for key, shape, seed in zip(timing.DIRECTIONS, profiles, seeds)
                    },
                )


def check_launch(args, env):
    import focus   # the follow-up study launches through the same cal7 guard

    if args[0].startswith("net4-"):
        import network_study
        rows = network_study.frozen_plan()
    elif args[0].startswith("tus5-"):
        import tus_study
        rows = tus_study.frozen_plan()
    else:
        rows = (*design(), *focus.design())
    (row,) = [r for r in rows if r["label"] == args[0]]
    if args != [str(row[k]) for k in ("label", "mode", "aim", "netem", "seed", "pu")]:
        raise ValueError("unexpected study command")
    for key in ("bench_instance", "move", "netem_in", "target", "target_in"):
        if env.get(key.upper()) != str(row[key]):
            raise ValueError(f"mismatched {key}")


def audit(root):
    plan = list(design())
    dirs = repeatability.planned_paths(root, plan)
    rows = []
    pairs = {}
    for r in plan:
        paths = [p for p in dirs if p.name[16:] == r["label"]]
        base = {k: r[k] for k in ("label", "wave", "bench_instance", "slug", "network", "aim", "draw")}
        try:
            if len(paths) != 1:
                raise ValueError("missing or duplicate connection")
            row = {**base, **repeatability.inspect_join(paths[0], r, build="TRUNetBench_cal7")}
        except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
            row = dict(base, review=str(exc) or type(exc).__name__)
        rows.append(row)
        pairs.setdefault((r["slug"], r["network"], r["aim"]), []).append(row)
    comparisons = [
        dict(
            slug=slug,
            network=network,
            aim=aim,
            first=a["label"],
            second=b["label"],
            **repeatability.compare(a, b),
        )
        for (slug, network, aim), (a, b) in sorted(pairs.items())
    ]
    return rows, comparisons


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-launch", nargs=6)
    group.add_argument("--launch", type=Path)
    group.add_argument("--audit", type=Path)
    group.add_argument("--pairs", type=Path)
    args = parser.parse_args()
    if args.check_launch:
        check_launch(args.check_launch, os.environ)
    elif args.launch:
        repeatability.run_waves(args.launch, list(design()), wide=True)
    elif args.audit or args.pairs:
        rows, pairs = audit(args.audit or args.pairs)
        timing.write_csv(pairs if args.pairs else rows, sys.stdout)
        sys.exit(int(any(p["review"] for p in pairs)))
    else:
        timing.write_csv(list(design()), sys.stdout)

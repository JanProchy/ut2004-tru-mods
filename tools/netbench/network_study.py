"""Plan, launch and replay the isolated four-draw cal7 Network study."""

import argparse
import hashlib
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import repeatability
import suite
import timing

PROFILES = ("sym", "asym", "100", "150")
BUILD = "TRUNetBench_cal7"
# The 13 packages of the frozen plan (lineup.json at f5c941e). The published lineup has moved on since
# (TUS's own package replaced the four TUS rebuilds), so replaying the study must not read today's lineup.
LINEUP = (
    ("UTCompv51__hr5", "utc51", "newnet", "UTCompv51.UTCompv20_MutUTComp__hr5", "UTCompv51, HRFixLevel=5"),
    ("TRUUTComp_v18", "trunet", "newnet", "TRUUTComp_v18", "v14 (TRUUTComp_v18, on WSUTComp V34)"),
    ("WSUTComp_V34", "ws", "newnet", "WSUTComp_V34", "V34"),
    ("UTCompv20__nn", "utc20", "newnet", "UTCompv20.UTCompv20_MutUTComp__nn", "v20 (2.1.1)"),
    ("UTCompv18c", "utc18b", "newnet", "UTCompv18c", "1.8c (source build 8c4a5de)"),
    ("HexedNETv10", "hexed", "newnet", "HexedNETv10.MutHexedNET", "v10 (23. 11. 2026)"),
    ("TRUUTComp_t30", "tuslegacy", "newnet", "TRUUTComp_t30", "TAM v4.5, Legacy (1.75 × DT)"),
    ("TRUUTComp_t92", "tussoftmax", "newnet", "TRUUTComp_t92", "TAM v4.5, Softmax Buffer"),
    ("TRUUTComp_t91", "tusultra", "newnet", "TRUUTComp_t91", "TAM v4.5, Clamp Mode Ultra"),
    ("TRUUTComp_t32", "tusclamp", "newnet", "TRUUTComp_t32", "TAM v4.5, Clamp Mode"),
    ("MiAHexedNET", "miahexed", "newnet", "MiAHexedNET.MutHexedNET", "v2_final.v1.1(1)"),
    ("NetcodePlus_WS34", "ncp", "newnet", "NetcodePlus_WS34.MutNetcodePlus", "v0.6.7j on WSUTComp V34"),
    ("stock", "stock", "stock", "", "UT2004 3374 (Preview 23)"),
)


# The Network zero points the cal7 and TUS studies were scored with (scoring 1.6.0). Replays of those frozen studies
# use them; publication rescores the stored connections under the current scoring.json (network_publish.rescore).
STUDY_NET_ZERO = {"inbound": 41.99, "highping": 67.51}


def study_spec():
    """The current scoring spec with the Network zero points the frozen studies were computed under."""
    import scoring
    spec = scoring.load()
    for name, zero in STUDY_NET_ZERO.items():
        spec["metrics"]["net"]["components"][name]["scale"]["zero_at"] = zero
    return spec


def lineup():
    return [dict(zip(("key", "slug", "mode", "package", "version"), p)) for p in LINEUP]


def digest(key):
    return hashlib.sha256(f"network-cal7-20261215/{key}".encode()).digest()


def scenario(profile, aim):
    return f"lag-{aim}-{profile}-s1" if profile.isdigit() else f"in-{aim}-{profile}"


def design():
    packages = lineup()
    scenarios = {r["id"]: r for r in suite.load_suite("std1")["rows"]}
    if len(packages) != 13:
        raise ValueError("unexpected lineup")
    for draw in range(1, 5):
        order = sorted(packages, key=lambda p: digest(f"order/{draw}/{p['slug']}"))
        for step in range(13):
            for half in range(2):
                wave = 26 * (draw - 1) + 2 * step + half + 1
                for slot, profile in enumerate(PROFILES):
                    aim = ("body", "head")[(slot + half + draw) % 2]
                    package = order[(step + 3 * slot + 6 * half) % 13]
                    instance = 1 + (slot + draw - 1) % 4
                    row = scenarios[scenario(profile, aim)]
                    shapes = {}
                    for key in timing.DIRECTIONS:
                        seed = int.from_bytes(digest(f"{profile}/{draw}/{key}")[:4], "big")
                        shapes[key] = f"{row[key]} seed {seed}"
                    yield dict(
                        label=f"net4-w{wave:03d}-i{instance}-{package['slug']}-{aim}",
                        wave=wave, bench_instance=instance, slug=package["slug"],
                        mode=package["mode"], pu=package["package"] or "TRUUTComp_t23",
                        aim=aim, draw=draw, network=profile, seed=431, move=887, **shapes,
                    )


def frozen_plan():
    plan = list(design())
    stream = io.StringIO()
    timing.write_csv(plan, stream)
    if stream.getvalue().encode() != (HERE / "network-plan.csv").read_bytes():
        raise ValueError("design differs from the committed Network plan")
    if (HERE / "timing.sha256").read_bytes() != (HERE / "network.sha256").read_bytes():
        raise ValueError("use the isolated study copy with Network pins")
    return plan


def audit(root, plan):
    paths = {}
    for path in repeatability.planned_paths(root, plan):
        paths.setdefault(path.name[16:], []).append(path)
    for r in plan:
        base = {k: r[k] for k in ("label", "wave", "bench_instance", "slug", "network", "aim", "draw")}
        try:
            candidates = paths.get(r["label"], [])
            if len(candidates) != 1:
                raise ValueError("missing or duplicate connection")
            row = repeatability.inspect_join(candidates[0], r, build=BUILD)
        except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
            row = {"review": str(exc) or type(exc).__name__}
        yield {**base, **row}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--launch", type=Path)
    action.add_argument("--audit", type=Path)
    args = parser.parse_args()
    if args.launch:
        repeatability.run_waves(args.launch, frozen_plan(), wide=True, prefix="net4.")
    elif args.audit:
        rows = list(audit(args.audit, frozen_plan()))
        timing.write_csv(rows, sys.stdout)
        sys.exit(int(any(r["review"] for r in rows)))
    else:
        timing.write_csv(list(design()), sys.stdout)

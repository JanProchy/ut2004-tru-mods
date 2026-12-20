"""The Network rows of a standard suite: four matched connections per scored cell.

The cal7 study measured the Network score outside the suite (docs/netbench/network-cal7.md), so a netcode added later
had no score. From std2 on the same design is part of the suite: body and head aim under the four Network profiles
(symmetric inbound, asymmetric inbound, nominal 100 and 150 ms), four draws each. A draw is one connection with its
own tc netem seeds for the four shaped directions, shared by both aims and every netcode, so the netcodes are compared
on the same random delays and losses. Target seed 431 and shooter movement seed 887 are those of cal7. So is the bench
instance: a profile's draw always runs on the same one (column 11), whatever the netcode, and the four draws of a cell
on four different ones. Queue the rows one draw at a time for all netcodes (four jobs), so every netcode is measured in
every part of the session; cal7 also shuffled the netcode order per draw, which a queue in lineup order does not.

std1 (DM-Rankin, the map of cal7) holds the same rows since 20 December 2026, with cal7's own netem seeds and
instances (network-plan.csv), so its draws are the study's connections measured by the suite's bench.

  network_rows.py std2      print the rows (suite-<name>.txt holds exactly these, test_reruns.py checks it)
"""

import hashlib
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import suite as S

PROFILES = ("sym", "asym", "100", "150")
AIMS = ("body", "head")
DRAWS = (1, 2, 3, 4)
DIRECTIONS = ("netem", "netem_in", "target", "target_in")
SEED, MOVE = 431, 887


def row_id(aim, profile, draw):
    return f"net-{aim}-{profile}-d{draw}"


def shape_of(profile, aim):
    """The suite row whose four netem shapes a Network cell reuses."""
    return f"lag-{aim}-{profile}-s1" if profile.isdigit() else f"in-{aim}-{profile}"


def netem_seed(suite, profile, draw, direction):
    """std1 took the cal7 study in (same map), so its draws are cal7's connections: the study's own seeds."""
    name = f"network-cal7-20261215/{profile}/{draw}/{direction}" if suite == "std1" else f"network-{suite}/{profile}/{draw}/{direction}"
    return int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big")


def rows(suite):
    """The 32 Network rows of a suite as load_suite rows, from the suite's own shapes of the same profiles."""
    shapes = {r["id"]: r for r in S.load_suite(suite)["rows"]}
    out = []
    for slot, profile in enumerate(PROFILES):
        for aim in AIMS:
            base = shapes[shape_of(profile, aim)]
            for draw in DRAWS:
                shaped = {d: f"{base[d]} seed {netem_seed(suite, profile, draw, d)}" for d in DIRECTIONS}
                out.append({"id": row_id(aim, profile, draw), "aim": aim, "seed": SEED, "move": str(MOVE), "tick": base["tick"],
                            "weapon": "lg", "part": S.row_part(row_id(aim, profile, draw)), **shaped,
                            "bench": 1 + (slot + draw - 1) % 4})
    return out


def line(r):
    cols = (r["id"], r["aim"], r["netem"], r["seed"], r["move"], r["target"], r["tick"], r["weapon"], r["netem_in"], r["target_in"], r["bench"])
    return "  ".join(shlex.quote(str(c)) for c in cols)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print("\n".join(line(r) for r in rows(sys.argv[1])))

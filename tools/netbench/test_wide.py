import collections
import tempfile
import unittest
from pathlib import Path

import repeatability
import wide


class WideStudy(unittest.TestCase):
    def test_complete_crossed_design(self):
        plan = list(wide.design())
        self.assertEqual(len({r["label"] for r in plan}), 104)
        self.assertEqual(len({r["slug"] for r in plan}), 13)
        self.assertEqual(len({v for seeds in wide.SEEDS for v in seeds}), 16)
        waves = collections.defaultdict(list)
        pairs = collections.defaultdict(list)
        for r in plan:
            waves[r["wave"]].append(r)
            pairs[r["slug"], r["aim"], r["network"]].append(r)
        self.assertEqual(len(waves), 26)
        for rows in waves.values():
            self.assertEqual({r["bench_instance"] for r in rows}, {1, 2, 3, 4})
            self.assertEqual(len({r["slug"] for r in rows}), 4)
            self.assertEqual(len({(r["aim"], r["network"]) for r in rows}), 4)
        self.assertEqual(len(pairs), 52)
        for a, b in pairs.values():
            self.assertNotEqual(a["bench_instance"], b["bench_instance"])
            for k in wide.timing.DIRECTIONS:
                self.assertNotEqual(a[k], b[k])

    def test_launch_matches_exact_plan(self):
        for row in wide.design():
            args = [str(row[k]) for k in ("label", "mode", "aim", "netem", "seed", "pu")]
            env = {k.upper(): str(v) for k, v in row.items()}
            wide.check_launch(args, env)
            with self.assertRaises(ValueError):
                wide.check_launch(args, env | {"TARGET_IN": "none"})
            with self.assertRaises(ValueError):
                wide.check_launch(args[:-1] + ["Other"], env)

    def test_head_rate_uses_all_attempts(self):
        a = {
            "aim": "head",
            "review": "",
            "shots": 120,
            "hits": 60,
            "head_hits": 30,
            "still_pct": 4,
            "shooter_still_pct": 5,
        }
        b = a | {"head_hits": 42}
        self.assertEqual(repeatability.compare(a, b)["head_pp"], 10)
        self.assertEqual(repeatability.compare(a, b)["review"], "")
        self.assertEqual(repeatability.compare(a, b | {"head_hits": 43})["review"], "head_pp")

    def test_missing_connections_stay_in_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "results").mkdir()
            with (root / "plan.csv").open("w") as stream:
                wide.timing.write_csv(list(wide.design()), stream)
            rows, pairs = wide.audit(root)
            self.assertEqual((len(rows), len(pairs)), (104, 52))
            self.assertTrue(all(p["review"] == "invalid pair" for p in pairs))

    def test_sensitivity_deduplicates_without_changing_primary_outcome(self):
        hit = {"who": "t", "by": "1", "type": "DamTypeSniperShot", "head": "0", "odmg": "70", "t": "2"}
        low = hit | {"odmg": "35", "t": "4"}
        rows = [hit, low, low]
        evidence = repeatability.damage_check(rows, [hit], {"2", "4"})
        self.assertEqual(evidence, {"below_cutoff_records": 2, "any_damage_events": 2})
        with self.assertRaises(ValueError):
            repeatability.damage_check(rows, [], {"2", "4"})

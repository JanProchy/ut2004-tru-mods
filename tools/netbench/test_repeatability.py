import tempfile
import unittest
from pathlib import Path

import calibration
import repeatability as study


class Repeatability(unittest.TestCase):
    def test_plan_crosses_all_instances_and_draws(self):
        plan = list(study.design())
        self.assertEqual(len({r["label"] for r in plan}), 16)
        for package in study.PACKAGES:
            rows = [r for r in plan if r["pu"] == package]
            self.assertEqual({r["bench_instance"] for r in rows}, {1, 2, 3, 4})
            self.assertEqual([r["draw"] for r in rows], [1, 2, 2, 1])
        for draw in (1, 2):
            profiles = {
                (r["seed"], r["move"], *(r[k] for k in study.timing.DIRECTIONS))
                for r in plan
                if r["draw"] == draw
            }
            self.assertEqual(len(profiles), 1)
        self.assertEqual(len({x for draw in study.DRAWS for x in draw[2:]}), 8)

    def test_missing_and_modified_runs_cannot_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "results").mkdir()
            with (root / "plan.csv").open("w") as stream:
                study.timing.write_csv(list(study.design()), stream)
            rows, pairs = study.audit(root)
            self.assertEqual(len(rows), 16)
            self.assertEqual(len(pairs), 8)
            self.assertTrue(all(r["review"] == "invalid pair" for r in pairs))
            (root / "plan.csv").write_text("empty\n")
            with self.assertRaisesRegex(ValueError, "modified"):
                study.audit(root)

    def test_gaps_preserve_thresholds_and_invalid_pairs(self):
        a = {"hits": 80, "shots": 100, "still_pct": 4, "shooter_still_pct": 7, "review": ""}
        self.assertFalse(study.compare(a, a | {"hits": 70, "still_pct": 9})["review"])
        for key, value, flag in (
            ("hits", 69, "registration_pp"),
            ("shots", 103, "event_gap"),
            ("still_pct", 10, "target_still_pp"),
            ("shooter_still_pct", 1, "shooter_still_pp"),
        ):
            self.assertIn(flag, study.compare(a, a | {key: value})["review"])
        self.assertEqual(study.compare(a, {"review": "missing"}), {"review": "invalid pair"})

    def test_numbered_controls_fail_closed(self):
        rows = [{"t": i * 2, "n": i, "mode": "0"} for i in range(1, 51)]
        calibration.numbered_events(rows, rows)
        for wrong in (rows[:-1], rows[::-1], rows[:-1] + [rows[-1] | {"mode": "1"}]):
            with self.assertRaises(ValueError):
                calibration.numbered_events(rows, wrong)

    def test_external_packages_are_restricted_to_paced_cal6_review(self):
        import os
        import subprocess

        env = {
            "PATH": os.environ["PATH"],
            "PU": study.PACKAGES[2],
            "PB": "TRUNetBench_cal6",
            "NB_REPEAT": "1",
            "NB_NO_FEED": "1",
            "NB_TIMING": "1",
            "TARGET": "none",
            "NB_URL": "NBProbe=3?NBPeriod=2",
        }
        for change in (
            {"NB_REPEAT": "0"},
            {"NB_NO_FEED": "0"},
            {"NB_TIMING": "0"},
            {"NB_URL": "NBProbe=3?NBPeriod=0"},
            {"PB": "TRUNetBench_cal5"},
            {"PU": "other"},
        ):
            result = subprocess.run(
                ["bash", study.HERE / "run.sh", "invalid", "newnet", "body", "240"],
                env=env | change,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"HOME: unbound", result.stderr)

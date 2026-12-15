import os
import subprocess
import unittest
from pathlib import Path

import calibration


class Calibration(unittest.TestCase):
    def setUp(self):
        self.shots = [{"n": i, "t": i * 2} for i in range(1, 41)]
        self.clocks = [
            {"n": i, "received": 100 + i * 2, "observed": 100 + i * 2 + 0.01 * i} for i in range(1, 41)
        ]
        self.events = [
            {"t": r["observed"], "new": "1", "pdt": 100 + i * 10} for i, r in enumerate(self.clocks)
        ]

    def test_wait_separate_from_elapsed_receipt_offset(self):
        stats = calibration.clock(self.shots, self.clocks, self.events)
        self.assertEqual(stats["receipt_shift_ms"], 0)
        self.assertEqual(stats["wait_shift_ms"], 200)
        self.assertEqual(stats["rewind_shift_ms"], 200)

    def test_unpaired_or_stale_reports_fail(self):
        for rows in (self.clocks[1:], self.clocks[::-1], self.clocks[:-1] + [self.clocks[-2]]):
            with self.assertRaises(ValueError):
                calibration.clock(self.shots, rows, self.events)
        self.events[-1]["new"] = "0"
        with self.assertRaises(ValueError):
            calibration.clock(self.shots, self.clocks, self.events)

    def test_displacement_overrides_reported_velocity(self):
        samples = [{"t": 1 + i * 0.1, "x": x, "y": 0, "speed": 440} for i, x in enumerate((0, 0, 1, 40, 80))]
        self.assertEqual(calibration.motion(samples)["longest_still_s"], 0.2)
        samples[-1]["t"] = 4
        with self.assertRaises(ValueError):
            calibration.motion(samples)

    def test_calibration_cannot_use_feed_or_append_options(self):
        for extra in (
            {"NB_NO_FEED": "0"},
            {"NB_URL": "NBProbe=2?NBPeriod=2?NBMove=1"},
            {"NB_TIMING": "0"},
        ):
            env = {
                "PATH": os.environ["PATH"],
                "PB": "TRUNetBench_cal6",
                "PU": "TRUUTComp_v16",
                "NB_TIMING": "1",
                "NB_NO_FEED": "1",
                "NB_URL": "NBProbe=1?NBPeriod=0",
                "TARGET": "none",
            }
            res = subprocess.run(
                ["bash", Path(__file__).with_name("run.sh"), "test", "newnet", "body", "120"],
                env=env | extra,
                capture_output=True,
                check=False,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Invalid isolated calibration", res.stderr)

    def test_motion_and_timing_review_are_independent(self):
        row = {
            "resets": 0,
            "still_pct": 10,
            "longest_still_s": 0.99,
            "median_speed": 350,
            "max_depth_uu": 100,
            "period": 2,
            "wait_max_ms": 49,
            "wait_shift_ms": -19,
        }
        self.assertEqual(calibration.review(row), "")
        for field, value, flag in (
            ("resets", 1, "reset"),
            ("longest_still_s", 1, "motion"),
            ("still_pct", 11, "motion"),
            ("median_speed", 349, "motion"),
            ("max_depth_uu", 101, "depth"),
            ("wait_max_ms", 50, "wait"),
            ("wait_shift_ms", -20, "wait"),
        ):
            self.assertEqual(calibration.review(row | {field: value}), flag)
        self.assertEqual(calibration.review(row | {"period": 0, "wait_max_ms": 100}), "")

    def test_missing_validation_block_is_not_a_pass(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            calibration.validate([], [])

    def test_launch_plan_matches_validation(self):
        import shutil
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = shutil.copy(Path(__file__).with_name("calibrate.sh"), root)
            (root / "run.sh").write_text(
                'echo "label=$1 mode=$2 aim=$3 secs=$4 netem=$5 seed=$6 tick=$7 map=$8 fps=$FPS '
                'netspeed=$NETSPEED move=$MOVE target=$TARGET bench_instance=$BENCH_INSTANCE"\n'
                'echo "pu=$PU pb=$PB nb_url=$NB_URL${NETEM_IN:+ netem_in=$NETEM_IN}${TARGET_IN:+ target_in=$TARGET_IN}"\n'
            )
            paths, rows = [], []
            for i in range(1, 5):
                d = root / str(i)
                d.mkdir()
                output = subprocess.check_output(
                    ["bash", script, str(i), "test"], text=True, env={"HOME": tmp, "PATH": os.environ["PATH"]}
                )
                (d / "run.txt").write_text(output)
                info = calibration.suite.parse_run_txt(d / "run.txt")
                paths.append(d)
                rows.append(
                    {
                        "build": info["pb"],
                        "game_seed": info["seed"],
                        "move": info["move"],
                        "probe": 3,
                        "period": int(info["nb_url"][-1]),
                        "review": "",
                    }
                )
            calibration.validate(paths, rows)
            with self.assertRaises(ValueError):
                calibration.validate(paths[:-1], rows[:-1])
            rows[-1]["review"] = "reset"
            with self.assertRaisesRegex(ValueError, "review"):
                calibration.validate(paths, rows)


class ShooterLane(unittest.TestCase):
    def setUp(self):
        self.samples = [
            {
                "t": str(1 + i / 10),
                "x": str(i * 30),
                "y": str(i * 40),
                "speed": "440",
                "hidden": "0",
                "reset": "0",
                "leash": "450",
            }
            for i in range(6)
        ]
        self.events = [{"sv": str(v)} for v in (0, 120, 440, 440)]
        self.row = {
            "build": "TRUNetBench_cal6",
            "probe": 3,
            "period": 0,
            "resets": 0,
            "still_pct": 3,
            "longest_still_s": 0.22,
            "median_speed": 439,
            "max_depth_uu": 34,
            "move": "664",
            "shots": len(self.events),
        }

    def trace(self, resets=()):
        return calibration.shooter_trace(self.samples, resets, self.events, 1, 1.5)

    def test_radial_leash_and_independent_activity_checks(self):
        row = self.row | self.trace()
        self.assertEqual(row["shooter_radius_uu"], 250)
        self.assertEqual(calibration.review(row), "")
        for key, value, flag in (
            ("shooter_total_resets", 1, "shooter reset"),
            ("shooter_radius_uu", 400, "shooter lane"),
            ("shooter_hidden_s", 1, "shooter lane"),
            ("shooter_still_pct", 21, "shooter motion"),
            ("shooter_median_speed", 299, "shooter motion"),
            ("shooter_longest_still_s", 1, "shooter motion"),
            ("shooter_moving_events", 2, "shooter motion"),
            ("move", "", "stationary drift"),
        ):
            self.assertEqual(calibration.review(row | {key: value}), flag)

    def test_frozen_positions_fail_even_with_high_reported_speed(self):
        for r in self.samples:
            r.update(x="0", y="0")
        row = self.row | self.trace()
        self.assertEqual(calibration.review(row), "shooter motion")
        self.assertEqual(calibration.review(row | {"move": ""}), "")

    def test_incomplete_or_modified_evidence_fails(self):
        with self.assertRaisesRegex(ValueError, "truncated"):
            calibration.shooter_trace([], [], self.events, 1, 2)
        with self.assertRaisesRegex(ValueError, "reset log"):
            self.trace([{"t": "1.15", "resets": "1"}])
        self.samples[2]["leash"] = "500"
        with self.assertRaisesRegex(ValueError, "leash"):
            self.trace()

    def test_reset_before_first_event_is_not_hidden(self):
        for r in self.samples:
            r["reset"] = "1"
        row = self.row | self.trace([{"t": "0.5", "resets": "1"}])
        self.assertEqual(calibration.review(row), "shooter reset")


class InputWindow(unittest.TestCase):
    def test_requires_movement_only_at_open_and_complete_drain(self):
        window = {"t": "5", "stop": "245", "sv": "300"}
        drain = {"t": "247", "n": "2"}
        presses = [{"t": "5"}, {"t": "244.99"}]
        shots = [{"t": "5.01"}, {"t": "245.01"}]
        calibration.verify_window([window], [drain], presses, shots, True)
        calibration.verify_window([window | {"sv": "0"}], [drain], presses, shots, False)
        with self.assertRaisesRegex(ValueError, "before movement"):
            calibration.verify_window([window | {"sv": "0"}], [drain], presses, shots, True)
        for incomplete in ([], [drain | {"n": "1"}], [drain | {"t": "246"}], [drain, drain]):
            with self.assertRaisesRegex(ValueError, "drain"):
                calibration.verify_window([window], incomplete, presses, shots, True)
        with self.assertRaisesRegex(ValueError, "outside"):
            calibration.verify_window([window], [drain], presses + [{"t": "245.1"}], shots, True)


class RegistrationEvidence(unittest.TestCase):
    def test_tolerance_requires_matching_damage(self):
        events = [{"res": "TOL", "t": "260.09"}]
        calibration.verify_outcomes(events, [{}], [{"t": "260.09"}])
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            calibration.verify_outcomes(events, [{}], [{"t": "261.00"}])
        with self.assertRaisesRegex(ValueError, "unexpected"):
            calibration.verify_outcomes([{"res": "OTHER"}], [{}], [{"t": "260.09"}])

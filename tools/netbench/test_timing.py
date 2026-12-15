"""Offline regression tests for the pinned, isolated two-instance timing study."""
from collections import Counter
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import timing
import movement_audit


class Timing(unittest.TestCase):
    def test_staged_check_does_not_accept_excess_hits_with_zero_loss(self):
        verify = runpy.run_path(str(HERE / "check-staged.py"))["verify_observations"]
        row = dict(weapon="lg", aim="body", label="test")
        with self.assertRaisesRegex(ValueError, "invalid LG hit count"):
            verify(row, dict(shots=158, hits=159, unreg_pct=0.0))
        verify(row, dict(shots=158, hits=158, unreg_pct=0.0))

    def test_motion_screen_reports_both_views_and_never_treats_missing_as_zero(self):
        samples = [dict(mover="test"), dict(sv="0"), dict(sv="440")]
        shots = [dict(tv=str(speed)) for speed in [0, 0, 5, 420]]
        self.assertEqual(movement_audit.movement(shots, samples), dict(
            speed_samples=4, zero_speed_shots=2, longest_zero_run=2,
            target_samples=2, target_zero_samples=1, motion_flag="review motion"))
        self.assertEqual(movement_audit.movement(shots[1:], samples)["motion_flag"], "")
        self.assertEqual(movement_audit.movement(shots + [{}], samples)["motion_flag"], "missing telemetry")
        self.assertEqual(movement_audit.movement(shots, [])["motion_flag"], "missing telemetry")

    def test_draws_cross_instances_and_packages(self):
        rows = list(timing.design())
        self.assertEqual(len({r["label"] for r in rows}), 32)
        self.assertEqual(set(Counter((r["instance"], r["source_draw"], r["package"]) for r in rows).values()), {2})
        for i in (2, 3):
            for pos in range(4):
                self.assertEqual({r["package"] for r in rows if r["instance"] == i and r["position"] % 4 == pos},
                                 set(timing.PACKAGES))
        for draw in (2, 3):
            profiles = {tuple(r[k] for k in timing.DIRECTIONS) for r in rows if r["source_draw"] == draw}
            self.assertEqual(len(profiles), 1)
            self.assertEqual(len(set(profiles.pop())), 4)

    def test_timing_runner_routes_and_rejects_modified_plans(self):
        with patch.dict(os.environ, UT_ADMIN_URL="http://localhost"), tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = runpy.run_path(str(HERE / "runner.py"))
            parts = [[r for r in timing.design() if r["instance"] == i] for i in (2, 3)]
            job = dict(kind="set", id="1234abcd", set="review-timing-20261214", secs=240, parts=parts)
            commands = runner["commands"](job, root)
            plan, batch = runner["review_plan"](job, commands, root)
            self.assertEqual(batch, "timing")
            self.assertTrue((plan / "plan.csv").exists())
            for i, (_, env) in enumerate(commands, 2):
                self.assertEqual(env["BENCH_INSTANCE"], str(i))
                self.assertEqual(env["NB_TIMING"], "1")
                self.assertEqual(env["OUT"], str(plan / "results-timing"))
            with self.assertRaisesRegex(ValueError, "32 joins"):
                timing.check(plan)
            with self.assertRaisesRegex(ValueError, "dated review"):
                runner["review_plan"](dict(job, set="regular"), commands, root)
            parts[0][0]["seed"] = 194
            with self.assertRaises(ValueError):
                runner["review_plan"](dict(job, id="1234abce"), runner["commands"](job, root), root)

    def test_pins_require_exact_file_set_and_bytes(self):
        name = "UTCompv20.ini"
        line = f"PIN {timing.PINS[name]} {name}\n"
        timing.verify_pins(line, [name])
        for bad in ("", line + line, line.replace(timing.PINS[name], "0" * 64)):
            with self.assertRaises(ValueError):
                timing.verify_pins(bad, [name])
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / name
            target.write_bytes((HERE / "netcodes/UTCompv20__nn.ini").read_bytes())
            cmd = ["bash", str(HERE / "verify-timing.sh"), str(target)]
            self.assertEqual(subprocess.check_output(cmd, text=True), line)
            target.write_text("changed")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def test_elapsed_shift_ignores_clock_origin_and_requires_pairs(self):
        client = [dict(t=i * 1.6) for i in range(60)]
        events = [dict(t=i * 1.602 + 13, res="HIT", pdt=120) for i in range(60)]
        events[-1].update(res="UNREG", pdt=400)
        self.assertEqual(timing.cadence(client, events), dict(elapsed_shift_ms=60, above_350ms=1, unreg_above_350ms=1))
        with self.assertRaises(ValueError):
            timing.cadence(client[:-1], events)

    def test_windows_use_paired_differences_and_reject_duplicate_events(self):
        events = [dict(t=i, pdt=i+100, ping=100, res="HIT") for i in range(60)]
        events[-1]["res"] = "UNREG"
        result = timing.windows(events)
        self.assertEqual((result["early_excess_ms"], result["late_excess_ms"], result["late_unreg"]), (14.5, 44.5, 1))
        for bad in (events[:-1], events + events[-1:]):
            with self.assertRaises(ValueError):
                timing.windows(bad)


if __name__ == "__main__":
    unittest.main()

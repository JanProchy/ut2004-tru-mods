import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze
import replay


class ShotTelemetryTest(unittest.TestCase):
    def test_fire_diagnostics_are_not_shots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "client.log").write_text("ScriptLog: NBSHOT body=1\n")
            (path / "server.log").write_text(
                "ScriptLog: TRUNET firediag ev=start pid=2\n"
                "ScriptLog: TRUNET shot t=25 pid=2 ping=100 pdt=125 rep=0 bel=1 "
                "res=HIT sv=440 hd=-1\n"
                "ScriptLog: NBHIT head=0\n"
                "ScriptLog: TRUNET stopfix pid=2 held=12\n"
                "ScriptLog: TRUNET shot t=27 rep=1")  # interrupted write
            result = analyze.result(path)
            self.assertEqual(result["tel"], {"HIT": 1, "rep0_pct": 100.0})
            self.assertEqual(result["moving_pct"], 100.0)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                analyze.main(path)
            self.assertIn("shooter moving at 1/1 shots", output.getvalue())

    def test_diagnostics_alone_cannot_provide_missing_client_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "server.log").write_text("ScriptLog: TRUNET firediag ev=stop pid=2\n")
            result = analyze.result(path)
            self.assertIsNone(result["tel"])
            self.assertEqual(result["shots"], 0)


class HitAttributionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        (self.path / "run.txt").write_text("mode=newnet aim=body pb=TRUNetBench_t19 weapon=lg\n")
        (self.path / "client.log").write_text("ScriptLog: NBSHOT n=1 body=1\n")

    def test_stray_rocket_cannot_hide_a_missed_shot(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT t=26.61 dmg=88 type=DamTypeRocket head=0\n")
        result = analyze.result(self.path)
        self.assertEqual(result["hits"], 0)
        self.assertEqual(result["unreg_pct"], 100)
        self.assertEqual(result["excluded_hit_types"], {"DamTypeRocket": 1})
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            analyze.main(self.path)
        self.assertIn("server hits:  0", output.getvalue())
        self.assertIn("DamTypeRocket", output.getvalue())

    def test_impossible_count_cannot_be_scored_as_perfect(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeSniperShot head=0\n" * 2)
        with self.assertRaisesRegex(ValueError, "exceed"):
            analyze.result(self.path)

    def test_lost_client_log_cannot_be_scored_from_server_reports(self):
        (self.path / "client.log").unlink()
        (self.path / "server.log").write_text(
            "ScriptLog: TRUNET shot t=25 bel=1 res=HIT\nScriptLog: NBHIT type=DamTypeSniperShot head=0\n")
        with self.assertRaisesRegex(analyze.InvalidObservation, "without recorded client shots"):
            analyze.result(self.path)

    def test_unknown_damage_type_needs_review(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=CustomDamage head=0\n")
        with self.assertRaisesRegex(ValueError, "CustomDamage"):
            analyze.result(self.path)

    def test_unscorable_run_exits_cleanly_and_drops_the_stale_summary(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeSniperShot head=0\n" * 2)
        (self.path / "result.json").write_text('{"unreg_pct": 0.0}\n')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(analyze.cli(self.path), 2)
        self.assertIn("invalid observation: 2 LG hits exceed 1", err.getvalue())
        self.assertFalse((self.path / "result.json").exists())

    def test_scorable_run_writes_the_summary(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeSniperShot head=0\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(analyze.cli(self.path), 0)
        self.assertEqual(json.loads((self.path / "result.json").read_text())["hits"], 1)

    def test_calibration_builds_share_the_lg_attribution_check(self):
        for version in range(1, 8):
            (self.path / "run.txt").write_text(f"pb=TRUNetBench_cal{version} weapon=lg\n")
            (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeRocket head=0\n")
            self.assertEqual(analyze.result(self.path)["hits"], 0)

    def test_known_head_hit_survives_filter(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeSniperHeadShot head=1\n")
        self.assertEqual(analyze.result(self.path)["hits"], 1)


class ReplayTest(unittest.TestCase):
    def test_compare_separates_cache_drift_from_reanalysis_without_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "run.txt").write_text("mode=stock aim=body\n")
            (d / "client.log").write_text("ScriptLog: NBSHOT body=1\n")
            (d / "server.log").write_text("ScriptLog: NBHIT head=0\n")
            original = analyze.result(d)
            stored = dict(original, hits=0)
            (d / "result.json").write_text(json.dumps(stored))
            before = {p.name: p.read_bytes() for p in d.iterdir()}
            self.assertEqual(replay.compare(d, dict(stored, shots=2)),
                             {"selection_vs_disk": ["shots"], "disk_vs_replay": ["hits"]})
            self.assertEqual(before, {p.name: p.read_bytes() for p in d.iterdir()})
            (d / "client.log").unlink()
            self.assertEqual(replay.compare(d, original), {"missing_files": ["client.log"]})

    def test_dotted_metric_and_added_null_are_visible(self):
        self.assertEqual(replay.changes({"w": {"m.rate": {"n": 2}}}, {"w": {"m.rate": {"n": 3, "lo": None}}}),
                         ["w.m.rate.lo", "w.m.rate.n"])


if __name__ == "__main__":
    unittest.main()

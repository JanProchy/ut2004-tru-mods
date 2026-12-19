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
import wmetrics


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

    def duel(self, path, target=True):
        def log(obs, own, jumps, man):
            line = "ScriptLog: NBSMOOTH t=9 role={} frames=6000 secs=60 snaps={} snapsum={} max={} tele=0 bins=5990,0,0,0,{},0,0 man={}\n"
            m = lambda n: ",".join(["0/0/0"] * 4 + [f"{n}/6000/{20 * n}"] + ["0/0/0"] * 3)
            return (line.format("self", own, 20 * own, 30, own, m(own)) + line.format("obs", obs, 20 * obs, 40, obs, m(obs))
                    + f"ScriptLog: NBANGLE t=9 frames=6000 secs=60 snaps={jumps} snapsum={jumps / 2} max=1.5 tele=0 bins=0,0,0,0,0,0,0\n"
                    + f"ScriptLog: NBMAN t=9 wall=0 okcount=0/0,0/0,0/0,0/0,{man}/10,0/0,0/0,0/0\n")
        (path / "client.log").write_text(log(10, 4, 20, 7))
        if target:
            (path / "target.log").write_text(log(30, 8, 40, 9))
        (path / "server.log").write_text("ScriptLog: NBDUEL t=9 ticks=1000 sstill=30 tstill=10 dmin=800 dmax=2000\n")
        return analyze.result(path)

    def test_duel_pools_both_directions(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.duel(Path(tmp))
            self.assertEqual((r["smooth"]["secs"], r["smooth"]["snaps"], r["snaps_min"]), (120, 40, 20.0))
            self.assertEqual((r["smooth"]["mean_uu"], r["smooth"]["max_uu"]), (20, 40))
            self.assertEqual(r["smooth"]["by_maneuver"]["dodge"]["snaps"], 40)
            self.assertEqual(r["smooth_self"]["snaps"], 12)
            self.assertEqual(r["duel"]["view"]["snaps_min"], 30.0)
            self.assertEqual(r["duel"]["shooter"], {"sees_min": 10.0, "own_min": 4.0, "view_min": 20.0})
            self.assertEqual((r["duel"]["still_pct"], r["duel"]["dist_uu"]), ([3.0, 1.0], [800, 2000]))
            self.assertEqual(r["maneuvers"]["dodge"], {"ok": 16, "count": 20})

    def test_duel_with_one_client_log_has_no_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.duel(Path(tmp), target=False)
            self.assertIsNone(r["smooth"])
            self.assertNotIn("snaps_min", r)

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

    def test_the_new_maps_build_has_the_lg_attribution_check(self):
        (self.path / "run.txt").write_text("mode=newnet aim=body map=DM-NetBench pb=TRUNetBench_t36 weapon=lg\n")
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeSniperShot head=0\n" * 2)
        with self.assertRaisesRegex(ValueError, "exceed"):
            analyze.result(self.path)

    def test_a_run_that_stops_shooting_is_invalid(self):
        (self.path / "run.txt").write_text("mode=newnet aim=body map=DM-NetBench pb=TRUNetBench_t36 weapon=trans\n")
        (self.path / "server.log").write_text("")
        for end, valid in ((35, True), (140, False)):
            (self.path / "client.log").write_text(
                f"ScriptLog: NBSHOT t=10.0 n=1 body=1\nScriptLog: NBSHOT t=12.5 n=2 body=1\nScriptLog: NBCSTAT t={end}.0 fps=250\n")
            if valid:
                self.assertEqual(analyze.result(self.path)["shots"], 2)
            else:
                with self.assertRaisesRegex(analyze.InvalidObservation, "no shot for"):
                    analyze.result(self.path)

    def test_calibration_builds_share_the_lg_attribution_check(self):
        for version in range(1, 8):
            (self.path / "run.txt").write_text(f"pb=TRUNetBench_cal{version} weapon=lg\n")
            (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeRocket head=0\n")
            self.assertEqual(analyze.result(self.path)["hits"], 0)

    def test_known_head_hit_survives_filter(self):
        (self.path / "server.log").write_text("ScriptLog: NBHIT type=DamTypeSniperHeadShot head=1\n")
        self.assertEqual(analyze.result(self.path)["hits"], 1)


class ProjectileMissTest(unittest.TestCase):
    """A grenade the target walks away from misses on both sides: no netcode error, and no evidence of one either."""

    def result(self, shots):
        """shots = (damage on the shooter's screen, damage on the server) of each grenade."""
        client, server = [], ["NBCFG weapon id=gl mode=0 aimkind=0"]
        for n, (seen, dmg) in enumerate(shots, 1):
            t = 10 * n
            client += [f"NBSHOT t={t} n={n} body=1 mode=0 w=gl p=-1.00 edmg=0 proj=1",
                       f"NBPROJ t={t + .04} id={n} cls=Grenade shot={n} ms=40 d0=100 v=1000 ho=0 jump=0 dx=1000 dy=0 dz=0",
                       f"NBPEND t={t + 2} id={n} age=1.96 x=0 y=0 z=0 direct=0 sdmg={seen} td=50 corr=0 corrmax=0 hid=1 shot={n}"]
            server += [f"NBSSHOT t={t} mode=0 n={n} bang=-1 tv=0 sh=-1 down=0 since=0",
                       f"NBPROJ t={t} id={n} cls=Grenade shot={n} hid=0 x=0 y=0 z=0 v=1000 dx=1000 dy=0 dz=0"]
            if dmg:
                server.append(f"NBDMG t={t + 2} odmg={dmg} dmg={dmg} type=DamTypeONSGrenade head=0 who=t by=1")
            server.append(f"NBPEND t={t + 2} id={n} age=2 x=0 y=0 z=0 td=50 hit={int(dmg > 0)} hdmg={dmg} shot={n}")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "run.txt").write_text("mode=newnet aim=body weapon=gl\n")
            for name, lines in (("client", client), ("server", server)):
                (path / f"{name}.log").write_text("".join(f"ScriptLog: {x}\n" for x in lines))
            return analyze.result(path)

    def test_misses_on_both_sides_stay_out_of_the_rate(self):
        r = self.result([(80, 80)] * 3 + [(80, 0)] + [(0, 0)] * 6)
        self.assertEqual((r["shots"], r["hits"], r["unreg_pct"]), (10, 3, 25.0))
        self.assertEqual(r["w"]["metrics"]["proj.unreg_pct"]["n"], 4)

    def test_run_without_a_seen_hit_has_no_rate(self):
        r = self.result([(0, 0)] * 5)
        self.assertEqual((r["shots"], r["hits"]), (5, 0))
        self.assertIsNone(r["unreg_pct"])
        self.assertIsNone(r["unreg_ci"])


class TusRoundTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        (self.path / "run.txt").write_text("mode=game aim=body pb=TRUNetBench_t19 weapon=lg\n")
        (self.path / "client.log").write_text("ScriptLog: NBSHOT n=1 body=1\n")

    def write_server(self, *rows):
        (self.path / "server.log").write_text("".join(f"ScriptLog: {r}\n" for r in rows))

    def test_live_round_before_first_shot_scores(self):
        self.write_server("NBTUSROUND t=18.1 event=shorten from=7 now=1 shots=0 hits=0",
                          "NBTUSROUND t=19.0 event=live shots=0 hits=0",
                          "NBTUSROUND t=20.0 event=tick countdown=0 remain=3599 shots=0 hits=0",
                          "NBHIT type=DamTypeSniperShot head=0")
        self.assertEqual(analyze.result(self.path)["unreg_pct"], 0)

    def invalid(self, pattern, *rows):
        self.write_server(*rows)
        with self.assertRaisesRegex(analyze.InvalidObservation, pattern):
            analyze.result(self.path)

    def test_shots_during_round_start_countdown_are_invalid(self):
        self.invalid("before the TUS round went live", "NBTUSROUND t=21.0 event=live shots=2 hits=0")

    def test_live_without_a_shot_count_is_invalid(self):
        self.invalid("before the TUS round went live", "NBTUSROUND t=21.0 event=live shots=? hits=?")

    def test_probe_without_live_round_is_invalid(self):
        self.invalid("never went live", "NBTUSROUND t=20.0 event=tick countdown=3 remain=3600 shots=1 hits=0")

    def test_unreadable_round_state_is_invalid(self):
        self.invalid("could not read", "NBTUSROUND t=0.1 event=error what=SpawnCountdown-unreadable")

    def test_negative_overtime_clock_is_invalid(self):
        live = "NBTUSROUND t=19.0 event=live shots=0 hits=0"
        self.invalid("round time ran out", live, "NBTUSROUND t=78.0 event=tick countdown=0 remain=1 shots=30 hits=30",
                     "NBTUSROUND t=80.0 event=tick countdown=0 remain=-1 shots=31 hits=31",
                     "NBTUSROUND t=82.0 event=tick countdown=0 remain=-3 shots=32 hits=32")

    def test_round_restart_is_invalid(self):
        live = "NBTUSROUND t=19.0 event=live shots=0 hits=0"
        self.invalid("restarted", live, "NBTUSROUND t=140.0 event=countdown now=4 shots=70 hits=70",
                     "NBTUSROUND t=144.0 event=live shots=72 hits=70")
        self.invalid("restarted", live, "NBTUSROUND t=141.0 event=tick countdown=3 remain=3600 shots=71 hits=70")

    def test_unreadable_clock_after_live_is_invalid(self):
        self.invalid("unreadable round clock", "NBTUSROUND t=19.0 event=live shots=0 hits=0",
                     "NBTUSROUND t=20.0 event=tick countdown=0 remain= shots=1 hits=1")

    def test_pre_match_clock_samples_are_ignored(self):
        self.write_server("NBTUSROUND t=2.0 event=tick countdown=0 remain=0 shots=0 hits=0",
                          "NBTUSROUND t=16.0 event=countdown now=4 shots=0 hits=0",
                          "NBTUSROUND t=17.6 event=shorten from=4 now=1 shots=0 hits=0",
                          "NBTUSROUND t=18.7 event=live shots=0 hits=0",
                          "NBHIT type=DamTypeSniperShot head=0")
        self.assertEqual(analyze.result(self.path)["unreg_pct"], 0)

    def test_cli_rejects_before_reporting_and_drops_an_old_summary(self):
        (self.path / "result.json").write_text("{}\n")
        self.write_server("NBTUSROUND t=21.0 event=live shots=2 hits=0")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(analyze.cli(self.path), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertFalse((self.path / "result.json").exists())

    def test_runs_without_the_probe_are_unchanged(self):
        self.write_server("NBHIT type=DamTypeSniperShot head=0")
        self.assertEqual(analyze.result(self.path)["unreg_pct"], 0)


class LinkTest(unittest.TestCase):
    def check(self, ms):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "link.txt").write_text("".join(f"{i / 4} {m}\n" for i, m in enumerate(ms)) + "12\n250.5 -")
            analyze.link_check(tmp)

    def test_a_stalled_line_throws_the_run_away(self):
        self.check([20.0] * 900 + [1020.0] * 2)   # half a second
        self.check(([20.0] * 150 + [1020.0]) * 6)   # six single lost packets are no stall
        for ms in ([20.0] * 900 + [800.0] * 10, [20.0] * 900 + [-1], [20.0] * 900 + [3030.0] + [20.0] * 9, [20.0] * 50,
                   ([20.0] * 300 + [1020.0] * 2) * 2):
            with self.assertRaisesRegex(analyze.InvalidObservation, "the line to the bench host"):
                self.check(ms)
        with tempfile.TemporaryDirectory() as tmp:
            analyze.link_check(tmp)   # a run from before the line was measured

    def test_probes_that_waited_for_each_other_and_unordered_lines(self):
        # the first linkwatch.py started a probe only when the one before had answered
        blocking = [(i / 4, 20.0) for i in range(400)] + [(100.0, 1020.0), (101.02, 1030.0)] + [(102.05 + i / 4, 20.0) for i in range(400)]
        self.assertAlmostEqual(analyze.link_stalls(blocking), 1.27)
        self.assertEqual(analyze.link_stalls(blocking[::-1]), analyze.link_stalls(blocking))
        self.assertEqual(analyze.link_stalls([(i / 4, 20.0) for i in range(400)] + [(100.0, 1020.0)] + [(101.02 + i / 4, 20.0) for i in range(400)]), 0)

    def test_four_slow_probes_in_a_row_are_a_second_whatever_their_jitter(self):
        quiet = [(i / 4, 20.0) for i in range(400)]
        late = [(100.01, 1020.0), (100.25, 1020.0), (100.5, 1020.0), (100.75, 1020.0)]
        self.assertEqual(analyze.link_stalls(quiet + late + [(101 + i / 4, 20.0) for i in range(400)]), 1.0)
        self.assertEqual(analyze.link_stalls(quiet + late[:3] + [(100.75 + i / 4, 20.0) for i in range(400)]), 0.75)

    def test_the_probe_waits_for_running_probes_when_stopped(self):
        import socket, subprocess, sys, time
        # a port that never answers: on SIGTERM the open probes still report their two seconds
        with socket.socket() as s, tempfile.TemporaryDirectory() as tmp:
            s.bind(("127.0.0.1", 0)); s.listen(0)
            hold = []
            for _ in range(8):   # fill the backlog
                try:
                    hold.append(socket.create_connection(s.getsockname(), 0.2))
                except OSError:
                    break
            p = subprocess.Popen([sys.executable, "-I", str(Path(analyze.__file__).with_name("linkwatch.py")),
                                  "127.0.0.1", str(s.getsockname()[1]), tmp + "/link.txt"])
            time.sleep(0.6)
            p.terminate()
            self.assertEqual(p.wait(10), 0)
            lines = Path(tmp, "link.txt").read_text().splitlines()
            for c in hold:
                c.close()
        self.assertGreaterEqual(len(lines), 2)
        self.assertTrue(all(len(x.split()) == 2 for x in lines))


class ServerPushTest(unittest.TestCase):
    def test_a_push_the_engine_dropped_is_told_from_one_the_server_kept(self):
        rows = [{"n": "1", "pre": "-325", "push": "495", "v0": "-325/2"}, {"n": "2", "pre": "-18", "push": "492", "v0": "468/2"},
                {"n": "3", "pre": "-18", "push": "492"}]  # cut off
        self.assertEqual(wmetrics.server_pushes(rows), {"1": False, "2": True})

    def test_a_push_seen_by_a_turning_target_is_not_missing(self):
        self.assertTrue(wmetrics.push_unseen({"ms": "-1", "best": "115", "need": "245"}))
        self.assertTrue(wmetrics.push_unseen({"ms": "-1"}))
        self.assertFalse(wmetrics.push_unseen({"ms": "-1", "best": "206", "need": "246"}))
        self.assertFalse(wmetrics.push_unseen({"ms": "19"}))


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

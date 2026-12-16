"""Offline crossover, verification and provenance regressions."""
from collections import Counter
import json
from pathlib import Path
import runpy
import os
from unittest.mock import patch
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reruns
import suite
import status
import tick_study


class Reruns(unittest.TestCase):
    def test_review_coverage_excluded_even_without_no_feed(self):
        row = dict(id="lag", part="lag", aim="body", netem="", target="bot", tick=90, weapon="lg", seed=1, move="")
        sd = dict(rows=[row], secs=240)
        run = dict(row, state="done", label="stock-lag", mode="stock", result={}, secs=240, dir="20261214-120000")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "sets" / "sample" / "status.json"
            path.parent.mkdir(parents=True)
            for meta in (dict(review=True), dict(no_feed=True), dict(scenario=dict(name=" Review-Future "))):
                path.write_text(json.dumps(dict(runs=[run], **meta)))
                self.assertEqual(suite.index(sd, root), {})
            path.write_text(json.dumps(dict(runs=[run])))
            self.assertIn(("stock", "lag"), suite.index(sd, root))

    def test_missing_progress_does_not_confirm_shutdown(self):
        supervisor = runpy.run_path(str(HERE / "stream/utdv/supervise.py"))
        with patch("os.path.getmtime", side_effect=FileNotFoundError):
            self.assertIsNone(supervisor["ffmpeg_state"]()[0])

    def test_gate_requires_explicit_cached_permission(self):
        gate = runpy.run_path(str(HERE / "stream/utdv/gate.py"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "switch"
            with patch.dict(gate["cached"].__globals__, LASTON=str(path)):
                self.assertFalse(gate["cached"]())
                for text in ("", "bad", "False", "True"):
                    path.write_text(text)
                    self.assertEqual(gate["cached"](), text == "True")

    def test_game_package_validation(self):
        with patch.dict(os.environ, UT_ADMIN_URL="http://localhost", NB_NO_FEED="1"):
            runner = runpy.run_path(str(HERE / "runner.py"))
            with self.assertRaisesRegex(ValueError, "Package.GameClass"):
                runner["scenario_file"]([dict(mode="game", package="")], "test")

    def test_queued_review_feeds_admin_but_isolates_results(self):
        with patch.dict(os.environ, UT_ADMIN_URL="http://localhost", NB_NO_FEED="1"):
            runner = runpy.run_path(str(HERE / "runner.py"))
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                job = dict(kind="set", id="abcde123", set="review-network-20261214",
                           secs=240, parts=reruns.paired("network"))
                parts = runner["commands"](job, root)
                plan, batch = runner["review_plan"](job, parts, root)
                self.assertEqual(batch, "network")
                for i, (args, env) in enumerate(parts, 1):
                    self.assertNotIn("NB_NO_FEED", env)
                    self.assertEqual(env["NB_SCENARIO"], job["set"])
                    self.assertEqual(Path(env["OUT"]), plan / "results-network")
                    self.assertEqual((plan / f"network-{i}.txt").read_bytes(), Path(args[-1]).read_bytes())
                with self.assertRaises(FileExistsError):
                    runner["review_plan"](job, parts, root)
                self.assertIsNone(runner["review_plan"](dict(job, set="regular"), parts, root))

    def test_tick_batches_partition_the_same_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            batches = reruns.remaining(Path(tmp))
        labels = [r["label"] for parts in batches.values() for part in parts for r in part]
        self.assertEqual(len(set(labels)), 1794)
        self.assertEqual({k: sum(map(len, v)) for k, v in batches.items()},
                         {"pilot": 104, "core": 884, "weapons": 806})
        controls = {r["id"]: r for r in suite.load_suite("std1")["rows"]}
        for row in suite.load_suite("std1-120")["rows"]:
            self.assertEqual(dict(row, tick=90), controls[row["id"]])

    def test_tick_pairs_require_identical_bench_and_actual_rate(self):
        rows = {r["id"]: r for r in suite.load_suite("std1-120")["rows"] if r["part"] == "lag"}
        a, b = {}, {}
        def paired():
            return tick_study.compare(rows, a, b, {"key": "stock"})
        with tempfile.TemporaryDirectory() as tmp:
            for tick, idx in ((90, a), (120, b)):
                for rid in tick_study.PILOT:
                    d = Path(tmp) / str(tick) / rid
                    d.mkdir(parents=True)
                    info = dict(rows[rid], tick=tick, label="stock-" + rid, mode="stock", pb="test",
                                map="DM-Rankin", secs=240, fps=120, netspeed=25000)
                    (d / "run.txt").write_text(" ".join(f"{k}={v}" for k, v in info.items()))
                    result = dict(tick=tick, shots=100, head_shots=100, unreg_pct=2, head_lost_pct=6,
                                  ghost_pct=1, smooth={"secs": 240, "snaps": 8})
                    idx["stock", rid] = [dict(dir=d, result=result, _when="20261214")]
            self.assertEqual(paired()["pilot"]["120"]["dmg"], {"value": 3, "n": 400})
            self.assertEqual(paired()["core"], {"matched": 8, "required": 76})
            result["tick"] = 90
            self.assertEqual(paired()["pilot"], {"matched": 7, "required": 8})
            result["tick"] = 120
            with (d / "run.txt").open("a") as f:
                f.write(" pb=changed")
            self.assertNotIn("120", paired()["pilot"])

    def test_fleet_pairs_and_order(self):
        parts = reruns.paired("fleet")
        self.assertEqual(parts, reruns.paired("fleet"))
        self.assertEqual([len(p) for p in parts], [68] * 4)
        counts = Counter()
        for i, part in enumerate(parts, 1):
            for a, b in zip(part[::2], part[1::2]):
                self.assertNotEqual(a["package"], b["package"])
                self.assertEqual(a["label"].split("-", 1)[1], b["label"].split("-", 1)[1])
                self.assertTrue(a["label"].endswith(f"-check{i}"))
                for key in a.keys() - {"label", "package"}:
                    self.assertEqual(a[key], b[key])
                counts[a["label"].rsplit("-", 1)[0]] += 1
        self.assertEqual(set(counts.values()), {2})
        self.assertEqual(len(counts), 68)

    def test_network_seeds(self):
        draws = set()
        for part in reruns.paired("network"):
            self.assertEqual(len(part), 8 * len(suite.load_lineup()))
            for r in part:
                seeds = [r[field].split(" seed ")[1] for field in ("netem", "netem_in", "target", "target_in")]
                draws.update(seeds)
        self.assertEqual(len(draws), 4 * 8 * 4)

    def test_checker_requires_usable_observations(self):
        check = runpy.run_path(str(HERE / "check-staged.py"))["verify_observations"]
        movement = dict(aim="move", weapon="lg")
        for smooth in ({"secs": 5, "snaps": 1}, {"secs": 240}, {"secs": 90, "snaps": -1}):
            with self.assertRaisesRegex(ValueError, "snap count"):
                check(movement, {"smooth": smooth})
        check(movement, {"smooth": {"secs": 60, "snaps": 0}})
        row = dict(aim="body", weapon="redeemer", label="stock-w-redeemer")
        metrics = {"shot.client": {"v": 1}, "shot.server": {"v": 1}}
        result = dict(weapon="redeemer", w=dict(aim="body", metrics=metrics), shots=0)
        with self.assertRaisesRegex(ValueError, "weapon shots"):
            check(row, result)
        result["shots"] = 1
        with self.assertRaisesRegex(ValueError, "weapon outcome"):
            check(row, result)
        metrics["proj.unreg_pct"] = {"v": 0}
        check(row, result)

    def test_checker_rejects_mismatched_network_seed(self):
        verify = runpy.run_path(str(HERE / "check-staged.py"))["verify"]
        r = reruns.paired("fleet")[0][0]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "part.txt").write_text(suite.scenario_file([r], "test"))
            row = status.scenarios(d / "part.txt")[0]
            info = dict(r, pu=r["package"], bench_instance=1, secs=240, map="DM-Rankin", netspeed=25000, fps=120)
            (d / "run.txt").write_text(" ".join(f"{k}={v}" for k, v in info.items()))
            (d / "result.json").write_text(json.dumps(dict(client_fps=250, tick=100, smooth={"secs": 240, "snaps": 0},
                shots=160, unreg_pct=0, head_lost_pct=0, ghost_pct=0)))
            cap = "0.200" if r["package"].endswith("__fleet") else "0.125"
            (d / "server-start.txt").write_text("MaxHitscanRewind=" + cap)
            for key, f in (("netem", "client-netem"), ("netem_in", "client-netem-in"),
                           ("target", "target-netem"), ("target_in", "target-netem-in")):
                (d / (f + ".txt")).write_text("qdisc netem " + r[key])
            verify(row, d, 1)
            (d / "client-netem.txt").write_text("qdisc netem seed 0")
            with self.assertRaisesRegex(ValueError, "unverified netem"):
                verify(row, d, 1)

    def test_lag_export_records_observations(self):
        export = runpy.run_path(str(HERE / "showcase-export.py"))
        lag = runpy.run_path(str(HERE / "showcase-lag.py"))
        raw = dict(netems=[], targets=[])
        r = dict(mode="stock", aim="body", set_id="set", seed=193, scenario_id="lag-body-100-s1",
                 netem_in="delay 40ms", result=dict(shots=160, ping_ms=88, client_fps=250))
        raw["runs"] = [lag["tuple_of"](r, raw)]
        run, = export["lag_runs"](raw)
        self.assertEqual((run["ping_ms"], run["netem_in"], run["seed"]), (88, "delay 40ms", 193))
        bench = export["bench_conditions"](raw, {})
        self.assertEqual(bench["lag_client_fps_observed"]["min"], 250)
        self.assertEqual(bench["bench_packages"]["lie-body"], "TRUNetBench_t24")


if __name__ == "__main__":
    unittest.main()

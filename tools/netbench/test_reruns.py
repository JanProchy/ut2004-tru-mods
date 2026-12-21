import hashlib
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

    def test_suite_counts_only_runs_on_its_map(self):
        row = dict(id="lag", part="lag", aim="duel", netem="", target="none", tick=90, weapon="lg", seed=1, move="2")
        run = dict(row, state="done", label="stock-lag", mode="stock", result={}, secs=240, dir="20261217-120000")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sets" / "sample" / "status.json"
            path.parent.mkdir(parents=True)
            for run_map, rankin, netbench in ((None, 1, 0), ("DM-Rankin", 1, 0), ("DM-NetBench", 0, 1)):
                path.write_text(json.dumps(dict(runs=[dict(run, map=run_map)])))
                self.assertEqual(len(suite.index(dict(rows=[row], secs=240, map="DM-Rankin"), Path(tmp))), rankin)
                self.assertEqual(len(suite.index(dict(rows=[row], secs=240, map="DM-NetBench"), Path(tmp))), netbench)

    def test_std2_is_std1_with_duels_on_the_new_map(self):
        one, two = suite.load_suite("std1"), suite.load_suite("std2")
        self.assertEqual((one["map"], two["map"]), ("DM-Rankin", "DM-NetBench"))
        network = [r for r in two["rows"] if r["id"].startswith("net-")]
        own = [r for r in one["rows"] if not r["id"].startswith("net-")]   # each suite has its own Network draws
        self.assertEqual(len(own) + len(network), len(two["rows"]))
        self.assertEqual([r for r in own if r["aim"] not in suite.MOVE_AIMS],
                         [r for r in two["rows"] if r["aim"] not in suite.MOVE_AIMS and r not in network])
        duels = [r for r in two["rows"] if r["aim"].startswith("duel")]
        seeds = [str(r["seed"]) for r in duels] + [r["move"] for r in duels]
        self.assertEqual(Counter(r["aim"] for r in two["rows"] if r["aim"] in suite.MOVE_AIMS),
                         {"duel": 14, "duel-wall": 6, "move": 6})
        self.assertEqual(len(set(seeds)), len(seeds))   # every player has its own movement
        self.assertTrue(all(r["move"] and r["target"] != "bot" for r in duels))

    def test_std1_network_rows_are_the_cal7_connections(self):
        import csv
        import network_rows
        one = suite.load_suite("std1")
        rows = [r for r in one["rows"] if r["id"].startswith("net-")]
        self.assertEqual(rows, [{k: r.get(k, "") for k in rows[0]} for r in network_rows.rows("std1")])
        self.assertEqual((len(rows), {r["part"] for r in rows}), (32, {"inbound"}))
        with (suite.HERE / "network-plan.csv").open() as f:   # the frozen cal7 plan: same shapes, seeds and instances
            plan = {(p["aim"], p["network"], p["draw"]): p for p in csv.DictReader(f)}
        for r in rows:
            _, aim, profile, draw = r["id"].split("-")
            p = plan[aim, profile, draw[1:]]
            self.assertEqual((r["netem"], r["netem_in"], r["target"], r["target_in"], r["bench"], str(r["seed"]), r["move"]),
                             (p["netem"], p["netem_in"], p["target"], p["target_in"], int(p["bench_instance"]), p["seed"], p["move"]))
            self.assertTrue(all(len(r[d]) <= 120 for d in network_rows.DIRECTIONS))

    def test_std2_network_rows_are_the_generated_matched_draws(self):
        import network_rows
        two = suite.load_suite("std2")
        rows = [r for r in two["rows"] if r["id"].startswith("net-")]
        self.assertEqual(rows, [{k: r.get(k, "") for k in rows[0]} for r in network_rows.rows("std2")])
        self.assertEqual(len(rows), 32)
        self.assertEqual({r["part"] for r in rows}, {"inbound"})   # ut-admin knows four parts
        by_id = {r["id"]: r for r in two["rows"]}
        for r in rows:
            _, aim, profile, draw = r["id"].split("-")
            base = by_id[network_rows.shape_of(profile, aim)]
            other = by_id[network_rows.row_id("head" if aim == "body" else "body", profile, draw[1:])]
            for d in network_rows.DIRECTIONS:
                shape, seed = r[d].rsplit(" seed ", 1)
                self.assertEqual(shape, base[d])
                self.assertEqual(r[d].rsplit(" seed ", 1)[1], other[d].rsplit(" seed ", 1)[1])   # a draw is shared by both aims
                self.assertLessEqual(len(r[d]), 120)   # ut-admin's limit for a netem string
            self.assertEqual((r["seed"], r["move"], r["weapon"], r["aim"]), (431, "887", "lg", aim))
            self.assertNotEqual(r["target"], "bot")
        seeds = {r[d].rsplit(" seed ", 1)[1] for r in rows for d in network_rows.DIRECTIONS}
        self.assertEqual(len(seeds), 4 * 4 * 4)   # profile x draw x direction
        # the shapes and one seed spelled out here, independent of the generator's own mapping
        delay = {"sym": ("12ms 4ms", "12ms 4ms"), "asym": ("15ms 4ms", "30ms 8ms"), "100": ("40ms 6ms", "40ms 6ms"),
                 "150": ("65ms 8ms", "65ms 8ms")}
        for r in rows:
            out, back = delay[r["id"].split("-")[2]]
            self.assertTrue(r["netem"].startswith(f"delay {out} ") and r["target"].startswith(f"delay {out} "), r["id"])
            self.assertTrue(r["netem_in"].startswith(f"delay {back} ") and r["target_in"].startswith(f"delay {back} "), r["id"])
        self.assertEqual(by_id["net-head-150-d3"]["netem_in"],
                         "delay 65ms 8ms distribution normal loss 0.25% seed "
                         + str(int.from_bytes(hashlib.sha256(b"network-std2/150/3/netem_in").digest()[:4], "big")))
        # cal7's instances: a profile's draw on one bench for every netcode and both aims, a cell's draws on four
        for r in rows:
            _, aim, profile, draw = r["id"].split("-")
            self.assertEqual(r["bench"], 1 + (("sym", "asym", "100", "150").index(profile) + int(draw[1:]) - 1) % 4)
        for draw in "1234":   # one draw's rows use all four benches, two rows each: a draw is one balanced job
            self.assertEqual(Counter(r["bench"] for r in rows if r["id"].endswith("-d" + draw)), {1: 2, 2: 2, 3: 2, 4: 2})
        self.assertFalse([r["id"] for r in two["rows"] if "bench" in r and r not in rows])
        self.assertFalse([r["id"] for r in suite.load_suite("std1")["rows"] if "bench" in r and not r["id"].startswith("net-")])
        ids = [r["id"] for r in two["rows"]]
        self.assertFalse([a for a in ids for b in ids if a != b and a.endswith("-" + b)])   # labels match one row only

    def test_tus_selectors_are_runnable_in_both_standard_suites(self):
        catalogs = {sd['name']: sd for sd in suite.catalogs()}
        # std2 measures TRUnet v17 in TUS (tustru17) in place of the RC2 port, which std1 keeps
        expected = {'std1': {'tushex': 'tushex', 'tustru': 'tustru'}, 'std2': {'tushex': 'tushex', 'tustru17': 'tru17'}}
        for name, slugs in expected.items():
            sd = catalogs[name]
            for slug, variant in slugs.items():
                with self.subTest(suite=name, slug=slug):
                    entry = suite.netcode(sd['lineup'], slug)
                    rows = suite.scenario_rows(sd, entry)
                    self.assertEqual(len(rows), len(sd['rows']))
                    self.assertEqual({r['package'] for r in rows}, {f'TAMv45_Alpha.ReTAM__{variant}'})

    def test_interleaved_retest_keeps_rows_together_and_resumes(self):
        sd = suite.load_suite("std2")
        lineup = suite.suite_lineup(sd, suite.load_lineup())
        blocks = suite.interleave(sd, lineup, {})
        labels = [r["label"] for b in blocks for p in b for r in p]
        self.assertEqual(len(set(labels)), len(sd["rows"]) * len(lineup))
        first = {r["id"] for r in sd["rows"][:10]}
        self.assertTrue(all(any(r["label"].endswith("-" + i) for i in first) for p in blocks[0] for r in p))
        where = {k for b in blocks for k, p in enumerate(b) for r in p if r["label"].startswith("stock-")}
        self.assertEqual(where, {0, 1, 2, 3})
        done = {(lineup[0]["key"], r["id"]): [{"_when": "20261217-180000"}] for r in sd["rows"]}
        self.assertEqual(sum(len(p) for b in suite.interleave(sd, lineup, done) for p in b), len(labels) - len(sd["rows"]))

    def test_runner_passes_the_suite_map(self):
        with patch.dict(os.environ, UT_ADMIN_URL="http://localhost"):
            runner = runpy.run_path(str(HERE / "runner.py"))
        for name, expected in (("std2-trunet-all", "DM-NetBench"), ("std1-trunet-all", "DM-Rankin"),
                               ("std1-120-trunet", "DM-Rankin"), ("weapons", "DM-Rankin"),
                               ("review-std2-host", "DM-NetBench"), ("review-fleet-20261216", "DM-Rankin")):
            self.assertEqual(runner["suite_map"](name), expected)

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
        lineup = suite.suite_lineup(suite.load_suite('std1'), suite.load_lineup())
        for part in reruns.paired("network"):
            self.assertEqual(len(part), 8 * len(lineup))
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

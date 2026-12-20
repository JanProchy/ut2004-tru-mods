"""Offline publication guards for the calibrated Network study."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import network_publish as pub
import scoring


def block(name, data):
    return f"/* {name}:BEGIN */\nconst {name} = {json.dumps(data)};\n/* {name}:END */\n"


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        raw = dict(runs=[], netems=[], targets=[], ranked_lag=[], lineup=[dict(key="stock", version="a")])
        self.ing = block("INGRESS", {"netcodes": {"stock": {"control": {"runs": 1, "shots": 50}}}})
        self.html = (f"const RAW = {json.dumps(raw)};\n" + block("SCORING", scoring.load())
                     + block("LIE", {"netcodes": {}}) + self.ing + block("HIGHPING", {"netcodes": {"stock": {}}}))
        _, _, extra = pub.export["load"](self.html)
        net = dict(inbound={"test": {"runs": 4, "shots": 470}}, highping={}, bootstrap=[50, 80],
                   finite_count=[45, 70], presets={})
        self.study = dict(commit="example", samples=20000, seed=20261215, plan_sha256="plan", ledger_sha256="ledger",
                          source=pub.fingerprint(raw, extra), network={"stock": net}, differences={})

    def test_archive_requires_replay_and_original_plan(self):
        with self.assertRaisesRegex(ValueError, "replay"):
            pub.verify_archive(self.root)
        (self.root / "validated").touch()
        (self.root / "commit").write_text("wrong")
        with self.assertRaisesRegex(ValueError, "commit"):
            pub.verify_archive(self.root)
        (self.root / "commit").write_text(pub.COMMIT)
        (self.root / "plan.csv").write_text("wrong")
        with self.assertRaisesRegex(ValueError, "plan"):
            pub.verify_archive(self.root)

    def test_different_baselines_block_preparation(self):
        (self.root / "baseline.html").write_text(self.html)
        with patch.object(pub, "verify_archive", return_value=b""), \
                patch.object(pub.network_results, "load_baseline", return_value={"metrics_by_netcode": {"stock": {}}}), \
                patch.dict(pub.export, build=lambda *_: ("", {"metrics_by_netcode": {}})):
            with self.assertRaisesRegex(ValueError, "different baselines"):
                pub.prepare(self.root)

    def test_preparation_rebuilds_with_the_archived_scoring(self):
        old = scoring.load()
        old["version"] = "1.6.0"
        old["metrics"]["net"]["components"]["inbound"]["scale"]["zero_at"] = 41.99
        (self.root / "baseline.html").write_text(self.html.replace(block("SCORING", scoring.load()), block("SCORING", old)))
        seen, same = [], {k: {} for k in ("metrics_by_netcode", "rankings", "network_inputs", "netcodes")}
        def build(*args):
            seen.append(args[3] if len(args) > 3 else None)
            return "", same
        with patch.object(pub, "verify_archive", return_value=b""), \
                patch.object(pub.network_results, "load_baseline", return_value=same), \
                patch.object(pub.network_results, "from_ledger", side_effect=RuntimeError("stop")), \
                patch.dict(pub.export, build=build):
            with self.assertRaisesRegex(RuntimeError, "stop"):
                pub.prepare(self.root)
        self.assertEqual(seen, [old])



def counts(shots, hits, heads):
    return dict(shots=shots, hits=hits, head_hits=heads, below_cutoff_records=0, any_damage_events=hits)


def synthetic_study(spec, samples=40):
    """Two packages whose four draws differ, stored the way network-study.json stores them."""
    cells = {}
    for key, base in (("stock", 60), ("x", 110)):
        cells[key] = {(p, aim): {i: counts(120, base + 2 * i, (base + 2 * i) // 2 if aim == "head" else 0) for i in range(4)}
                      for p in pub.network_study.PROFILES for aim in ("body", "head")}
    draws = pub.resample(cells, spec, samples, 7)
    network = {}
    for key, group in cells.items():
        ing, hp = pub.network_results.inputs(group, [pub.DRAWS] * 4, detail=True)
        net = scoring.network(ing, hp, spec)
        network[key] = dict(inbound=ing, highping=hp, points=net["points"],
                            bootstrap=pub.network_results.interval(draws[key]), finite_count=net["points_range"])
    measured = {"stock": dict(version="a"), "x": dict(version="b"), "old": dict(version="z")}
    network["old"] = network["stock"]
    return dict(samples=samples, seed=7, net_spec_sha256=pub.net_spec_sha256(spec), measured=measured,
                studies={"cal7": dict(commit="c", plan_sha256="p", ledger_sha256="l"), "tus": dict(ledger_sha256="t")},
                network=network)


class LiveOverlay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = scoring.load()
        raw = dict(runs=[], netems=[], targets=[], ranked_lag=[],
                   lineup=[dict(key="stock", version="a"), dict(key="x", version="b")])
        rows = {"stock": {"control": {"runs": 1, "shots": 50}}, "x": {}}
        self.html = (f"const RAW = {json.dumps(raw)};\n" + block("SCORING", self.spec) + block("LIE", {"netcodes": {}})
                     + block("INGRESS", {"netcodes": rows}) + block("HIGHPING", {"netcodes": {"stock": {}, "x": {}}}))
        self.study = synthetic_study(self.spec)
        full = {m: {"points": 50.0, "points_range": [45.0, 55.0]} for m in scoring.METRICS}
        self.metrics = {"stock": dict(full, net={"points": self.study["network"]["stock"]["points"], "points_range": [0, 1]}),
                        "x": dict(full, net={"points": self.study["network"]["x"]["points"], "points_range": [0, 1]})}
        build = lambda *_: ("", {"metrics_by_netcode": self.metrics})  # noqa: E731
        patcher = patch.dict(pub.export, build=build)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rescore_reproduces_a_study_scored_under_the_new_scale(self):
        moved = json.loads(json.dumps(self.spec))
        for name in ("inbound", "highping"):
            moved["metrics"]["net"]["components"][name]["scale"]["zero_at"] += 10
        fresh = synthetic_study(moved)
        out = pub.rescore(self.study, moved)
        self.assertEqual(out["net_spec_sha256"], pub.net_spec_sha256(moved))
        self.assertNotEqual(out["net_spec_sha256"], self.study["net_spec_sha256"])
        for key in fresh["network"]:
            for field in ("points", "finite_count", "bootstrap", "inbound", "highping"):
                self.assertEqual(out["network"][key][field], fresh["network"][key][field], (key, field))
        self.assertEqual(pub.rescore(self.study, self.spec)["network"], self.study["network"])

    def test_guards(self):
        with self.assertRaisesRegex(ValueError, "changed version"):
            pub.apply(self.html.replace('"version": "b"', '"version": "c"'), self.study)
        no_x = json.loads(json.dumps(self.study))
        del no_x["network"]["x"]
        with self.assertRaisesRegex(ValueError, "no paired study"):
            pub.apply(self.html, no_x)
        with self.assertRaisesRegex(ValueError, "scoring rules"):
            pub.apply(self.html, dict(self.study, net_spec_sha256="other"))
        tampered = json.loads(json.dumps(self.study))
        tampered["network"]["x"]["points"] += 1
        with self.assertRaisesRegex(ValueError, "reproduce"):
            pub.apply(self.html, tampered)
        tampered = json.loads(json.dumps(self.study))
        tampered["network"]["x"]["inbound"]["in-body-sym"]["unreg"] = 1.0
        with self.assertRaisesRegex(ValueError, "do not match their connections"):
            pub.apply(self.html, tampered)
        # Network rows of a netcode the lag stage does not publish stay out
        _, _, extra = pub.export["load"](pub.apply(
            self.html.replace('"netcodes": {"stock": {}, "x": {}}', '"netcodes": {"stock": {}, "x": {}, "y": {}}'), self.study))
        self.assertNotIn("y", extra["HIGHPING"]["netcodes"])

    def test_pending_publishes_no_network_inputs(self):
        _, _, extra = pub.export["load"](pub.pending(pub.apply(self.html, self.study)))
        for block in ("INGRESS", "HIGHPING"):
            self.assertEqual(extra[block]["netcodes"], {})
            self.assertNotIn("cal7", extra[block])
            self.assertTrue(extra[block]["pending"])

    def suite_cells(self, *keys):
        return {key: {(p, aim): {i: dict(shots=120, hits=base + 2 * i, **({"head_hits": (base + 2 * i) // 2} if aim == "head" else {}))
                                 for i in range(4)} for p in pub.network_study.PROFILES for aim in ("body", "head")}
                for key, base in (("stock", 60), ("x", 110)) if key in keys}

    def test_suite_rows_score_like_the_study_they_copy(self):
        html = self.html.replace('{"control": {"runs": 1, "shots": 50}}',
                                 '{"control": {"runs": 1, "shots": 50}, "in-body-sym": {"runs": 1, "shots": 9, "unreg": 1.0}}')
        html = html.replace("const RAW = {", 'const RAW = {"suite": {"name": "std2", "map": "DM-NetBench"}, ', 1)
        _, _, extra = pub.export["load"](pub.apply_suite(html, self.suite_cells("stock", "x"), "std2", samples=40, seed=7))
        ing, hp = extra["INGRESS"], extra["HIGHPING"]
        for key in ("stock", "x"):
            stored = self.study["network"][key]
            for name, cell in stored["inbound"].items():   # the same counts as the synthetic study: the same numbers
                for field in ("runs", "shots", "unreg", "ci", "hl", "hl_ci"):
                    self.assertEqual(ing["netcodes"][key][name].get(field), cell.get(field), (key, name, field))
                self.assertNotIn("below_cutoff_records", ing["netcodes"][key][name])
                self.assertEqual(len(ing["netcodes"][key][name]["connections"]), 4)
            self.assertEqual(set(hp["netcodes"][key]), {"body100", "head100", "body150", "head150"})
            self.assertEqual(ing["netcodes"][key]["cal7"]["bootstrap"], stored["bootstrap"])
            self.assertEqual(ing["netcodes"][key]["cal7"]["finite_count"], stored["finite_count"])
            self.assertEqual(set(ing["netcodes"][key]["cal7"]["presets"]), set(self.spec["presets"]))
        self.assertEqual(ing["netcodes"]["stock"]["control"], {"runs": 1, "shots": 50})   # unscored rows stay
        self.assertEqual(ing["netcodes"]["stock"]["in-body-sym"]["runs"], 4)   # the single connection is replaced
        self.assertEqual({k: ing["cal7"][k] for k in ("source", "suite", "map", "packages")},
                         dict(source="suite", suite="std2", map="DM-NetBench", packages=2))
        self.assertEqual(hp["cal7"], dict(source="suite", suite="std2", map="DM-NetBench", samples=40, seed=7))
        self.assertNotIn("pending", ing)

    def test_suite_netcode_without_all_connections_is_not_scored(self):
        html = self.html.replace('"x": {}}', '"x": {"in-body-sym": {"runs": 1, "shots": 9, "unreg": 1.0}, "in-body-const": {"runs": 1}}}', 1)
        _, _, extra = pub.export["load"](pub.apply_suite(html, self.suite_cells("stock"), "std2", samples=40, seed=7))
        self.assertEqual(extra["INGRESS"]["netcodes"]["x"], {"in-body-const": {"runs": 1}})   # no single connection stands in
        self.assertEqual(extra["HIGHPING"]["netcodes"]["x"], {})
        self.assertNotIn("x", [p[f] for pairs in extra["INGRESS"]["cal7"]["differences"].values() for p in pairs for f in "ab"])
        self.assertEqual(extra["INGRESS"]["cal7"]["packages"], 1)
        self.assertFalse(scoring.network(extra["INGRESS"]["netcodes"]["x"], extra["HIGHPING"]["netcodes"]["x"], self.spec)["complete"])
        self.assertTrue(scoring.network(extra["INGRESS"]["netcodes"]["stock"], extra["HIGHPING"]["netcodes"]["stock"], self.spec)["complete"])
        # nobody complete: the page as pending leaves it
        _, _, extra = pub.export["load"](pub.apply_suite(html, {}, "std2"))
        self.assertTrue(extra["INGRESS"]["pending"] and extra["HIGHPING"]["pending"])
        self.assertEqual(extra["INGRESS"]["netcodes"], {})

    def test_suite_cells_need_every_connection(self):
        import network_rows
        ids = [network_rows.row_id(a, p, d) for p in network_rows.PROFILES for a in network_rows.AIMS for d in network_rows.DRAWS]
        def runs(keys_ids):
            return {(k, i): ("d", {}, dict(shots=150, hits=100, **({"head_shots": 150, "head_lost_pct": 80.0} if "-head-" in i else {})))
                    for k, i in keys_ids}
        picked = runs([("stock", i) for i in ids] + [("x", i) for i in ids[:-1]])
        with patch.object(pub.suite, "selected_runs", return_value=picked), \
                patch.object(pub.suite, "publication_lineup", return_value=[]):
            cells = pub.suite_cells(Path("page.html"), "std2", [Path("results")])
        self.assertEqual(set(cells), {"stock"})   # x lacks one connection
        self.assertEqual(cells["stock"]["150", "head"][3], dict(shots=150, hits=100, head_hits=30))
        self.assertEqual(cells["stock"]["sym", "body"][0], dict(shots=150, hits=100))
        with patch.object(pub.suite, "selected_runs", return_value=picked), \
                patch.object(pub.suite, "publication_lineup", return_value=[]):
            self.assertEqual(pub.suite_cells(Path("page.html"), "std1-120", [Path("results")]), {})   # a suite without such rows
            self.assertEqual(set(pub.suite_cells(Path("page.html"), "std1", [Path("results")])), {"stock"})   # cal7 as std1 rows

    def test_a_suite_with_a_study_switches_only_when_every_netcode_has_its_rows(self):
        both = self.suite_cells("stock", "x")
        self.assertTrue(pub.suite_ready(self.html, both))
        self.assertFalse(pub.suite_ready(self.html, self.suite_cells("stock")))   # x still on the study: nobody switches
        self.assertFalse(pub.suite_ready(self.html, {}))

    def test_suite_cells_take_a_draw_only_from_its_bench_instance(self):
        import network_rows
        rows = {r["id"]: r for r in pub.suite.load_suite("std2")["rows"] if r["id"].startswith("net-")}
        page = self.root / "page.html"
        page.write_text('const RAW = {"src": {}};\n')

        def write(stamp, rid, instance, hits=100):
            row = rows[rid]
            fields = dict(label="stock-" + rid, mode="stock", aim=row["aim"], secs=240, netem=row["netem"], seed=row["seed"],
                          tick=row["tick"], map="DM-NetBench", fps=120, netspeed=25000, move=row["move"], target=row["target"],
                          bench_instance=instance, pu="TRUUTComp_t23", pb="TRUNetBench_t36", weapon="lg", date="today",
                          netem_in=row["netem_in"], target_in=row["target_in"])
            d = self.root / "results" / f"{stamp}-stock-{rid}"
            d.mkdir(parents=True)
            (d / "run.txt").write_text(" ".join(f"{k}={v}" for k, v in fields.items()).replace(" pu=", "\npu="))
            (d / "result.json").write_text(json.dumps(dict(shots=150, hits=hits, head_shots=150, head_lost_pct=80.0)))

        for i, (rid, row) in enumerate(rows.items()):
            write(f"20261220-{i:06d}", rid, row["bench"])
        cells = pub.suite_cells(page, "std2", [self.root / "results"])
        self.assertEqual(set(cells), {"stock"})
        self.assertEqual(cells["stock"]["sym", "body"][0], dict(shots=150, hits=100))
        # a newer run of the same draw on another instance is no matched draw: the one on its own instance stays
        wrong = 1 + rows["net-body-sym-d1"]["bench"] % 4
        write("20261221-000000", "net-body-sym-d1", wrong, hits=7)
        self.assertEqual(pub.suite_cells(page, "std2", [self.root / "results"])["stock"]["sym", "body"][0]["hits"], 100)
        # and alone it does not complete the netcode
        import shutil
        shutil.rmtree(next((self.root / "results").glob("20261220-*-stock-net-body-sym-d1")))
        self.assertEqual(pub.suite_cells(page, "std2", [self.root / "results"]), {})

    def test_previous_composite_takes_the_old_package_study(self):
        html = self.html.replace('dict_marker', '')
        raw = dict(runs=[], netems=[], targets=[], ranked_lag=[], src={"x": {"previous": "v1"}},
                   lineup=[dict(key="stock", version="a"), dict(key="x", version="b", was="old")])
        html = re.sub(r"^const RAW = .*;$", lambda _: f"const RAW = {json.dumps(raw)};", self.html, flags=re.M)
        _, _, extra = pub.export["load"](pub.apply(html, self.study))
        self.assertEqual(extra["INGRESS"]["netcodes"]["x"]["cal7"]["bootstrap"], self.study["network"]["old"]["bootstrap"])
        # resampling is centred on the shown (old) row: its score lies inside its own Network-only range
        ed = extra["INGRESS"]["netcodes"]["x"]["cal7"]["presets"]["editorial"]
        lo, hi = ed["network_only_range"]
        self.assertTrue(lo <= ed["score"] <= hi)
        raw["lineup"][1].pop("was")
        html = re.sub(r"^const RAW = .*;$", lambda _: f"const RAW = {json.dumps(raw)};", self.html, flags=re.M)
        with self.assertRaisesRegex(ValueError, "same key"):
            pub.apply(html, self.study)

    def test_missing_rows_are_filled_from_the_study(self):
        html = self.html.replace('"netcodes": {"stock": {}, "x": {}}', '"netcodes": {"stock": {}}')
        _, _, extra = pub.export["load"](pub.apply(html, self.study))
        self.assertIn("body100", extra["HIGHPING"]["netcodes"]["x"])

    def test_overlay_is_idempotent_and_ranks_from_current_metrics(self):
        updated = pub.apply(self.html, self.study)
        self.assertEqual(pub.apply(updated, self.study), updated)
        _, _, extra = pub.export["load"](updated)
        ing = extra["INGRESS"]
        self.assertEqual(ing["cal7"]["packages"], 2)
        self.assertEqual(ing["cal7"]["tus_ledger_sha256"], "t")
        x = ing["netcodes"]["x"]["cal7"]
        self.assertEqual(x["bootstrap"], self.study["network"]["x"]["bootstrap"])
        self.assertEqual(x["presets"]["editorial"]["rank_range"], [1, 1])
        (pair,) = ing["cal7"]["differences"]["editorial"]
        self.assertEqual({pair["a"], pair["b"]}, {"stock", "x"})
        # an incomplete netcode keeps its Network inputs but gets no ranking resampling
        self.metrics["stock"] = dict(self.metrics["stock"], trust=None)
        _, _, extra = pub.export["load"](pub.apply(self.html, self.study))
        self.assertEqual(extra["INGRESS"]["netcodes"]["stock"]["cal7"]["presets"], {})
        self.assertEqual(extra["INGRESS"]["cal7"]["differences"]["editorial"], [])

    def test_combine_uses_frozen_identities(self):
        lineup = pub.network_study.lineup()
        row = self.study["network"]["stock"]
        cal7 = dict(self.study["studies"]["cal7"], samples=40, seed=7, network={p["key"]: row for p in lineup})
        tus = dict(cal7_ledger_sha256="l", tus_ledger_sha256="t", samples=40, seed=7,
                   network={**{p["slug"]: row for p in lineup}, **{s: self.study["network"]["x"] for s in pub.TUS_MEASURED}})
        out = pub.combine(tus, cal7)
        self.assertEqual(out["network"]["TAMv45_Alpha__legacy"], self.study["network"]["x"])
        self.assertEqual(out["measured"]["TRUUTComp_t30"]["version"], "TAM v4.5, Legacy (1.75 × DT)")
        self.assertEqual(out["measured"]["TAMv45_Alpha__clamp"]["package"], "TAMv45_Alpha.ReTAM__clamp")
        bad = json.loads(json.dumps(tus))
        bad["network"]["stock"]["points"] += 1
        with self.assertRaisesRegex(ValueError, "differs"):
            pub.combine(bad, cal7)
        with self.assertRaisesRegex(ValueError, "another cal7"):
            pub.combine(dict(tus, cal7_ledger_sha256="other"), cal7)
        with self.assertRaisesRegex(ValueError, "does not know"):
            pub.combine(dict(tus, network={**tus["network"], "extra": row}), cal7)

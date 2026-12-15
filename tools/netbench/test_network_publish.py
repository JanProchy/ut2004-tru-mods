"""Offline publication guards for the calibrated Network study."""

import json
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

    def test_lineup_and_block_guards(self):
        with self.assertRaisesRegex(ValueError, "historical"):
            pub.apply(self.html.replace('"version": "a"', '"version": "b"'), self.study)
        with self.assertRaisesRegex(ValueError, "lineup"):
            pub.apply(self.html, dict(self.study, network={}))
        with self.assertRaisesRegex(ValueError, "exactly one"):
            pub.apply(self.html + self.ing, self.study)

    def test_overlay_counts_controls_once_and_preserves_provenance(self):
        updated = pub.apply(self.html, self.study)
        self.assertEqual(pub.apply(updated, self.study), updated)
        _, _, extra = pub.export["load"](updated)
        ing = extra["INGRESS"]
        self.assertEqual((ing["total_runs"], ing["total_shots"]), (5, 520))
        self.assertEqual(ing["cal7"]["ledger_sha256"], "ledger")
        self.assertEqual(ing["netcodes"]["stock"]["cal7"]["bootstrap"], [50, 80])

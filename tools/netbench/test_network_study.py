import collections
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import focus
import network_study as study
import timing
import wide


class NetworkStudy(unittest.TestCase):
    def test_frozen_design(self):
        plan = list(study.design())
        self.assertEqual(len(plan), 416)
        self.assertEqual(len({r["label"] for r in plan}), 416)
        stream = io.StringIO()
        timing.write_csv(plan, stream)
        self.assertEqual(stream.getvalue(), (study.HERE / "network-plan.csv").read_text())
        waves = collections.defaultdict(list)
        cells = collections.defaultdict(list)
        directions = collections.defaultdict(set)
        for r in plan:
            waves[r["wave"]].append(r)
            cells[r["slug"], r["network"], r["aim"]].append(r)
            for key in timing.DIRECTIONS:
                directions[r["network"], r["draw"], key].add(r[key])
        self.assertEqual(len(waves), 104)
        for wave in waves.values():
            self.assertEqual({r["bench_instance"] for r in wave}, {1, 2, 3, 4})
            self.assertEqual(len({r["slug"] for r in wave}), 4)
            self.assertEqual({r["network"] for r in wave}, set(study.PROFILES))
        self.assertEqual(len(cells), 104)
        for cell in cells.values():
            for field in ("draw", "bench_instance"):
                self.assertEqual(sorted(r[field] for r in cell), [1, 2, 3, 4])
        self.assertTrue(all(len(v) == 1 for v in directions.values()))
        seeds = {int(next(iter(v)).split()[-1]) for v in directions.values()}
        self.assertEqual(len(seeds), 64)
        self.assertTrue(seeds.isdisjoint({0, *[x for group in wide.SEEDS + focus.SEEDS for x in group]}))
        self.assertEqual({r["pu"] for r in plan if r["slug"] == "trunet"}, {"TRUUTComp_v18"})

    def test_launch_guard_and_missing_joins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "results").mkdir()
            (root / "network.sha256").write_bytes((study.HERE / "network.sha256").read_bytes())
            for name in ("plan.csv", "network-plan.csv"):
                (root / name).write_bytes((study.HERE / "network-plan.csv").read_bytes())
            with patch.object(study, "HERE", root):
                (root / "timing.sha256").write_text("wrong pins")
                with self.assertRaises(ValueError):
                    study.frozen_plan()
                (root / "timing.sha256").write_bytes((root / "network.sha256").read_bytes())
                plan = study.frozen_plan()
                r = plan[0]
                args = [str(r[k]) for k in ("label", "mode", "aim", "netem", "seed", "pu")]
                env = {k.upper(): str(v) for k, v in r.items()}
                wide.check_launch(args, env)
                with self.assertRaises(ValueError):
                    wide.check_launch(args, env | {"TARGET_IN": "none"})
                (root / "network-plan.csv").write_text("changed")
                with self.assertRaises(ValueError):
                    study.frozen_plan()
            rows = list(study.audit(root, plan))
            self.assertEqual(len(rows), 416)
            self.assertTrue(all(r["review"] for r in rows))

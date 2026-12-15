import collections
import io
import tempfile
import unittest
from pathlib import Path

import network_study
import repeatability
import timing
import tus_study as study


class TusStudy(unittest.TestCase):
    def test_frozen_design(self):
        plan = list(study.design())
        self.assertEqual(len(plan), 128)
        stream = io.StringIO()
        timing.write_csv(plan, stream)
        self.assertEqual(stream.getvalue(), (study.HERE / "tus-plan.csv").read_text())
        waves = collections.defaultdict(list)
        cells = collections.Counter()
        for r in plan:
            waves[r["wave"]].append(r)
            cells[r["slug"], r["network"], r["aim"], r["draw"]] += 1
            self.assertEqual(r["mode"], "game")
        self.assertEqual(len(waves), 32)
        self.assertEqual(len(cells), 128)
        for rows in waves.values():
            self.assertEqual(len({r["bench_instance"] for r in rows}), 4)
            self.assertEqual(len({r["slug"] for r in rows}), 4)

    def test_pairs_with_cal7(self):
        cal7 = {(r["slug"], r["network"], r["aim"], r["draw"]): r for r in network_study.design()}
        for r in study.design():
            rebuild = dict(study.MODES)[r["slug"][3:]]
            twin = cal7[rebuild, r["network"], r["aim"], r["draw"]]
            for key in (*timing.DIRECTIONS, "bench_instance", "seed", "move"):
                self.assertEqual(r[key], twin[key])

    def _run(self, variant_text, readings, first_shot=10.0):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "client-variant.txt").write_text(variant_text)
        lines = [f"ScriptLog: NBTUSMODE t={2 * i} srvdefault=0 [Bench RePRI mode={m} ping=10]" for i, m in enumerate(readings)]
        lines.append(f"ScriptLog: NBSSHOT n=1 t={first_shot}")
        (tmp / "server.log").write_text("\n".join(lines) + "\n")
        return tmp

    def test_game_mode_check(self):
        ok = self._run("[TAMv45_Alpha.RePlayer]\nNetcodeMode=1\n", ["0"] + ["1"] * 100)
        repeatability.game_mode_check(ok, "TAMv45_Alpha.ReTAM__softmax")
        for text, seen in (
            ("[TAMv45_Alpha.RePlayer]\nNetcodeMode=0\n", ["1"] * 100),   # client setting differs
            ("[TAMv45_Alpha.RePlayer]\nNetcodeMode=1\n", ["1"] * 50 + ["0"] + ["1"] * 50),   # switched mid-run
            ("[TAMv45_Alpha.RePlayer]\nNetcodeMode=1\n", ["1"] * 20),   # too few readings
            ("[TAMv45_Alpha.RePlayer]\nNetcodeMode=1\n", ["0"] * 100),   # never reached the server
        ):
            with self.assertRaises(ValueError):
                repeatability.game_mode_check(self._run(text, seen), "TAMv45_Alpha.ReTAM__softmax")
        late = self._run("[TAMv45_Alpha.RePlayer]\nNetcodeMode=1\n", ["0"] * 10 + ["1"] * 100, first_shot=5.0)
        with self.assertRaises(ValueError):   # the first shots fired before the mode reached the server
            repeatability.game_mode_check(late, "TAMv45_Alpha.ReTAM__softmax")


if __name__ == "__main__":
    unittest.main()

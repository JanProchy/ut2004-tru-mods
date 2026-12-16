"""Game-type netcodes (mode game, e.g. TUS's own TAMv45 package) in the status feed and the standard suite."""

import tempfile
import unittest
from pathlib import Path

import status
import suite


class GameMode(unittest.TestCase):
    def test_feed_keeps_the_package_and_names_the_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "s.txt"
            f.write_text('tamlegacy-lag-body-0-s1  game  body  ""  120  TAMv45_Alpha.ReTAM__legacy  ""  none  90  lg\n')
            (row,) = status.scenarios(f)
        self.assertEqual((row["package"], row["netcode"]), ("TAMv45_Alpha__legacy", "TUS Legacy"))

    def test_older_feed_rows_take_the_package_from_run_txt(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "run.txt").write_text("label=tamlegacy-lag-body-0-s1 mode=game aim=body\n"
                                               "pu=TAMv45_Alpha.ReTAM__legacy pb=TRUNetBench_t19 weapon=lg\n")
            self.assertEqual(suite.run_key(dict(mode="game", package="", dir=tmp)), "TAMv45_Alpha__legacy")
            (Path(tmp) / "run.txt").write_text("label=x mode=game aim=body\n")
            self.assertEqual(suite.run_key(dict(mode="game", package="", dir=tmp)), "")
        self.assertEqual(suite.run_key(dict(mode="game", package="TAMv45_Alpha__clamp")), "TAMv45_Alpha__clamp")
        self.assertEqual(suite.run_key(dict(mode="stock", package="x")), "stock")

    def test_scenario_rows_carry_the_game_package(self):
        n = suite.netcode(suite.load_lineup(), "tamlegacy")
        rows = suite.scenario_rows(suite.load_suite(), n, "lag")
        self.assertTrue(rows)
        self.assertEqual({(r["mode"], r["package"]) for r in rows}, {("game", "TAMv45_Alpha.ReTAM__legacy")})


if __name__ == "__main__":
    unittest.main()

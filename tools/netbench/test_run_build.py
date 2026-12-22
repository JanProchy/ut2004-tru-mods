"""run.sh: which TRUNetBench build a test runs on (the server start is intercepted by a fake ssh)."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).with_name("run.sh")


class BuildChoiceTest(unittest.TestCase):
    def build(self, aim, map_name, **env):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "ssh.log"
            fake = Path(tmp) / "ssh"
            fake.write_text(f'#!/bin/bash\n[ -t 0 ] || cat >/dev/null\necho "$*" >> {log}\n[[ "$*" != *" start "* ]]\n')
            fake.chmod(0o755)
            res = subprocess.run(["bash", RUN, "t", "newnet", aim, "60", "", "1", "90", map_name], capture_output=True, text=True, check=False,
                                 stdin=subprocess.DEVNULL, env={"PATH": f"{tmp}:{os.environ['PATH']}", "HOME": tmp, "OUT": tmp} | env)
            self.assertNotEqual(res.returncode, 0)
            found = re.search(r"start newnet \S+ (TRUNetBench_\w+)", log.read_text() if log.exists() else "")
            return found and found[1]

    def test_every_test_on_the_new_map_uses_one_build(self):
        move = {"TARGET": "none", "MOVE": "5"}
        for aim, env in (("body", {}), ("move", {"TARGET": "none"}), ("lie-body", {}), ("knock", {"WEAPON": "rocket"}), ("duel", move), ("duel-wall", move)):
            self.assertEqual(self.build(aim, "DM-NetBench", **env), "TRUNetBench_t36", aim)

    def test_shield_rows_on_the_new_map_use_the_build_that_can_select_the_shield(self):
        self.assertEqual(self.build("body", "DM-NetBench", WEAPON="shield"), "TRUNetBench_t37")
        self.assertEqual(self.build("self", "DM-NetBench", WEAPON="shield"), "TRUNetBench_t37")
        self.assertEqual(self.build("body", "DM-Rankin", WEAPON="shield"), "TRUNetBench_t21")
        self.assertEqual(self.build("body", "DM-Rankin", WEAPON="shield", PU="NetcodePlus_WS34.MutNetcodePlus"), "TRUNetBench_t37")
        self.assertEqual(self.build("body", "DM-Rankin", WEAPON="rocket", PU="NetcodePlus_WS34.MutNetcodePlus"), "TRUNetBench_t21")

    def test_lift_and_jump_pad_tests_use_the_build_that_has_them(self):
        for aim, env in (("move-lift", {"TARGET": "none"}), ("move-pad", {"TARGET": "none"}), ("lift-body", {}), ("lift-head", {})):
            for map in ("DM-NetBench2", "DM-NetBench3"):
                self.assertEqual(self.build(aim, map, **env), "TRUNetBench_t38", aim)
        self.assertEqual(self.build("move-lift", "DM-NetBench", TARGET="none"), "TRUNetBench_t38")
        self.assertIsNone(self.build("move-pad", "DM-NetBench2"))   # needs a second client
        self.assertEqual(self.build("lift-body", "DM-Rankin"), "TRUNetBench_t25")

    def test_older_suites_keep_their_builds(self):
        for aim, env, pb in (("body", {}, "t19"), ("move", {}, "t20"), ("knock", {"WEAPON": "rocket"}, "t21"), ("lie-high", {}, "t23"), ("lie-body", {}, "t24")):
            self.assertEqual(self.build(aim, "DM-Rankin", **env), "TRUNetBench_" + pb, aim)

    def test_duel_needs_two_moving_players_on_any_map(self):
        for map_name in ("DM-Rankin", "DM-NetBench"):
            self.assertIsNone(self.build("duel", map_name, TARGET="none"))


if __name__ == "__main__":
    unittest.main()

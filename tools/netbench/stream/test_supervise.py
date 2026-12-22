"""When the stream's supervisor restarts the spectator client for a run (python3 -m unittest test_supervise)."""
import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("supervise", Path(__file__).parent / "utdv" / "supervise.py")
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


def client(**kw):
    return SimpleNamespace(**{"netcode": None, "connected": False, "connected_at": 0, "started": 0, **kw})


def run(name, index=1, elapsed=10):
    return name, (1, name, index), elapsed


class JoinProblem(unittest.TestCase):
    def test_other_netcode_restarts_once(self):
        c = client()
        self.assertIsNone(S.join_problem(c, run("1.8"), None, 5))
        self.assertIsNone(S.join_problem(c, None, None, 8))            # between runs
        self.assertIsNone(S.join_problem(c, run("1.8", 2), None, 10))  # same netcode, next run
        self.assertIn("1.7", S.join_problem(c, run("1.7", 3), None, 12))
        fresh = client(started=12, connected_at=12)
        self.assertIsNone(S.join_problem(fresh, run("1.7", 3), run("1.7", 3)[1], 15))

    def test_cannot_join_restarts_once_per_run(self):
        c = client(netcode="1.8")
        r = run("1.8", 1, 90)
        self.assertIsNone(S.join_problem(c, r, None, S.JOIN_MAX))
        self.assertIsNone(S.join_problem(c, run("1.8", 1, 20), None, 500))   # the run has just started
        self.assertIsNotNone(S.join_problem(c, r, None, S.JOIN_MAX + 1))
        self.assertIsNone(S.join_problem(c, r, r[1], 500))
        self.assertIsNone(S.join_problem(client(netcode="1.8", connected=True), r, None, 500))


if __name__ == "__main__":
    unittest.main()

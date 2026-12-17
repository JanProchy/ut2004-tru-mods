"""Offline checks for the stream. No game, SSH, Twitch key or display needed."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "runner"), str(ROOT / "utdv")]
import broadcast
import overlay

with patch.object(sys, "argv", ["feed.py", "--control-file", "/dev/null"]):
    import feed

UNREG = "ScriptLog: TRUNET shot t=109.87 ping=52 bel=1 belh=1 res=UNREG head=0 dist=2954 new=1"
HIT = "NBHIT t=1 head=1 dmg=140 dist=1500"
RUN = {"state": "running", "started": "2026-01-01T00:00:00Z", "secs": 240, "aim": "head", "netcode": "TRUnet"}
START = broadcast.stamp(RUN)
DATA = {"state": "running", "bench_instance": 2, "runs": [RUN]}


def view(server=(), client=(), data=DATA, elapsed=115, up=True):
    return broadcast.snapshot(
        data, 2, up, START + elapsed, lambda _: client, [(START + at, line) for at, line in server]
    )


class Telemetry(unittest.TestCase):
    def test_journal_follows_only_selected_service_without_replay(self):
        self.assertIn(" -u ut2004-bench -n 0 -f ", feed.server_command(1))
        self.assertIn(" -u ut2004-bench3 -n 0 -f ", feed.server_command(3))
        with self.assertRaises(ValueError):
            feed.server_command("2 --all")
        v = view([(114, UNREG.removeprefix("ScriptLog: "))])
        self.assertEqual(v["alert"]["row"][1], "UNREG")

    def test_confirmed_issue_outlasts_rows_and_takes_priority(self):
        refire = UNREG.replace("new=1", "new=0")
        events = [(110, UNREG)] + [(111, refire)] * 8
        self.assertEqual(view(events)["alert"]["row"][1], "UNREG")
        self.assertEqual(view(events, elapsed=116)["alert"]["row"][1], "REFIRE")
        self.assertNotIn("alert", view(events, elapsed=117))
        self.assertEqual(len(view(events)["server"]["rows"]), 5)

    def test_rev_is_a_corrected_miss_without_warning(self):
        line = "TRUNET shot t=89.43 bel=0 first=P fix=10 res=REV head=0 dist=4872 new=1"
        v = view([(114, line)], data=dict(DATA, runs=[dict(RUN, aim="miss")]))
        self.assertEqual(v["server"]["rows"][0][1:3], ["MISS", "Hit revoked"])
        self.assertNotIn("alert", v)

    def test_no_inferred_unreg(self):
        v = view(
            [(114, "NBSTAT t=1 shots=80 hits=42"), (115, UNREG.replace("bel=1", "bel=0"))],
            ["NBCSTAT t=1 shots=83"],
        )
        self.assertNotIn("alert", v)

    def test_deduplicate_and_classify(self):
        dmg = "NBDMG t=1 who=t by=1 dmg=140"
        self.assertEqual(len(broadcast.server_view([dmg, HIT], "head")["rows"]), 1)
        self.assertEqual(len(view([(110, dmg), (110, HIT), (110, UNREG)])["server"]["rows"]), 1)
        self.assertEqual(broadcast.server_view([HIT], "miss")["rows"][0][1], "GHOST")
        self.assertEqual(view([(111, UNREG.replace("res=UNREG", "res=HIT"))])["alert"]["row"][1], "HS LOST")

    def test_private_and_previous_run(self):
        for data in [dict(DATA, no_feed=True), dict(DATA, bench_instance=1)]:
            self.assertEqual(view([(115, UNREG)], data=data)["state"], "idle")
        v = view(
            [(-1, UNREG), (114, HIT + " name=SECRET")],
            ["Debug: SECRET", "NBSHOT t=nan n=1", "NBSHOT t=2 n=SECRET ph=SECRET dist=inf"],
        )
        self.assertNotIn("SECRET", json.dumps(v, allow_nan=False))
        self.assertEqual(len(v["client"]["rows"]), 1)
        self.assertNotIn("alert", v)

    def test_movement(self):
        v = view(
            [(114, "NBSTAT t=2 tick=90 ping=30")],
            ["NBSMOOTH t=2 role=obs frames=305 snaps=2"],
            dict(DATA, runs=[dict(RUN, aim="move")]),
        )
        self.assertEqual(v["client"]["rows"][0][3], "2 snaps")
        self.assertEqual(v["server"]["rows"][0][1], "SAMPLE")

    def test_duel(self):
        v = view(
            [(114, "NBSTAT t=2 tick=90 ping=30")],
            ["NBSMOOTH t=2 role=self frames=305 snaps=9", "NBSMOOTH t=2 role=obs frames=305 snaps=2",
             "NBANGLE t=2 frames=305 secs=3 snaps=4 snapsum=2.1"],
            dict(DATA, runs=[dict(RUN, aim="duel", move="1510")]),
        )
        self.assertEqual(v["current"]["aim"], "Duel")
        self.assertEqual([(r[1], r[3]) for r in v["client"]["rows"]], [("MOTION", "2 snaps"), ("VIEW", "4 jumps")])
        self.assertEqual(v["server"]["rows"][0][1], "SAMPLE")
        overlay.render(v, 0)

    def test_queue_and_results(self):
        runs = [
            {"state": "done", "result": {"unreg_pct": 0, "head_lost_pct": 2}},
            {"state": "failed"},
            RUN,
            {"state": "queued", "netem": "delay 30ms 15ms loss 1%"},
            {"state": "pending"},
        ]
        v = view(data=dict(DATA, runs=runs))
        self.assertEqual((v["done"], v["failed"], v["current"]["index"]), (1, 1, 3))
        self.assertEqual([r["index"] for r in v["queue"]], [4, 5])
        self.assertEqual(v["queue"][0]["link"], "30 ± 15 ms  /  1% loss")
        self.assertEqual(v["results"][1]["summary"], "2.0% HS lost")
        self.assertTrue(v["results"][1]["issue"])

    def test_feed_ignores_partial_disk_writes_and_wrong_bench(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "client.log"
            path.write_bytes(b"NBSHOT t=1 n=9\r\nNBSHOT t=2 n=1")
            with (
                patch.object(feed, "CUR", 2),
                patch.object(feed, "client_started", return_value=START + 20),
                patch.object(feed, "RUNNING", [2]),
                patch.object(feed, "sample_instance", 1),
                patch.object(feed, "measurements", [(START + 115, UNREG)]),
                patch.object(feed, "latest_sets", return_value={2: DATA}),
                patch.object(feed.glob, "glob", return_value=[str(path)]),
                patch.object(feed.time, "time", return_value=START + 115),
                patch.object(feed.os.path, "getmtime", return_value=START + 110),
            ):
                v = json.loads(feed.ROUTES["/overlay.json"]())
                self.assertEqual(v["client"]["rows"][-1][2], "#9")
                self.assertFalse(v["server"]["rows"])
                self.assertEqual(v["elapsed"], 95)


class Graphics(unittest.TestCase):
    def test_peers_follow_selection_without_exposing_other_logs(self):
        statuses = {i: dict(DATA, bench_instance=i, runs=[dict(RUN, dir="/private")]) for i in range(1, 5)}
        for selected in statuses:
            peers = broadcast.other_benches(statuses, selected, [1, 2, 3, 4], START + 90)
            self.assertEqual([p["instance"] for p in peers], [i for i in statuses if i != selected])
            self.assertNotIn("private", json.dumps(peers))
            self.assertTrue(all(p["state"] == "running" for p in peers))
            for state in ("running", "between"):
                frame = overlay.render(dict(view(), state=state, peers=peers), 0)
                self.assertGreater(frame.getpixel((1440, 260))[3], 200)
                if state == "running":
                    self.assertEqual(frame.getpixel((960, 540))[3], 0)

    def test_peer_start_idle_hidden_and_expired(self):
        private = dict(DATA, no_feed=True, bench_instance=1)
        old = dict(DATA, bench_instance=4, runs=[dict(RUN, started="2025-01-01T00:00:00Z")])
        peers = broadcast.other_benches({1: private, 2: DATA, 4: old}, 3, [1], START + 5)
        self.assertEqual([p["state"] for p in peers], ["idle", "starting", "idle"])
        self.assertEqual(peers[1]["name"], "TRUnet")
        self.assertNotIn("name", peers[0])
        self.assertNotIn("name", peers[2])

    def test_disconnect_and_interpolation(self):
        source = overlay.Feed("unused")
        source.latest = (10, view([(111, UNREG)]))
        self.assertAlmostEqual(source.view(11)["elapsed"], 116)
        self.assertIsNone(source.view(13)["alert"])
        self.assertIn("alert", source.latest[1])
        self.assertEqual(source.view(16)["state"], "offline")

    def test_transparency_and_alert(self):
        example = json.loads((ROOT / "examples/unreg.json").read_text())
        frame = overlay.render(example, 1)
        self.assertEqual(frame.size, (1920, 1080))
        self.assertEqual(frame.mode, "RGBA")
        self.assertIsNone(frame.crop((300, 200, 1620, 700)).getchannel("A").getbbox())
        self.assertGreater(frame.getpixel((780, 765))[3], 200)
        self.assertEqual(overlay.render(dict(example, alert=None), 1).getpixel((780, 765))[3], 0)

    def test_standby_and_summary(self):
        cases = [
            view(up=False),
            view(up=False, elapsed=400),
            view(data=None),
            view(data=dict(DATA, runs=[])),
            view(data=dict(DATA, state="done")),
            view(data=dict(DATA, state="aborted")),
            overlay.OFFLINE,
        ]
        self.assertEqual(
            [v["state"] for v in cases],
            ["starting", "stalled", "idle", "between", "complete", "stopped", "offline"],
        )
        for v in cases:
            with self.subTest(state=v["state"]):
                frame = overlay.render(v, 0)
                self.assertEqual(frame.getpixel((960, 540))[3], 0 if v["state"] == "offline" else 255)


if __name__ == "__main__":
    unittest.main()

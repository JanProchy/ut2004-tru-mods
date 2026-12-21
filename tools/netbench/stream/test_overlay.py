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
import chart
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
    def test_run_totals_survive_log_rollover_and_refresh(self):
        events = [(-1, UNREG), (1, UNREG), (2, UNREG.replace("res=UNREG", "res=HIT")),
                  (3, UNREG.replace("res=UNREG", "res=GHOST")), (4, HIT)]
        events += [(10, "NBSTAT t=10 shots=42")] * 401
        for elapsed in (114, 115):
            v = view(events, elapsed=elapsed)
            self.assertEqual(v["server"].get("totals"), {"UNREG": 1, "GHOST": 1, "HS LOST": 1})
            self.assertNotIn("alert", v)
        frame = overlay.render(v, 0)
        del v["server"]["totals"]
        self.assertNotEqual(frame.crop((730, 885, 1390, 915)).tobytes(),
                            overlay.render(v, 0).crop((730, 885, 1390, 915)).tobytes())

    def test_rejoin_reads_selected_run_with_original_event_times(self):
        cmd = feed.server_command(3, START)
        self.assertIn(f"-u ut2004-bench3 --since=@{int(START)}", cmd)
        raw = json.dumps({"MESSAGE": UNREG, "__REALTIME_TIMESTAMP": str(int((START + 1) * 1e6))})
        self.assertEqual(feed.journal_sample(raw), (START + 1, UNREG))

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

    def test_refused_false_claim_is_not_an_unregistered_hit(self):
        def shot(aim, res, head="0"):
            return broadcast.verdict({"new": "1", "bel": "1", "res": res, "head": head}, aim)

        for aim in ("lie-body", "lie-high", "lie-wall"):
            self.assertEqual(shot(aim, "UNREG"), ("REFUSED", "False claim", "ok"))
            self.assertEqual(shot(aim, "TOL"), ("FALSE HIT", "Accepted", "bad"))
            self.assertEqual(broadcast.server_view([HIT], aim)["rows"][0][1], "FALSE HIT")
        self.assertEqual(shot("lie-head", "HIT")[0], "BODY")
        self.assertEqual(shot("lie-head", "HIT", "1")[0], "FALSE HS")
        self.assertEqual(shot("lie-head", "UNREG")[0], "UNREG")
        self.assertEqual(shot("body", "UNREG")[0], "UNREG")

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
        self.assertEqual(v["current"]["aim"], chart.metric("duel", "lg")[0])
        self.assertEqual([(r[1], r[3]) for r in v["client"]["rows"]], [("MOTION", "2 snaps"), ("VIEW", "4 jumps")])
        self.assertEqual(v["server"]["rows"][0][1], "SAMPLE")
        overlay.render(v, 0)

    def test_duel_intermission(self):
        runs = [dict(RUN, aim="duel", state=s) for s in ("failed", "pending")]
        v = view(data=dict(DATA, runs=runs))
        self.assertEqual(v["queue"][0]["aim"], "Position snaps")
        self.assertEqual(v["results"][0]["aim"], "Position snaps")
        overlay.intermission(v, START)

    def test_hit_counter_is_for_the_lightning_gun_only(self):
        stat = [(114, "NBSTAT t=2 tick=90 ping=30 hits=0 shots=12 head=0")]
        v = view(stat, data=dict(DATA, runs=[dict(RUN, weapon="bio-alt")]))
        self.assertNotIn("hits", v["server"])
        self.assertEqual(v["server"]["shots"], "12")
        overlay.render(v, 0)
        self.assertEqual(view(stat, data=dict(DATA, runs=[dict(RUN, weapon="lg")]))["server"]["hits"], "0")

    def bench(self, root, name, result, stamp="20261217-100000", state="done", scenario=None, **fields):
        """One finished run as matrix.sh leaves it: a run directory and the status of its set."""
        run = Path(root, f"{stamp}-{name}")
        run.mkdir()
        i = dict(label=name, mode="newnet", aim="body", secs="240", netem="delay 25ms 8ms", seed="1", tick="90", map="DM-NetBench",
                 fps="120", netspeed="25000", move="", target="bot", bench_instance="1", pu=name, pb="TRUNetBench_t30", weapon="lg")
        i.update(fields)
        (run / "run.txt").write_text(" ".join(f"{k}={v}" for k, v in i.items()) + "\n")
        entry = dict(state=state, dir=str(run), aim=i["aim"], weapon=i["weapon"], result=result, package=name, mode=i["mode"])
        out = Path(root, "sets", run.name)
        out.mkdir(parents=True)
        (out / "status.json").write_text(json.dumps({"runs": [entry], **({"scenario": {"name": scenario}} if scenario else {})}))
        return entry

    def test_chart_compares_equal_conditions_only(self):
        hit = lambda pct, n=100: {"unreg_pct": pct, "shots": n}
        public = {k: {"key": k} for k in ("A", "B", "C", "D", "E", "F", "stock")}
        with tempfile.TemporaryDirectory() as root:
            now = self.bench(root, "A", None, state="running")
            self.bench(root, "B", hit(4), seed="9", secs="120")
            self.bench(root, "B", hit(2), seed="8", stamp="20261217-110000")
            self.bench(root, "B", hit(90), seed="8", stamp="20261217-090000")   # repeated later: the older run is out
            self.bench(root, "stock", hit(1), mode="stock", pu="")
            for name, other in (("C", {"map": "DM-Rankin"}), ("D", {"netem": "delay 50ms"}), ("E", {"pb": "TRUNetBench_t19"}),
                                ("F", {"move": "623"})):
                self.bench(root, name, hit(0), **other)
            self.bench(root, "SECRET", hit(0))
            self.bench(root, "D", hit(0), scenario="review-x", stamp="20261217-120000")
            c = chart.build(now, root, public, broadcast.title)
        self.assertEqual([(r["name"], r["v"]) for r in c["rows"]], [("Stock", 1), ("B", 3), ("A", None)])
        self.assertEqual([r["runs"] for r in c["rows"]], [1, 2, 0])
        self.assertTrue(c["rows"][-1]["current"])
        v = dict(view([(114, HIT)]), chart=c)
        for peers in ([], [{"instance": i, "state": "active"} for i in (1, 3, 4)]):
            overlay.render(dict(v, peers=peers), 0)

    def test_chart_metric_matches_the_test(self):
        self.assertEqual(chart.metric("head", "sniper")[0], "Headshots lost")
        self.assertEqual(chart.metric("miss", "lg")[0], "Ghost hits")
        self.assertEqual(chart.metric("body", "flak")[0], "Hits lost")
        snaps = {"smooth": {"snaps": 50, "secs": 120}}
        self.assertEqual(chart.pool([chart.sample(snaps, chart.metric("duel", "lg")[3])])[0], 25)
        ratio = {"w": {"metrics": {"hit.reg_ratio": {"v": 0.92, "lo": 0.9, "hi": 0.94, "n": 500, "unit": "ratio"}}}}
        self.assertAlmostEqual(chart.pool([chart.sample(ratio, chart.metric("body", "mini")[3])])[0], -8)
        self.assertIsNone(chart.sample({"unreg_pct": None, "shots": 5}, chart.metric("body", "lg")[3]))

    def test_no_chart_without_the_list_of_private_netcodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            lineup = Path(tmp, "lineup.json")
            lineup.write_text('{"netcodes": [{"key": "A"}, {"key": "B"}]}')
            with self.assertRaises(OSError):
                chart.published(lineup, Path(tmp, "private.txt"))
            Path(tmp, "private.txt").write_text("B\n")
            self.assertEqual(list(chart.published(lineup, Path(tmp, "private.txt"))), ["A"])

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
        self.assertIsNone(frame.crop((300, 230, 1620, 700)).getchannel("A").getbbox())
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


class StreamConfirmation(unittest.TestCase):
    def test_feed_preserves_original_progress_time(self):
        from io import BytesIO
        from unittest.mock import Mock
        import supervise
        with tempfile.TemporaryDirectory(dir='.') as root:
            progress = Path(root)/'progress'
            progress.write_text('fps=30\n')
            with (patch.object(supervise, 'PROGRESS', str(progress)),
                  patch.object(supervise.os.path, 'getmtime', return_value=100),
                  patch.object(supervise.time, 'time', return_value=105),
                  patch.object(supervise.urllib.request, 'urlopen') as transport):
                supervise.report(Mock(inst=1, connected=True, view='ok'), {'camera': 'director'})
        data = transport.call_args.args[0].data
        request = Mock(path='/utdv-status', client_address=('127.0.0.1', 1),
                       headers={'Content-Length': str(len(data))}, rfile=BytesIO(data))
        with patch.object(feed, 'UTDV', {}), patch.object(feed.time, 'time', return_value=116):
            feed.H.do_POST(request)
            self.assertEqual(feed.UTDV['data']['source_ts'], 100)


if __name__ == "__main__":
    unittest.main()

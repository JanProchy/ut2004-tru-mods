"""host_diff.py and the TRUnet v17 measurement setup (docs/netbench/trunet-v17-measurement.md). No network, no bench."""
import json
import math
import sys
import re
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import host_diff as H  # noqa: E402
import suite  # noqa: E402


def lg(shots, unreg=0, head_lost=None, ghost=None):
    """A minimal result.json of a Lightning Gun row."""
    m = {"hit.unreg_pct": {"k": unreg, "n": shots}}
    if ghost is not None:
        m = {"hit.ghost_pct": {"k": ghost, "n": shots}}
    res = {"w": {"metrics": m}}
    if head_lost is not None:
        res.update(head_shots=shots, head_lost_pct=round(100 * head_lost / shots, 1))
    return res


def duel(snaps, secs=240):
    return {"smooth": {"snaps": snaps, "secs": secs}}


def pair(a_unreg, b_unreg, head_a=3, head_b=3, ghost_b=0, snaps_b=40, rows=8, shots=400):
    a, b = {}, {}
    for s in range(1, rows + 1):
        a[f"lag-body-jit-s{s}"], b[f"lag-body-jit-s{s}"] = lg(shots, a_unreg), lg(shots, b_unreg)
        a[f"lag-head-jit-s{s}"], b[f"lag-head-jit-s{s}"] = lg(shots, 0, head_a), lg(shots, 0, head_b)
        a[f"lag-miss-jit-s{s}"], b[f"lag-miss-jit-s{s}"] = lg(shots, ghost=0), lg(shots, ghost=ghost_b)
        a[f"lag-duel-jit-s{s}"], b[f"lag-duel-jit-s{s}"] = duel(40), duel(snaps_b)
    return a, b


class Stats(unittest.TestCase):
    def test_fisher_matches_known_values(self):
        # 2x2 [[1, 9], [11, 3]], the example of the Wikipedia article on the test: two-sided p = 0.002759
        self.assertAlmostEqual(H.fisher(1, 10, 11, 14), 0.002759, places=5)
        self.assertEqual(H.fisher(0, 100, 0, 100), 1.0)

    def test_holm_is_monotone_and_capped(self):
        self.assertEqual(H.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
        self.assertEqual(H.holm([0.9, 0.8]), [1.0, 1.0])

    def test_families_pool_conditions_and_seeds(self):
        self.assertEqual(H.family("lag-head-bad-move-s3"), "lag-head")
        self.assertEqual(H.family("lag-head-100-s1"), "hp-head")
        self.assertEqual(H.family("net-head-asym-d2"), "net-head")
        self.assertEqual(H.family("w-shield-body-bad"), "w-shield-body")
        self.assertEqual(H.family("lie-body-shock-s2"), "lie-body-shock")
        self.assertEqual(H.family("lie-head-jit"), "lie-head")
        for row in suite.load_suite("std2")["rows"]:   # every row has a family, primary ones among them
            self.assertTrue(H.family(row["id"]))
        fams = {H.family(r["id"]) for r in suite.load_suite("std2")["rows"]}
        fams |= {H.family(r["id"]) for r in suite.load_suite("ride")["rows"]}
        self.assertLessEqual(set(H.PRIMARY_FAMILIES), fams)


class Verdicts(unittest.TestCase):
    def test_identical_hosts_with_enough_data_are_same(self):
        a, b = pair(4, 4, rows=12, shots=1000)
        out = H.compare(a, b)
        self.assertEqual(out["verdict"], "SAME", H.report(out, "A", "B"))

    def test_a_clear_registration_difference_is_different(self):
        a, b = pair(4, 40)
        out = H.compare(a, b)
        self.assertEqual(out["verdict"], "DIFFERENT")
        self.assertIn(("lag-body", "hit.unreg_pct"), {(x.get("family"), x["metric"]) for x in out["flagged"]})

    def test_a_small_ghost_signal_with_one_run_is_undecided_not_same(self):
        a, b = pair(4, 4, ghost_b=1, rows=8, shots=160)
        out = H.compare(a, b)
        self.assertEqual(out["verdict"], "UNDECIDED")

    def test_snaps_compare_as_rates_with_a_relative_margin(self):
        a, b = pair(4, 4, snaps_b=80, rows=8, shots=400)
        out = H.compare(a, b)
        flagged = {(x.get("family"), x["metric"]) for x in out["flagged"]}
        self.assertIn(("lag-duel", "snaps"), flagged)
        fam = next(x for x in out["families"] if x["family"] == "lag-duel")
        self.assertAlmostEqual(math.exp(fam["est"]), 2.0, delta=0.05)

    def test_a_missing_expected_row_is_incomplete_not_same(self):
        a, b = pair(4, 4, rows=12, shots=1000)
        del b["lag-head-jit-s1"]
        out = H.compare(a, b, expected=set(a))
        self.assertEqual(out["verdict"], "INCOMPLETE")
        self.assertEqual(out["missing"], ["lag-head-jit-s1"])

    def test_a_pair_from_two_instances_is_incomplete(self):
        a, b = pair(4, 4, rows=12, shots=1000)
        ia = {r: {"1"} for r in a}
        ib = dict(ia, **{"lag-body-jit-s1": {"2"}})
        out = H.compare(a, b, expected=set(a), ia=ia, ib=ib)
        self.assertEqual(out["verdict"], "INCOMPLETE")
        self.assertEqual(out["split_instances"], ["lag-body-jit-s1"])
        self.assertEqual(H.compare(a, b, expected=set(a), ia=ia, ib=ia)["verdict"], "SAME")

    def test_no_common_rows_is_empty(self):
        a, _ = pair(4, 4)
        self.assertEqual(H.compare(a, {})["verdict"], "EMPTY")

    def test_zero_snaps_on_both_sides_do_not_crash_and_stay_open(self):
        est, lo, hi, p, n = H.family_test("r", [(0, 4.0, 0, 4.0), (0, 4.0, 0, 4.0)])
        self.assertEqual((est, p, n), (0.0, 1.0, 2))
        self.assertTrue(lo < -1 and hi > 1)

    def test_a_package_name_becomes_its_key(self):
        self.assertEqual(H.as_key("TRUUTComp_v20.MutUTComp__trust"), "TRUUTComp_v20__trust")
        self.assertEqual(H.as_key("TRUUTComp_v20"), "TRUUTComp_v20")

    def test_review_sets_name_their_tags_and_rows(self):
        sd = suite.load_suite("std2")
        ta, tb, rows = H.review_set(sd, "trust", "TRUUTComp_v20", "TRUUTComp_v20__trust")
        self.assertEqual((ta, tb, len(rows)), ("rta", "rtb", 29))
        ta, tb, rows = H.review_set(sd, "host", "TRUUTComp_v20", "TAMv45_Alpha__tru17")
        self.assertEqual((ta, tb, len(rows)), ("rha", "rhb", 24))

    def test_ghost_share_of_hit_rows_is_ignored(self):
        res = {"w": {"metrics": {"hit.ghost_pct": {"k": 1, "n": 1}, "hit.unreg_pct": {"k": 0, "n": 160},
                                 "hit.reg_ratio": {"k": 160, "n": 160.0}}}}
        self.assertEqual(set(H.counts(res)), {"hit.unreg_pct"})
        self.assertIn("hit.ghost_pct", H.counts(res, miss=True))

    def test_repeats_of_a_row_are_summed(self):
        merged = H.merge([lg(100, 1), lg(100, 3)])
        self.assertEqual(H.counts(merged)["hit.unreg_pct"], ("p", 4, 200))


class Setup(unittest.TestCase):
    """The lineup, suites and bench files of the v17 measurement agree with each other."""

    def test_both_hosts_load_the_same_core_package(self):
        cores = set()
        for name in ("TRUUTComp_v20.with", "TAMv45_Alpha__tru17.with"):
            lines = [x.strip() for x in (HERE / "netcodes" / name).read_text().splitlines()]
            cores |= {x for x in lines if x.startswith("TRUnet_")}
        self.assertEqual(cores, {"TRUnet_v17"})

    def test_no_suite_page_has_more_than_two_trunet_rows(self):
        for sd in suite.catalogs():
            names = [n["name"] for n in sd["lineup"] if "trunet" in n["name"].lower()]
            self.assertLessEqual(len(names), 2, (sd["name"], names))

    def test_new_versions_show_their_predecessors_meanwhile(self):
        lineup = {n["key"]: n for n in suite.load_variants()}
        self.assertEqual(lineup["TRUUTComp_v20"]["was"], "TRUUTComp_v19")
        self.assertEqual(lineup["TAMv45_Alpha__tru17"]["was"], "TAMv45_Alpha__tustru")
        std2 = suite.load_suite("std2")["netcodes"]
        self.assertIn("TRUUTComp_v24", std2)
        self.assertNotIn("TRUUTComp_v23", std2)
        self.assertNotIn("TRUUTComp_v20", std2)
        shown = {name: next(n for n in suite.suite_lineup(suite.load_suite(name), suite.load_lineup()) if n["key"] == "TRUUTComp_v24")
                 for name in ("std1", "std2")}
        self.assertEqual({k: (n["was"], n["was_version"]) for k, n in shown.items()},
                         {"std1": ("TRUUTComp_v23", "1.10"), "std2": ("TRUUTComp_v23", "1.10")})
        self.assertNotIn("suites", shown["std1"])
        self.assertIn("TAMv45_Alpha__tru17", std2)
        self.assertNotIn("TRUUTComp_v19", std2)
        self.assertNotIn("TAMv45_Alpha__tustru", std2)

    def test_review_set_matches_the_plan_and_pairs_rows_on_one_instance(self):
        with tempfile.TemporaryDirectory() as tmp:
            H.plan("TRUUTComp_v20", "newnet", "TAMv45_Alpha.ReTAM__tru17", "game", suite.load_suite("std2"), Path(tmp))
            for k in range(1, 5):
                name = f"scen-review-std2-host-{k}.txt"
                self.assertEqual((Path(tmp) / name).read_text(), (HERE / name).read_text(), name)
        rows = {r["id"] for r in suite.load_suite("std2")["rows"]}
        for k in range(1, 5):
            labels = [line.split()[0] for line in (HERE / f"scen-review-std2-host-{k}.txt").read_text().splitlines()
                      if line and not line.startswith("#")]
            a = sorted(x[4:] for x in labels if x.startswith("rha-"))
            b = sorted(x[4:] for x in labels if x.startswith("rhb-"))
            self.assertEqual(a, b)
            self.assertLessEqual(set(a), rows)


    def test_tam_set_matches_the_plan_and_its_labels_are_its_own(self):
        with tempfile.TemporaryDirectory() as tmp:
            H.plan("TRUTAM_v20.TeamArenaMaster__tam17", "game", "TAMv45_Alpha.ReTAM__tru17", "game",
                   suite.load_suite("std2"), Path(tmp), ("lag-duel", "lag-move", "lag-wall", "hp-duel"), "tam", ("rma", "rmb"))
            for k in range(1, 5):
                name = f"scen-review-std2-tam-{k}.txt"
                self.assertEqual((Path(tmp) / name).read_text(), (HERE / name).read_text(), name)
        # compare --set picks runs by label tag and package: two sets must never share a label
        seen = {}
        for f in sorted(HERE.glob("scen-review-*-[1-4].txt")):
            for line in f.read_text().splitlines():
                if line and not line.startswith("#"):
                    label = line.split()[0]
                    self.assertNotIn(label, seen, f"{label} in {f.name} and {seen.get(label)}")
                    seen[label] = f.name
        ta, tb, rows = H.review_set(suite.load_suite("std2"), "tam", "TRUTAM_v20__tam17", "TAMv45_Alpha__tru17")
        self.assertEqual((ta, tb), ("rma", "rmb"))
        self.assertEqual(len(rows), 26)

    def test_dodgefix75_set_runs_at_75_hz(self):
        # TUS's main server ticks at 75 Hz: the TUS-only set runs its rows there (plan --tick, compare --tick)
        sd = suite.load_suite("std2")
        sd75 = dict(sd, rows=[dict(r, tick=75) for r in sd["rows"]])
        with tempfile.TemporaryDirectory() as tmp:
            H.plan("TAMv45_Alpha.ReTAM__tru17", "game", "TAMv45_Alpha.ReTAM__tru17ndf", "game", sd75, Path(tmp),
                   ("lag-duel", "lag-move", "lag-wall", "hp-duel"), "dodgefix75", ("rda", "rdb"))
            for k in range(1, 5):
                name = f"scen-review-std2-dodgefix75-{k}.txt"
                self.assertEqual((Path(tmp) / name).read_text(), (HERE / name).read_text(), name)
        ticks = {re.findall(r"'[^']*'|\S+", line)[8] for k in range(1, 5)
                 for line in (HERE / f"scen-review-std2-dodgefix75-{k}.txt").read_text().splitlines()
                 if line and not line.startswith("#")}
        self.assertEqual(ticks, {"75"})

    def test_nur75_set_runs_at_75_hz(self):
        # TUS's own move rate off on the server (variant server ini), against tru17, both at TUS's 75 Hz
        sd = suite.load_suite("std2")
        sd75 = dict(sd, rows=[dict(r, tick=75) for r in sd["rows"]])
        with tempfile.TemporaryDirectory() as tmp:
            H.plan("TAMv45_Alpha.ReTAM__tru17", "game", "TAMv45_Alpha.ReTAM__tru17nur", "game", sd75, Path(tmp),
                   ("lag-duel", "lag-move", "lag-wall", "hp-duel"), "nur75", ("rua", "rub"))
            for k in range(1, 5):
                name = f"scen-review-std2-nur75-{k}.txt"
                self.assertEqual((Path(tmp) / name).read_text(), (HERE / name).read_text(), name)
        server = (HERE / "netcodes" / "TAMv45_Alpha__tru17nur.server.ini").read_text()
        self.assertIn("[TAMv45_Alpha.ReTAM]\nUseNetUpdateRate=False", server)

    def test_move_rate_sets_use_duel_rows_at_75_hz(self):
        # TUS's client move rate (DesiredNetUpdateRate) at 75 and 120: duel rows only, where both players move
        sd = suite.load_suite("std2")
        sd75 = dict(sd, rows=[dict(r, tick=75) for r in sd["rows"]])
        for rate, tags in ((75, ("rva", "rvb")), (120, ("rwa", "rwb"))):
            with tempfile.TemporaryDirectory() as tmp:
                H.plan("TAMv45_Alpha.ReTAM__tru17", "game", f"TAMv45_Alpha.ReTAM__tru17nr{rate}", "game", sd75, Path(tmp),
                       ("lag-duel", "hp-duel"), f"nr{rate}", tags)
                for k in range(1, 5):
                    name = f"scen-review-std2-nr{rate}-{k}.txt"
                    self.assertEqual((Path(tmp) / name).read_text(), (HERE / name).read_text(), name)
            client = (HERE / "netcodes" / f"TAMv45_Alpha__tru17nr{rate}.ini").read_text()
            self.assertIn(f"[TAMv45_Alpha.RePlayer]\nDesiredNetUpdateRate={rate}", client)
        # TUS clamps a rate below MinNetUpdateRate (default 90): the server must allow 75
        server = (HERE / "netcodes" / "TAMv45_Alpha__tru17nr75.server.ini").read_text()
        self.assertIn("[TAMv45_Alpha.ReTAM]\nMinNetUpdateRate=75", server)

    def test_game_speed_set(self):
        # TUS runs at game speed 1.04: stock MutGameSpeed in the variant's list, its setting in the variant server ini
        sd = suite.load_suite("std2")
        sd75 = dict(sd, rows=[dict(r, tick=75) for r in sd["rows"]])
        with tempfile.TemporaryDirectory() as tmp:
            H.plan("TAMv45_Alpha.ReTAM__tru17", "game", "TAMv45_Alpha.ReTAM__tru17gs104", "game", sd75, Path(tmp),
                   ("lag-duel", "hp-duel"), "gs104", ("rxa", "rxb"))
            for k in range(1, 5):
                name = f"scen-review-std2-gs104-{k}.txt"
                self.assertEqual((Path(tmp) / name).read_text(), (HERE / name).read_text(), name)
        net = HERE / "netcodes"
        self.assertIn("UnrealGame.MutGameSpeed", (net / "TAMv45_Alpha__tru17gs104.with").read_text().split())
        self.assertIn("[UnrealGame.MutGameSpeed]\nNewGameSpeed=1.04", (net / "TAMv45_Alpha__tru17gs104.server.ini").read_text())

    def test_v18_sets(self):
        # TRUnet v18 with its smoothing off (as released) and on: lifts and jump pads, std2 movement and hits; and v17 to v18
        off, on, v17 = (f"TAMv45_Alpha.ReTAM__{v}" for v in ("tru18gs104", "tru18sm", "tru17gs104"))
        for name, base, a, b, rows, tags in (
                ("v18", "ride", off, on, ("lag-lift", "lag-pad", "lag-liftbody", "lag-lifthead"), ("rea", "reb")),
                ("v18", "std2", off, on, ("lag-duel", "lag-move", "lag-wall", "hp-duel"), ("rfa", "rfb")),
                ("v18hit", "std2", off, on, ("lag-body", "lag-head"), ("rla", "rlb")),
                ("v17v18", "std2", v17, off, H.REVIEW_ROWS, ("rna", "rnb"))):
            sd = suite.load_suite(base)
            with tempfile.TemporaryDirectory() as tmp:
                H.plan(a, "game", b, "game", dict(sd, rows=[dict(r, tick=75) for r in sd["rows"]]), Path(tmp), rows, name, tags)
                for k in range(1, 5):
                    f = f"scen-review-{base}-{name}-{k}.txt"
                    self.assertEqual((Path(tmp) / f).read_text(), (HERE / f).read_text(), f)
        net = HERE / "netcodes"
        for v, seconds in (("tru18gs104", "0"), ("tru18sm", "0.04")):
            self.assertIn(f"ProxySmoothTime={seconds}\n", (net / f"TAMv45_Alpha__{v}.ini").read_text())
            self.assertIn(f"/srv/ut-netbench-{v}/System", (net / f"TAMv45_Alpha__{v}.with").read_text())
            self.assertIn("TRUnet_v18", (net / f"TAMv45_Alpha__{v}.with").read_text().split())

    def test_ride_is_no_public_study_and_needs_its_head_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = [s["name"] for s in suite.studies(suite.load_variants() + suite.canonical_lineup(), Path(tmp))]
            self.assertFalse({"ride", "ride2"} & set(names))
            sd = suite.load_suite("ride")
            row = next(r for r in sd["rows"] if r["aim"] == "lift-head")
            run = Path(tmp) / "20261222-120000-rea-x"
            run.mkdir()
            (run / "run.txt").write_text(
                f"label=rea-{row['id']} mode=game aim=lift-head secs=240 netem={row['netem']} seed={row['seed']} tick=90 "
                f"map=DM-NetBench2 fps=120 netspeed=25000 move= target={row['target']} bench_instance=1\n"
                "pu=TAMv45_Alpha.ReTAM__tru18sm pb=TRUNetBench_t38 weapon=lg date=2026-12-22T12:00:00+00:00\n")
            for extra, found in (({}, 0), ({"head_shots": 40, "head_lost_pct": 5.0}, 1)):
                (run / "result.json").write_text(json.dumps({"shots": 90, "hits": 88} | extra))
                self.assertEqual(len(list(suite.direct_runs(sd, [Path(tmp)], {row["id"]}, "", isolated=True))), found, extra)

    def test_ride2_is_ride_on_the_one_hall_map(self):
        old, new = suite.load_suite("ride"), suite.load_suite("ride2")
        self.assertEqual((old["map"], new["map"]), ("DM-NetBench2", "DM-NetBench3"))
        self.assertEqual((old["rows"], old["secs"]), (new["rows"], new["secs"]))

    def test_ride_aims_reach_the_runner(self):
        import re
        aims = {r["aim"] for r in suite.load_suite("ride")["rows"]}
        text = (HERE / "runner.py").read_text()
        pattern = "".join(re.findall(r'r"([^"]*)"', text[text.index('("aim",'):text.index('("netem",')]))
        for aim in aims:
            self.assertTrue(re.fullmatch(pattern, aim), aim)

    def test_proxy_smoothing_sets(self):
        # TUS proxy smoothing (ProxySmoothTime) against its baseline at the same game speed, movement and hitreg rows
        sd = suite.load_suite("std2")
        sd75 = dict(sd, rows=[dict(r, tick=75) for r in sd["rows"]])
        move, hit = ("lag-duel", "lag-move", "lag-wall", "hp-duel"), ("lag-head", "lag-body")
        for b, name, rows, tags in (("sm104", "sm104", move, ("rya", "ryb")), ("sm104", "sm104hit", hit, ("rza", "rzb")),
                                    ("sm2", "sm2", move, ("rpa", "rpb")), ("sm2", "sm2hit", hit, ("rqa", "rqb")),
                                    ("sm3", "sm3", move, ("rja", "rjb")), ("sm3", "sm3hit", hit, ("rka", "rkb")),
                                    ("sm4", "sm4", move, ("rba", "rbb")), ("sm4", "sm4hit", hit, ("rca", "rcb"))):
            with tempfile.TemporaryDirectory() as tmp:
                H.plan("TAMv45_Alpha.ReTAM__tru17gs104", "game", f"TAMv45_Alpha.ReTAM__tru17{b}", "game", sd75,
                       Path(tmp), rows, name, tags)
                for k in range(1, 5):
                    f = f"scen-review-std2-{name}-{k}.txt"
                    self.assertEqual((Path(tmp) / f).read_text(), (HERE / f).read_text(), f)
        net = HERE / "netcodes"
        for b in ("sm104", "sm2", "sm3", "sm4"):
            self.assertIn("ProxySmoothTime=0.04", (net / f"TAMv45_Alpha__tru17{b}.ini").read_text())
            w = (net / f"TAMv45_Alpha__tru17{b}.with").read_text()
            self.assertIn("UnrealGame.MutGameSpeed", w.split())
            self.assertIn(f"/srv/ut-netbench-tru17{b}/System", w)
            self.assertIn("[UnrealGame.MutGameSpeed]\nNewGameSpeed=1.04",
                          (net / f"TAMv45_Alpha__tru17{b}.server.ini").read_text())

if __name__ == "__main__":
    unittest.main()

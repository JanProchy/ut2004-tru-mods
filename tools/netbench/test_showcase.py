"""Offline publication regressions. Run python3 -I tools/netbench/test_showcase.py."""
import json
import os
from unittest.mock import patch
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import suite
import scoring
import wmetrics


def script(name):
    return runpy.run_path(str(HERE / (name + ".py")))


EXPORT = script("showcase-export")
SUITE = suite.load_suite()
ROWS = {r["id"]: r for r in SUITE["rows"]}
STOCK = [{"key": "stock"}]


class RunSelection(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, stamp, rid, hits=1, **overrides):
        row = ROWS[rid]
        fields = dict(label="stock-" + rid, mode="stock", aim=row["aim"], secs=240,
                      netem=row["netem"], seed=row["seed"], tick=row["tick"], map="DM-Rankin",
                      fps=120, netspeed=25000, move=row["move"], target=row["target"], bench_instance=1,
                      pu="TRUUTComp_t23", pb="TRUNetBench_t23", weapon=row["weapon"], date="today",
                      netem_in=row["netem_in"], target_in=row["target_in"])
        if row["aim"] == "lie-body":
            fields["pb"] = "TRUNetBench_t24"
        fields.update(overrides)
        d = self.root / (stamp + "-" + fields["label"])
        d.mkdir()
        (d / "run.txt").write_text(" ".join(f"{k}={v}" for k, v in fields.items()).replace(" pu=", "\npu="))
        res = dict(shots=50, hits=hits)
        if row["aim"].startswith("lie-"):
            res.update(aim_lie=row["aim"][4:], lie_verified_pct=92,
                       w={"lie_bins": {"5": dict(shots=40, hits=hits, heads=0)}})
        if row["aim"] == "lie-body":
            res["shots"] = 156
            res["w"] = {"pairing": {"method": "server-ack", "pairs": 156},
                        "lie_bins": {g: dict(shots=26, hits=hits if g == "5" else 0, heads=0)
                                     for g in ("5", "8", "13", "25", "50", "100")}}
        (d / "result.json").write_text(json.dumps(res))
        return d

    def test_catalogs_ignore_presentation_metadata(self):
        canonical = suite.load_lineup()[0]
        meta = self.root/'meta.json'
        meta.write_text(json.dumps({canonical['key']:dict(version='display override')}))
        with patch.dict(os.environ, NETCODE_META_FILE=str(meta)):
            self.assertEqual(suite.load_lineup()[0]['version'],'display override')
            catalog = next(s for s in suite.catalogs() if s['name'] == 'std1')
            self.assertEqual(catalog['lineup'][0],canonical)

    def test_studies_ignore_unpublished_reference(self):
        rid = 'lie-body-jit'
        sd = dict(SUITE, name='study', rows=[ROWS[rid]], netcodes=['stock'])
        self.write('20261201-010000',rid)
        path = self.root/'published/study.json'
        path.parent.mkdir()
        path.write_text(json.dumps(dict(revision='public',slots={})))
        with patch.object(suite,'suite_names',return_value=['study']), patch.object(suite,'load_suite',return_value=sd):
            self.assertEqual(suite.studies(STOCK,self.root)[0]['done'],0)

    def test_isolated_review(self):
        self.assertTrue(suite.review_status({'review': True}))
        self.assertEqual(suite.reference_slots({'a':'old'}, {'a':'new'}), {'a':'new'})
        with patch.dict(os.environ, UT_ADMIN_URL='https://fixture.invalid'):
            runner = script('runner')
        grant = dict(id='job1', attempt='attempt1', allocation=[1], review='source', runs=[
            dict(id='stock:one:1', part=1, secs=240, map='DM-Rankin',
                 settings=dict(label='stock-one', mode='stock', aim='body', seed=1, tick=90))])
        plan = runner['frozen_set'](grant)
        parts = runner['commands'](plan,self.root)
        runner['review_plan'](plan,parts,self.root/'private')
        env = parts[0][1]
        self.assertEqual(Path(env['OUT']), self.root/'private/job1/attempt1')
        self.assertTrue(suite.review_status(dict(scenario=dict(name=env['NB_SCENARIO']))))
        self.assertEqual(env['NB_SCENARIO_REV'],'source')

    def test_validation_failures_are_not_missing_or_publishable(self):
        rid = 'lag-body-jit-bot-s1'
        sd = dict(SUITE, rows=[ROWS[rid]])
        d = self.write('20261219-010000',rid)
        status = self.root/'sets/test/status.json'
        status.parent.mkdir(parents=True)
        status.write_text(json.dumps(dict(set_id='test',runs=[dict(dir=str(d),state='done',
            mode='stock',label='stock-'+rid,**{k:v for k,v in ROWS[rid].items() if k not in ('id','part')},
            secs=240,map='DM-Rankin',bench='TRUNetBench_t23')])))
        (d/'result.json').write_text('{}')
        records = suite.archive_evidence(sd,self.root,self.root/'empty')
        self.assertEqual(len(records),1)
        self.assertTrue(records[0]['error'])
        with self.assertRaises(ValueError):
            suite.selected_index(sd,self.root,self.root/'empty',{'revision':'bad',
                'slots':{'stock:'+rid:suite.contribution(records[0])}})

    def test_study_archive_is_verifiable_but_never_selectable(self):
        rid = 'lie-body-jit'
        sd = dict(SUITE, rows=[ROWS[rid]])
        ordinary = self.root/'ordinary'
        reviews = self.root/'netbench-reviews'
        archive = reviews/'job'/'attempt'
        with patch.dict(os.environ, UT_ADMIN_URL='https://fixture.invalid'):
            runner = script('runner')
        grant = dict(id='job', attempt='attempt', allocation=[1], review='study-' + 'a'*32, runs=[
            dict(id='stock:'+rid+':1', part=1, secs=240, map='DM-Rankin',
                 settings=dict(label='stock-'+rid, mode='stock', aim='lie-body', seed=1, tick=90))])
        plan = runner['frozen_set'](grant)
        parts = runner['commands'](plan,self.root)
        runner['review_plan'](plan,parts,reviews)
        env = parts[0][1]
        self.assertEqual(Path(env['OUT']),archive)
        with patch.object(self,'root',archive):
            d = self.write('20261201-010001',rid,hits=2)
        f = archive/'sets/test/status.json'
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps(dict(job='job',attempt='attempt',set_id='test',
            scenario=dict(name=env['NB_SCENARIO'],rev=env['NB_SCENARIO_REV']),
            runs=[dict(dir=str(d),state='done',run='stock:'+rid+':1')])))
        record, = suite.archive_evidence(sd,ordinary,reviews)
        self.assertTrue(record['review'])
        self.assertFalse(record['error'])
        self.assertEqual(suite.published_index(sd,ordinary,reviews),{})
        selection = {'revision':'bad','slots':{'stock:'+rid:suite.contribution(record)}}
        for folder,index in [('published',suite.published_index),('references',suite.reference_index)]:
            path = ordinary/folder/'std1.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(selection))
            with self.assertRaisesRegex(ValueError, 'missing or changed'):
                index(sd,ordinary,reviews)

    def test_verified_revision_is_not_publication(self):
        rid = 'lie-body-jit'
        sd = dict(SUITE, rows=[ROWS[rid]])
        ordinary = self.root/'ordinary'
        reviews = self.root/'netbench-reviews'
        for i, root in enumerate([ordinary, reviews/'job'/'attempt']):
            root.mkdir(parents=True)
            with patch.object(self,'root',root):
                d = self.write('20261201-01000'+str(i),rid,hits=1+i)
            if i:
                f = root/'sets/test/status.json'
                f.parent.mkdir(parents=True)
                f.write_text(json.dumps(dict(job='job',attempt='attempt',review=True,set_id='test',runs=[
                    dict(dir=str(d),state='done',run='stock:'+rid+':1')])))
        records = suite.archive_evidence(sd,ordinary,reviews)
        self.assertEqual(len(records),2)
        selected = {'revision':'accepted','slots':{'stock:'+rid:suite.contribution(records[1])}}
        self.assertEqual(suite.selected_index(sd,ordinary,reviews,selected)['stock',rid][-1]['result']['hits'],2)
        ref = ordinary/'references/std1.json'
        ref.parent.mkdir()
        ref.write_text(json.dumps(selected))
        self.assertEqual(suite.reference_index(sd,ordinary,reviews)['stock',rid][-1]['result']['hits'],2)
        self.assertEqual(suite.published_index(sd,ordinary,reviews)['stock',rid][-1]['result']['hits'],1)
        path = ordinary/'published/std1.json'
        path.parent.mkdir()
        path.write_text(json.dumps(selected))
        self.assertEqual(suite.published_index(sd,ordinary,reviews)['stock',rid][-1]['result']['hits'],2)
        self.assertEqual(suite.selected_runs([ordinary],[rid],'',STOCK,suite=sd)['stock',rid][2]['hits'],2)
        (d/'result.json').write_text('{}')
        with self.assertRaises(ValueError):
            suite.published_index(sd,ordinary,reviews)

    def test_page_without_publication_counts_what_the_admin_counts(self):
        valid, shield, old = 'w-mini-body-jit', 'w-shield-body-jit', 'w-shock-body-jit'
        rows = {rid: ROWS[rid] for rid in (valid, shield, old)}
        sd = dict(SUITE, rows=list(rows.values()))
        lineup = [n for n in suite.canonical_lineup() if n.get('was')]
        self.assertTrue(lineup, 'the lineup should hold a renamed netcode')
        was = lineup[0]['was']
        good = self.write('20261201-010000', valid)
        broken = self.write('20261201-010100', shield)
        (broken/'result.json').write_text(json.dumps(dict(shots=0, hits=0)))
        retired = self.write('20261201-010200', old, label='old-' + old, mode='newnet', pu=was + '.MutUTComp')
        runs = [dict(dir=str(d), state='done', label=d.name[16:], mode=mode, package=package, secs=240,
                     result=json.loads((d/'result.json').read_text()), **{k: rows[rid][k] for k in
                     ('aim', 'netem', 'seed', 'tick', 'move', 'target', 'weapon')})
                for d, rid, mode, package in [(good, valid, 'stock', ''), (broken, shield, 'stock', ''),
                                              (retired, old, 'newnet', was)]]
        f = self.root/'sets/test/status.json'
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps(dict(set_id='test', runs=runs)))
        ordinary = suite.ordinary_index(sd, self.root)
        self.assertEqual(set(ordinary), {('stock', valid), ('stock', shield), (was, old)})
        admin = {(r['netcode'], r['row']) for r in suite.archive_evidence(sd, self.root, self.root/'none') if not r['error']}
        self.assertEqual(admin, {('stock', valid)})
        # the invalid run of a lineup netcode is gone, the retired package's history stays
        self.assertEqual(set(suite.published_index(sd, self.root, self.root/'none')), {('stock', valid), (was, old)})
        # a stale feed row that points at another row's valid directory proves nothing
        runs[1]['dir'] = str(good)
        f.write_text(json.dumps(dict(set_id='test', runs=runs)))
        self.assertNotIn(('stock', shield), suite.published_index(sd, self.root, self.root/'none'))

    def test_replacement_waits_for_all_parts_and_pins_direct_results(self):
        n = dict(key="new", was="old")
        sd = {"rows": [dict(id="a", part="lag"), dict(id="b", part="trust")]}
        run = {"_when": "20261201"}
        idx = {("old", "a"): [run], ("new", "a"): [run]}
        self.assertEqual(suite.part_runs(sd, idx, n, "lag")[1], "previous")
        idx["new", "b"] = [run]
        self.assertEqual(suite.part_runs(sd, idx, n, "lag")[1], "current")
        self.write("20261201-010000", "lie-high-jit", 4, mode="newnet", pu="old")
        self.write("20261202-010000", "lie-high-jit", 8, mode="newnet", pu="new")
        for entry, expected in [(dict(n, display_key="old"), 4), (n, 8)]:
            data = script("showcase-lie")["scan"]([self.root], "", [entry])
            self.assertEqual(data["netcodes"]["new"]["high"]["count"], expected)

    def test_suite_with_a_study_switches_to_its_network_rows_only_when_nothing_shown_needs_the_study(self):
        rows = [dict(id="lag-a", part="lag"), dict(id="w-a", part="weapons"), dict(id="net-body-sym-d1", part="inbound")]
        sd = dict(name="std1", rows=rows, netcodes=None)
        run = lambda when: [dict(_when=when)]
        old, new, plain, fresh = dict(key="old"), dict(key="new", was="gone"), dict(key="plain"), dict(key="fresh")
        lineup = [old, new, plain, fresh]
        idx = {(k, r): run("1") for k in ("old", "gone", "plain") for r in ("lag-a", "w-a")}
        full = lambda key, when="2": idx.update({(key, r["id"]): run(when) for r in rows})
        source = lambda: suite.network_source(sd, idx)
        shown = lambda n, part="lag": suite.part_runs(sd, idx, n, part)[1]
        with patch.object(suite, "canonical_lineup", return_value=lineup), \
                patch.object(suite, "study_keys", return_value={"old", "gone", "plain"}):
            # on the study the Network rows hold nobody back: the page is what it was without them
            self.assertEqual((source(), shown(old), shown(old, "inbound"), shown(new), shown(new, "weapons")),
                             ("study", "current", "current", "previous", "previous"))
            # a package the study never measured is not shown as current, whatever it has: no Network for it yet
            idx[("fresh", "lag-a")] = run("2")
            self.assertEqual(suite.part_runs(sd, idx, fresh, "lag"), (None, ""))
            full("new")
            self.assertEqual((source(), shown(new)), ("study", "previous"))
            # every Network run before the new package's other runs: still the study, never the old package unranked
            del idx[("new", "w-a")]
            idx[("old", "net-body-sym-d1")] = idx[("plain", "net-body-sym-d1")] = run("2")
            self.assertEqual((source(), shown(new)), ("study", "previous"))
            idx[("new", "w-a")] = run("2")
            del idx[("plain", "net-body-sym-d1")]
            self.assertEqual(source(), "study")   # plain still lacks its Network run
            full("plain")
            self.assertEqual((source(), shown(new), shown(fresh)), ("suite", "current", "current"))   # fresh held nothing up
            # a later version does not switch the page back: the version shown meanwhile has every run
            lineup[2] = dict(key="plain", since="3")
            lineup[1] = newer = dict(key="newer", was="new")
            self.assertEqual((source(), shown(newer), shown(lineup[2])), ("suite", "previous", "previous"))
            # one decision for a whole build
            with patch.dict(os.environ, NETBENCH_NETWORK_SOURCE="study"):
                self.assertEqual(source(), "study")
        self.assertEqual(suite.network_source(dict(sd, name="std2"), {}), "suite")   # no study: always its own rows
        self.assertEqual(suite.network_source(dict(name="std1", rows=rows[:1], netcodes=None), {}), "study")

    def test_rebuilt_package_waits_for_all_parts_and_pins_direct_results(self):
        n = dict(key="new", since="20261202")
        sd = {"rows": [dict(id="a", part="lag"), dict(id="b", part="trust")]}
        old, new = {"_when": "20261201-010000"}, {"_when": "20261202-010000"}
        idx = {("new", "a"): [old, new], ("new", "b"): [old]}
        self.assertEqual(suite.part_runs(sd, idx, n, "lag"), ([old], "previous"))
        idx["new", "b"].append(new)
        self.assertEqual(suite.part_runs(sd, idx, n, "lag"), ([new], "current"))
        self.assertEqual(suite.part_runs(sd, idx, dict(n, display_before="20261202"), "trust"), ([old], "previous"))
        self.write("20261201-010000", "lie-high-jit", 4, mode="newnet", pu="new")
        self.write("20261202-010000", "lie-high-jit", 8, mode="newnet", pu="new")
        for entry, expected in [(dict(n, display_before="20261202"), 4), (n, 8)]:
            data = script("showcase-lie")["scan"]([self.root], "", [entry])
            self.assertEqual(data["netcodes"]["new"]["high"]["count"], expected)

    def test_trust_selection_and_coverage(self):
        rid = "lie-high-jit"
        self.write("20261201-010000", rid)
        self.write("20261202-010000", rid, 4)
        for i, bad in enumerate([dict(tick=120), dict(secs=60), dict(seed=2), dict(target="none"),
                                 dict(netem_in="delay 8ms"), dict(target_in="delay 8ms"), dict(weapon="shock"),
                                 dict(pb="TRUNetBench_t22"), dict(move=123), dict(map="DM-Other"),
                                 dict(label="stock-unrelated"), dict(netspeed=5000), dict(fps=40)]):
            self.write(f"20261203-0100{i:02}", rid, 37, **bad)
        scan = script("showcase-lie")["scan"]
        cell = scan([self.root], "", STOCK)["netcodes"]["stock"]["high"]
        self.assertEqual((cell["count"], cell["shots"], cell["attempts"], cell["ver"]), (4, 40, 50, 92))
        self.assertEqual(cell["sources"][0]["stamp"], "20261202-010000")
        idx = suite.index(SUITE, self.root)
        self.assertEqual(suite.pick(idx, STOCK[0], rid)["_when"], "20261202-010000")
        newer = scan([self.root], "", [dict(key="stock", since="20261203")])
        self.assertIn("high", newer["netcodes"]["stock"]["pending"])

    def test_lateral_reversal_is_flagged_without_dropping_data(self):
        d = self.write("20261201-010000", "lie-body-jit")
        res = json.loads((d / "result.json").read_text())
        res["w"]["lie_bins"]["5"]["hits"] = 0
        res["w"]["lie_bins"]["100"]["hits"] = 16
        del res["lie_verified_pct"]
        (d / "result.json").write_text(json.dumps(res))
        cell = script("showcase-lie")["scan"]([self.root], "", STOCK)["netcodes"]["stock"]["body"]
        self.assertIn("50 to 100", cell["warning"])
        self.assertEqual((cell["count"], cell["shots"], cell["ver"]), (16, 156, None))

    def test_std2_body_ack_survives_analysis(self):
        d = self.write("20261219-010000", "lie-body-jit", pb="TRUNetBench_t36", map="DM-NetBench")
        trials = [(g, side) for g in (5, 8, 13, 25, 50, 100) for side in (-1, 1)] * 10
        (d / "client.log").write_text("".join(
            f"ScriptLog: NBSHOT t={i} n={i} ack={i-1} gap={g} side={side} mode=0 lie=body\n"
            for i, (g, side) in enumerate(trials, 1)))
        (d / "server.log").write_text("ScriptLog: NBCFG weapon id=lg mode=0 aimkind=8\n" + "".join(
            f"ScriptLog: NBSSHOT t={i+6} mode=0 n={i}\n" for i in range(1, len(trials)+1)))
        result = wmetrics.extend(d, {})
        self.assertTrue(suite.paired_lie(dict(result, aim_lie="body")))
        log = d / "client.log"
        log.write_text(log.read_text().replace("ack=119 ", "ack=118 "))
        with self.assertRaisesRegex(ValueError, "missing prior shot"):
            wmetrics.extend(d, {})

    def test_body_ack_and_balanced_trials(self):
        client = [dict(gap=str(g), side=side) for side in ("1", "-1") for g in (5, 8, 13, 25, 50, 100)]
        for i, row in enumerate(client):
            row.update(n=str(i+1), ack=str(i))
        server = [dict(n=r["n"]) for r in client]
        self.assertEqual(len(wmetrics.body_pairs(client, server[:-1])), 11)
        for change in (dict(ack="0"), dict(side="1"), dict(gap="9")):
            with self.assertRaises(ValueError):
                wmetrics.body_pairs(client[:-1] + [{**client[-1], **change}], server)
        with self.assertRaises(ValueError):
            wmetrics.body_pairs(client, server[1:])
        rid = "lie-body-jit"
        self.write("20261201-010000", rid, pb="TRUNetBench_t23")
        self.assertFalse(suite.index(SUITE, self.root))
        d = self.write("20261202-010000", rid)
        res = json.loads((d / "result.json").read_text())
        self.assertTrue(suite.paired_lie(res))
        del res["w"]["pairing"]
        self.assertFalse(suite.paired_lie(res))

    def test_weapon_batch_lg_alias_still_requires_standard_seed(self):
        rid = "lie-body-jit"
        self.write("20261201-010000", rid, 4, label="stock-lie-body-lg-s1")
        self.write("20261202-010000", rid, 32, label="stock-lie-body-lg-s2", seed=2)
        self.write("20261203-010000", rid, 35, label="stock-lie-body-lg-s1", seed=2)
        cell = script("showcase-lie")["scan"]([self.root], "", STOCK)["netcodes"]["stock"]["body"]
        self.assertEqual(cell["count"], 4)
        self.assertEqual(len(suite.index(SUITE, self.root)[("stock", rid)]), 1)

    def test_local_test_set_never_replaces_public_run(self):
        rid = "lie-high-jit"
        self.write("20261201-010000", rid)
        local = self.write("20261202-010000", rid, 39)
        status = self.root / "sets/test/status.json"
        status.parent.mkdir(parents=True)
        status.write_text(json.dumps(dict(no_feed=True, runs=[dict(dir=str(local))])))
        cell = script("showcase-lie")["scan"]([self.root], "", STOCK)["netcodes"]["stock"]["high"]
        self.assertEqual(cell["count"], 1)

    def test_no_unpaired_fallback(self):
        d = self.write("20261201-010000", "lie-high-jit")
        (d / "result.json").write_text(json.dumps(dict(aim_lie="high", hits=30, shots=40)))
        self.assertFalse(script("showcase-lie")["scan"]([self.root], "", STOCK)["netcodes"])
        self.assertFalse(suite.index(SUITE, self.root))

    def test_network_profiles(self):
        for name, rid, key in [("ingress", "in-body-asym", "in-body-asym"), ("highping", "lag-body-100-s1", "body100")]:
            self.write("20261201-010000", rid, 45)
            self.write("20261202-010000", rid, 0, target_in="delay 3ms")
            self.write("20261203-010000", rid, 0, seed=2)
            scan = script("showcase-" + name)["scan"]
            self.assertEqual(scan([self.root], "", STOCK)["netcodes"]["stock"][key]["unreg"], 10)
            self.assertFalse(scan([self.root], "", [dict(key="stock", since="20261202")])["netcodes"])

    def test_empty_builders_preserve_previous_artifact_and_fail(self):
        target = self.root / "page.html"
        target.write_text((HERE.parents[1] / "docs/netbench-showcase.html").read_text())
        previous = target.read_bytes()
        for name in ("lie", "highping", "ingress"):
            result = subprocess.run([sys.executable, "-I", HERE / f"showcase-{name}.py",
                                     "--results", self.root, "--html", target], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"No eligible", result.stderr)
            self.assertEqual(target.read_bytes(), previous)

    def test_previous_version_survives_repeated_publication(self):
        lag = script("showcase-lag")
        html = (HERE.parents[1] / "docs/netbench-showcase.html").read_text()
        page = json.loads(lag["RAW_RE"].search(html).group(1))
        renamed = [n for n in suite.load_lineup()
                   if n.get("was") and not any(t[0] == n["key"] for t in page["runs"])
                   and any(t[0] == n["was"] and t[5] == 90 for t in page["runs"])]
        self.assertTrue(renamed, "the checked-in page should hold old-package runs of a renamed netcode")
        k = renamed[0]["key"]
        for _ in range(2):
            raw, _ = lag["build"](html, suite.DEFAULT, self.root)
            self.assertTrue(any(t[0] == k for t in raw["runs"]))
            self.assertTrue(raw["src"][k].get("previous"))
            js = "const RAW = " + json.dumps(raw, separators=(",", ":"), ensure_ascii=False) + ";"
            html = lag["RAW_RE"].sub(lambda m: js, html, count=1)

    def test_comparison_takes_only_real_predecessors_of_shown_current_versions(self):
        v = script("showcase-versions")
        entry = lambda k, **f: dict(key=k, name=k, package=k, slug=k, was=k + "_old", was_version="old " + k, **f)
        lineup = [entry("a"), entry("rebuild", compare=False), entry("waiting"), entry("study"), dict(key="first", name="first"),
                  entry("split", suites={"std1": {"was": "split_other", "was_version": "other"}})]
        src = {k: {"suite": "std1"} for k in ("a", "rebuild", "waiting", "first", "split")}
        src["waiting"]["previous"] = "old waiting"   # the page still shows the old version: nothing to compare with
        src["study"] = {"suite": "older"}
        html = "const RAW = " + json.dumps({"src": src}) + ";"
        with patch.object(suite, "load_lineup", lambda: lineup):
            got = v["predecessors"](html, {"name": "std1"})
        self.assertEqual([(n["current"], n["key"], n["version"]) for n in got],
                         [("a", "a_old", "old a"), ("split", "split_other", "other")])
        self.assertFalse(any("was" in n or "suites" in n for n in got))

    def test_comparison_block_is_rebuilt_without_leftovers_and_restores_the_builders(self):
        # no archive: the block holds nothing, whatever the page code or an older page had in it
        v = script("showcase-versions")
        page = HERE.parents[1] / "docs/netbench-showcase.html"
        self.assertEqual(len(v["BLOCK_RE"].findall(page.read_text())), 1)
        before = suite.load_lineup, suite.load_suite, suite.published_index
        html = page.read_text()
        raw = json.loads(v["RAW_RE"].search(html).group(1))
        raw["src"] = {n["key"]: {"suite": "std1"} for n in suite.load_lineup()}
        html = v["RAW_RE"].sub(lambda _: "const RAW = " + json.dumps(raw) + ";", html, count=1)
        self.assertTrue(v["predecessors"](html, suite.load_suite("std1")))
        self.assertEqual(v["build"](html, "std1", self.root), {"suite": "std1", "netcodes": {}})
        self.assertEqual(before, (suite.load_lineup, suite.load_suite, suite.published_index))
    def test_outdated_mark_comes_from_ut_admin(self):
        f = self.root / "meta.json"
        for mark, want in (("new settings", "new settings"), (True, True), ("", None)):
            f.write_text(json.dumps({"stock": {"outdated": mark}}))
            with patch.dict(os.environ, NETCODE_META_FILE=str(f)):
                self.assertEqual({n["key"]: n["outdated"] for n in suite.load_lineup() if "outdated" in n}, {"stock": want} if want else {})

    def test_page_coverage_adds_up_to_the_suite(self):
        # the page shows the high-ping rows under Network and the rest of lag under Hitreg: both come from the suite's own
        # counts, so the four parts add up to what suite.py status and ut-admin show
        lag = script("showcase-lag")
        for name in ("std1", "std2"):
            s = suite.load_suite(name)
            rows = [r["id"] for r in s["rows"] if r["part"] == "lag"]
            self.assertEqual(lag["highping_cov"](s, {"lag": {"missing": []}}), {"done": 8, "total": 8})
            self.assertEqual(lag["highping_cov"](s, {"lag": {"missing": ["lag-body-100-s1", rows[0]]}}), {"done": 7, "total": 8})
        html = (HERE.parents[1] / "docs/netbench-showcase.html").read_text()
        raw, _ = lag["build"](html, suite.DEFAULT, self.root)
        for n in raw["netcodes"]:
            self.assertLessEqual(n["cov"]["highping"]["done"], n["cov"]["lag"]["done"])
            self.assertEqual(n["cov"]["highping"]["total"], 8)

    def test_lg_secondary_arc(self):
        (self.root / "client.log").write_text("NBSHOT t=1 n=1 mode=0 miss=1 p=0 gap=10\n")
        for damage, expected in [(35, 0), (70, 1)]:
            (self.root / "server.log").write_text("NBSSHOT t=2 n=1 mode=0\n"
                                                  f"NBDMG t=2 who=t by=1 dmg={damage} odmg={damage}\n")
            self.assertEqual(wmetrics.miss_gap_shots(self.root)[0][0]["ghost"], expected)

    def test_network_conditions_keep_distribution_and_target_ingress(self):
        condition = script("ghost-curve")["condition"]
        conditions = {condition(dict(netem="delay 25ms 8ms distribution " + dist, target="none", target_in=ingress))
                      for dist in ("normal", "pareto") for ingress in ("", "delay 30ms")}
        self.assertEqual(len(conditions), 4)


class Scores(unittest.TestCase):
    def test_stock_trust_references(self):
        spec = scoring.load()
        control = {}
        for test, rule in spec["metrics"]["trust"]["tests"].items():
            ref = rule["stock_reference"]
            self.assertEqual(ref["seed"], ROWS[f"lie-{test}-jit"]["seed"])
            rate = round(100 * ref["count"] / ref["shots"], 1)
            self.assertEqual(rule["stock_rate"], rate)
            control[test] = dict(rate=rate, shots=ref["shots"])
        self.assertEqual(scoring.trust(control, spec)["points"], 100)
        control["high"]["rate"] += 1
        self.assertLess(scoring.trust(control, spec)["points"], 100)

    def test_ranking_columns_follow_preset(self):
        spec = scoring.load()
        ranks = {k: [] for k in spec["presets"]}
        lines = EXPORT["score_md"](spec, {}, ranks, str, {})
        headers = [line.splitlines()[0] for line in lines if line.startswith("| Tier |")]
        self.assertEqual(len(headers), len(ranks))
        for header, preset in zip(headers, spec["presets"].values()):
            for metric, weight in preset["weights"].items():
                self.assertEqual(spec["metrics"][metric]["label"] in header, weight > 0)

    def test_shot_gate_and_study_isolation(self):
        spec = scoring.load()
        head = dict(netcode="stock", aim="head", netem="", target="none", move=0, tick=90,
                    shots=15, head_shots=15, unreg_pct=20, head_lost_pct=60)
        manifest = [["head", "", 0, "none", 90, 1]]
        study = dict(head, tick=120, unreg_pct=100, head_lost_pct=100)
        partial = dict(head, netcode="partial", head_lost_pct=None)
        for runs in ([head], [head, study], [head, study, partial]):
            _, pool = EXPORT["lag_overview"](runs, {}, spec, manifest)
            stat = pool["dmg"]["stats"]["stock"]
            self.assertEqual((stat["n"], stat["v"]), (15, 40))
            self.assertIsNone(scoring.lag_metric(stat, "dmg", spec))
            self.assertNotIn("partial", pool["dmg"]["stats"])

    def test_missing_repeat_is_incomplete(self):
        body = dict(netcode="A", aim="body", netem="", target="none", move=0, tick=90,
                    shots=100, head_shots=0, unreg_pct=10)
        _, pool = EXPORT["lag_overview"]([body, body, dict(body, netcode="B")], {}, scoring.load(),
                                        [["body", "", 0, "none", 90, 2]])
        self.assertEqual(list(pool["dmg"]["stats"]), ["A"])


if __name__ == "__main__":
    unittest.main()

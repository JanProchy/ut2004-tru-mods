import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import network_study
import suite
import tus_study

from study_export import curated


class Export(unittest.TestCase):
    def test_legacy_study_preserves_source_keys_after_aggregation(self):
        from unittest.mock import patch
        base, variant = 'UTCompv20__nn', 'UTCompv20__fleet'
        sd = dict(name='synthetic', short='', title='', why='Fleet', secs=60, rows=[dict(id='one', part='lag')])
        with patch.object(suite, 'suite_names', return_value=['synthetic']), patch.object(suite, 'load_suite', return_value=sd), \
                patch.object(suite, 'published_index', return_value={}):
            study, = suite.studies([dict(key=base), dict(key=variant, base=base)])
        self.assertEqual(study['netcodes'][base]['total'], 2)
        self.assertEqual(set(study['requires']), {base, variant})

    def test_telemetry_tracks_only_the_measured_source(self):
        from runpy import run_path
        from unittest.mock import patch
        build = run_path(str(Path(__file__).with_name('showcase-lag.py')))['build']
        page = 'const RAW = {"runs":[],"netems":[],"targets":[],"telV7":{"FIX":999},"v7Runs":10};'
        run = dict(aim='body', set_id='fixture', _when='20261101', result=dict(tel=dict(FIX=2)))
        lineup = [dict(key='synthetic', slug='trunet-test', name='Synthetic')]
        self.enterContext(patch.object(suite, 'load_lineup', return_value=lineup))
        self.enterContext(patch.object(suite, 'load_suite', return_value=dict(name='test', rows=[], secs=20)))
        self.enterContext(patch.object(suite, 'published_index', return_value={}))
        self.enterContext(patch.object(suite, 'part_runs', side_effect=[([run], 'current'), (None, '')]))
        raw, _ = build(page, 'test', Path('.'))
        self.assertEqual((raw['v7Source'], raw['v7Runs'], raw['telV7']['FIX']), ('synthetic', 1, 2))
        old, _ = build(page, 'test', Path('.'))
        self.assertFalse({'v7Source','telV7','v7Runs'} & old.keys())

    def test_only_selected_suites(self):
        self.assertEqual(curated([{'name': 'std1'}, {'name': 'v20-fleet'}], {'v20-fleet'}),
                         [{'name': 'v20-fleet'}])

    def test_offline_ledger_uses_frozen_plan_and_preserves_exclusions(self):
        from study_export import ledger_export
        for name, design in [('network', network_study.design), ('tus-original', tus_study.design)]:
            with self.subTest(name=name):
                root = Path(self.enterContext(TemporaryDirectory(dir='.')))
                report = root / f'netbench-{name}-2026-12-15.md'
                report.write_text('# Study\nLimits')
                plan = list(design())[:8]
                ledger = []
                for target in plan[:-1]:
                    row = {k: target[k] for k in ('label', 'slug', 'wave', 'bench_instance', 'aim', 'draw', 'network', 'move')}
                    ledger.append(dict(row, run='20261215-010101-' + row['label'], review='', build='TRUNetBench_cal7',
                                       game_seed=target['seed'], shots=100, hits=80, head_hits=10, any_damage_events=81,
                                       below_cutoff_records=1, missed=20, body_hits=70, registered_pct=80,
                                       fps=250, tick=90, total_resets=0, still_pct=5, longest_still_s=0.3,
                                       median_speed=420, max_depth_uu=30, resets=0, probe=3, period=2,
                                       shooter_total_resets=0, shooter_hidden_s=0, shooter_radius_uu=300,
                                       shooter_median_speed=400, shooter_still_pct=5, shooter_longest_still_s=0.2,
                                       shooter_moving_events=100))
                ledger[1]['build'] = 'TRUNetBench_cal6'
                ledger[2]['hits'] = 120
                ledger[3]['below_cutoff_records'] = 0
                ledger[4].update(run='', review='missing')
                ledger[5]['slug'] = 'mismatch'
                ledger.append(dict(ledger[6], run='20261215-010102-' + ledger[6]['label']))
                for kind, rows in [('plan', plan), ('ledger', ledger), ('cells', [{'shots': 123}])]:
                    with (root / f'netbench-{name}-{kind}-2026-12-15.csv').open('w') as stream:
                        writer = csv.DictWriter(stream, fieldnames=rows[0])
                        writer.writeheader()
                        writer.writerows(rows)
                first = ledger_export(name, root)
                self.assertEqual(first, ledger_export(name, root))
                doc = first['payload']
                self.assertEqual(doc['slots'], [r['label'] for r in plan])
                self.assertEqual([e['valid'] for e in doc['evidence']], [True] + [False] * 7)
                identities = {e['record'] for e in doc['evidence']}
                self.assertNotIn('', identities)
                self.assertEqual(len(identities), 8)
                self.assertEqual(doc['analysis']['cells'][0]['shots'], '123')
                self.assertEqual(doc['report'], report.read_text())
                self.assertIn(report.name, doc['provenance'])
                report.write_text('# Study\nRevision')
                self.assertNotEqual(first['revision'], ledger_export(name, root)['revision'])

    def test_suite_export_keeps_coverage_and_paired_120hz_analysis(self):
        from study_export import suite_exports
        docs = Path(self.enterContext(TemporaryDirectory(dir='.')))
        (docs / 'netbench-120hz-2026-12-14.md').write_text('# Pilot')
        (docs / 'netbench-120hz-2026-12-14.csv').write_text('key,scenario,nominal_hz,set_id\nx,a,90,set1\nx,a,120,set2\n')
        root = docs / 'results'
        status = root / 'sets' / 'example'
        status.mkdir(parents=True)
        sd = suite.load_suite('v20-fleet')
        variant = suite.suite_lineup(sd, suite.canonical_lineup())[0]
        runs = []
        for i, row in enumerate(sd['rows'][:3]):
            directory = root / f'20261215-01020{i}-fleet'
            run = dict(row, label='fleet-' + row['id'], mode='newnet', package=variant['key'],
                       state='done', dir=str(directory), secs=240, result={'shots': 123, 'hits': 90})
            runs.append(run)
            if i:
                directory.mkdir()
                info = dict(run, pb='TRUNetBench_t36', pu=variant['package'], fps=120, netspeed=25000, map=sd['map'])
                (directory / 'run.txt').write_text(' '.join(f'{k}={v}' for k, v in info.items() if k != 'result'))
                (directory / 'result.json').write_text(json.dumps(run['result']))
        runs[2]['result']['hits'] = 91
        (status / 'status.json').write_text(json.dumps(dict(set_id='s', runs=runs)))
        tick, fleet = [entry['payload'] for entry in suite_exports(root, docs)]
        self.assertEqual(len(tick['analysis']['pairs']), 2)
        # the run without raw evidence is not done: the page and ut-admin count the same runs
        self.assertEqual(fleet['coverage']['done'], 2)
        self.assertEqual([row['valid'] for row in fleet['evidence']], [False, True, False])
        self.assertIn('raw', fleet['evidence'][0]['error'])
        self.assertTrue(fleet['evidence'][1]['archive']['raw'])
        self.assertIn('Shock', fleet['limitations'])


class PublicationFeed(unittest.TestCase):
    def test_visibility_and_withdrawal_travel_together_without_stale_fallback(self):
        from io import BytesIO
        from unittest.mock import patch
        import publication_feed

        root = Path(self.enterContext(TemporaryDirectory(dir='.')))
        old, private, feed, token = [root / f for f in ('prior', 'private', 'feed', 'token')]
        token.write_text('fixture')
        old.write_text('prior-key')
        self.enterContext(patch.dict('os.environ', UT_ADMIN_URL='https://fixture.invalid', RUNNER_TOKEN_FILE=str(token)))
        snapshots = [{'slug': 'study-example', 'approved': True}]
        fetch = self.enterContext(patch('urllib.request.urlopen', side_effect=[
            BytesIO(json.dumps(dict(private=['restricted'], studies=snapshots)).encode()),
            BytesIO(b'{"private":[],"studies":[]}'), OSError('offline')]))
        publication_feed.stage(old, private, feed)
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, 'https://fixture.invalid/api/runner/visibility')
        self.assertEqual(request.headers['Authorization'], 'Bearer fixture')
        self.assertEqual(private.read_text().strip(), 'restricted')
        self.assertEqual(json.loads(feed.read_text()), snapshots)
        publication_feed.stage(old, private, feed)
        self.assertEqual(json.loads(feed.read_text()), [])
        feed.write_text(json.dumps(snapshots))
        with self.assertRaises(ValueError):
            publication_feed.stage(old, private, feed)
        self.assertEqual(json.loads(feed.read_text()), snapshots)
        self.assertEqual(private.read_text(), '\n')
        self.assertEqual(old.read_text(), 'prior-key')

    def test_unknown_visibility_aborts_without_overwriting_inputs(self):
        from io import BytesIO
        from unittest.mock import patch
        import publication_feed

        root = Path(self.enterContext(TemporaryDirectory(dir='.')))
        old, private, feed, token = [root / f for f in ('prior', 'private', 'feed', 'token')]
        token.write_text('fixture')
        self.enterContext(patch.dict('os.environ', UT_ADMIN_URL='https://fixture.invalid', RUNNER_TOKEN_FILE=str(token)))
        for response in [OSError('offline'), BytesIO(b'{}'), BytesIO(b'{"private":[""]}'),
                         BytesIO(b'{"private":["a,b"]}'), BytesIO(b'{"private":[],"studies":{}}')]:
            with self.subTest(response=response), patch('urllib.request.urlopen', side_effect=[response]):
                with self.assertRaises(ValueError):
                    publication_feed.stage(old, private, feed)
                self.assertFalse(private.exists())
                self.assertFalse(feed.exists())
        for invalid in ('', '\n', 'x,,y', 'x\ny', 'x y'):
            old.write_text(invalid)
            with patch('urllib.request.urlopen', side_effect=OSError('offline')), self.assertRaises(ValueError):
                publication_feed.stage(old, private, feed)

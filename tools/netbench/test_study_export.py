import unittest

from study_export import curated


class Export(unittest.TestCase):
    def test_only_selected_suites(self):
        self.assertEqual(curated([{'name': 'std1'}, {'name': 'v20-fleet'}], {'v20-fleet'}),
                         [{'name': 'v20-fleet'}])

    def test_offline_ledger_uses_frozen_plan_and_preserves_exclusions(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from study_export import ledger_export
        root = Path(self.enterContext(TemporaryDirectory(dir='.')))
        (root / 'netbench-network-plan-2026-12-15.csv').write_text('label,slug,seed\na,x,1\nb,x,2\nc,x,3\nd,x,4\n')
        (root / 'netbench-network-ledger-2026-12-15.csv').write_text(
            'label,slug,game_seed,run,review\na,x,1,r1,\nb,x,2,r2,bad\nc,y,3,r3,\ne,y,5,r4,\n')
        report = root / 'netbench-network-2026-12-15.md'
        report.write_text('# Network\nLimits')
        (root / 'netbench-network-cells-2026-12-15.csv').write_text('netcode,shots\nx,123\n')
        first = ledger_export('network', root)
        self.assertEqual(first, ledger_export('network', root))
        doc = first['payload']
        self.assertEqual(doc['slots'], list('abcd'))
        self.assertEqual([e['valid'] for e in doc['evidence']], [True, False, False, False])
        self.assertEqual(doc['analysis']['cells'][0]['shots'], '123')
        self.assertEqual(doc['report'], report.read_text())
        self.assertIn(report.name, doc['provenance'])
        report.write_text('# Network\nRevision')
        self.assertNotEqual(first['revision'], ledger_export('network', root)['revision'])

    def test_suite_export_keeps_coverage_and_paired_120hz_analysis(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        import suite
        from study_export import suite_exports
        root = Path(self.enterContext(TemporaryDirectory(dir='.')))
        (root / 'netbench-120hz-2026-12-14.md').write_text('# Pilot')
        (root / 'netbench-120hz-2026-12-14.csv').write_text('key,scenario,nominal_hz,set_id\nx,a,90,set1\nx,a,120,set2\n')
        lineup = [dict(key='x')]
        suites = [dict(name=n, title=n, short='', why='Divergent control', secs=240,
                       rows=[dict(id='a', part='lag')]) for n in ('std1-120', 'v20-fleet', 'std2')]
        self.enterContext(patch.object(suite, 'suite_names', return_value=[s['name'] for s in suites]))
        self.enterContext(patch.object(suite, 'load_suite', side_effect=lambda n: next((s for s in suites if s['name'] == n), {})))
        self.enterContext(patch.object(suite, 'canonical_lineup', return_value=lineup))
        self.enterContext(patch.object(suite, 'published_index', return_value={('x','a'): [dict(
            _when='20261215-010203', set_id='set', dir='archive/d1', result={'shots': 123})]}))
        tick, fleet = [entry['payload'] for entry in suite_exports(root, root)]
        self.assertEqual(len(tick['analysis']['pairs']), 2)
        self.assertEqual(fleet['evidence'][0]['record'], 'd1')
        self.assertEqual(fleet['slots'], ['v20-fleet:x:a:1'])
        self.assertEqual(fleet['coverage']['done'], 1)
        self.assertIn('Divergent control', fleet['limitations'])

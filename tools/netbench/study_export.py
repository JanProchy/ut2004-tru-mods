"""Read curated, offline NetBench archives and print import requests. Never sync."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import suite
import tick_study


LEDGERS = {
    'repeatability': ('2026-12-14', 'repeatability.py', 'Two connections per condition on one host and map.'),
    'wide': ('2026-12-15', 'wide.py', 'One map and seed pair; two network draws per condition.'),
    'focus': ('2026-12-15', 'focus.py', 'Follow-up restricted to two wide-study exceptions.'),
    'network': ('2026-12-15', 'network_results.py', 'Four connections per cell, fixed 90 Hz workload.'),
    'tus-original': ('2026-12-15', 'tus_study.py', '90 Hz bench, not the main server tick rate.'),
}


def curated(rows, names):
    return [r for r in rows if r['name'] in names]


def envelope(name, payload):
    canonical = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()
    return dict(source='netbench:' + name, revision=hashlib.sha256(canonical).hexdigest(), payload=payload)


def read(root, name, provenance):
    data = (root / name).read_bytes()
    provenance[name] = hashlib.sha256(data).hexdigest()
    return data.decode('utf-8-sig')


def ledger_export(name, docs):
    date, script, limitations = LEDGERS[name]
    provenance = {}
    report = read(docs, f'netbench-{name}-{date}.md', provenance)

    def rows(kind):
        data = read(docs, f'netbench-{name}-{kind}-{date}.csv', provenance)
        return list(csv.DictReader(io.StringIO(data)))

    plan = rows('plan')
    expected = {row['label']: row for row in plan}
    if not expected or len(expected) != len(plan):
        raise ValueError('empty or ambiguous plan')
    evidence = []
    for row in rows('ledger'):
        slot = row['label']
        target = expected.get(slot)
        valid = bool(target and row['run'] and not row['review'].strip())
        if valid:
            for field in ('wave', 'bench_instance', 'aim', 'draw', 'move', 'slug', 'network', 'pu', 'seed'):
                key = 'game_seed' if field == 'seed' else field
                if field in target and key in row and target[field] != row[key]:
                    valid = False
        evidence.append(dict(slot=slot, record=row['run'], valid=valid, data=row))
    analysis = dict(script=script)
    for kind in ('cells', 'pairs', 'summary'):
        if (docs / f'netbench-{name}-{kind}-{date}.csv').is_file():
            analysis[kind] = rows(kind)
    payload = dict(title=report.splitlines()[0].lstrip('# '), methodology=plan, report=report,
                   limitations=limitations, analysis=analysis, slots=list(expected),
                   evidence=evidence, provenance=provenance, published=date if name == 'network' else None,
                   coverage=dict(done=len({e['slot'] for e in evidence if e['valid']}), total=len(plan)))
    return envelope(name, payload)


def suite_exports(results, docs):
    lineup = suite.canonical_lineup()
    for coverage in curated(suite.studies(lineup, results), {'std1-120', 'v20-fleet'}):
        name = coverage['name']
        sd = suite.load_suite(name)
        variants = suite.suite_lineup(sd, lineup)
        idx = suite.published_index(sd, results)
        slots, evidence = [], []
        for variant in variants:
            for row in sd['rows']:
                slot = f"{name}:{variant['key']}:{row['id']}:1"
                slots.append(slot)
                run = suite.pick(idx, variant, row['id'])
                if run and run.get('dir'):
                    evidence.append(dict(slot=slot, record=Path(run['dir']).name, valid=True,
                                         set_id=run.get('set_id'), stamp=run['_when'], data=run['result'],
                                         bench=run.get('bench') or run.get('pb')))
        provenance = {'suite': name, 'selection': 'suite.published_index'}
        payload = dict(title=coverage['title'], methodology=dict(sd, lineup=variants), coverage=coverage,
                       limitations=sd['why'], slots=slots, evidence=evidence, provenance=provenance,
                       published='legacy:' + name, analysis=dict(script='reruns.py'))
        if name == 'std1-120':
            rows = {r['id']: r for r in sd['rows'] if r['part'] == 'lag'}
            base = suite.published_index(suite.load_suite('std1'), results)
            paired = {n['key']: tick_study.compare(rows, base, idx, n) for n in variants}
            pilot = read(docs, 'netbench-120hz-2026-12-14.csv', provenance)
            payload.update(report=read(docs, 'netbench-120hz-2026-12-14.md', provenance),
                           analysis=dict(script='tick_study.py', paired=paired,
                                         pairs=list(csv.DictReader(io.StringIO(pilot)))))
        yield envelope(name, payload)


def main():
    parser = argparse.ArgumentParser(description='Emit one import preview JSON per study from offline snapshots.')
    parser.add_argument('--docs', type=Path, required=True, help='server repository docs directory')
    parser.add_argument('--results', type=Path, help='offline results copy; omit for ledger-only export')
    args = parser.parse_args()
    if args.results and not args.results.is_dir():
        parser.error('missing offline results directory')
    for name in LEDGERS:
        print(json.dumps(ledger_export(name, args.docs), allow_nan=False))
    if args.results:
        for request in suite_exports(args.results, args.docs):
            print(json.dumps(request, allow_nan=False))


if __name__ == '__main__':
    main()

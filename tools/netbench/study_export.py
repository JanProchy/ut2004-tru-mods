"""Read curated, offline NetBench archives and print import requests. Never sync."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import calibration
import network_study
import suite
import tus_study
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


def ledger_error(name, row, target, pinned):
    if not target:
        return 'unplanned label'
    if not row.get('run') or row.get('review') != '':
        return row.get('review') or 'missing run or review'
    if pinned and target != pinned.get(row['label']):
        return 'different from original design'
    fields = ['wave', 'bench_instance', 'draw', 'move', 'seed']
    fields += ['pu'] if name == 'repeatability' else ['aim', 'slug']
    if name not in ('repeatability', 'focus'):
        fields.append('network')
    for field in fields:
        key = 'game_seed' if field == 'seed' else field
        if field not in target or target[field] != row.get(key):
            return f'mismatched {field}'
    try:
        shots, hits = int(row['shots']), int(row['hits'])
        if shots <= 0 or not 0 <= hits <= shots or float(row['registered_pct']) != round(100 * hits / shots, 3):
            return 'inconsistent hit counts'
        if name == 'repeatability':
            if row['build'] != 'TRUNetBench_cal6':
                return 'unexpected build'
        else:
            # The original TUS validator accepts a plan subset and enforces the same cal7
            # count bounds as network_results.observations, even for partial archives.
            tus_study.cells_of([row], [dict(target, draw=int(target['draw']))])
            if int(row['body_hits']) != hits - int(row['head_hits']) or int(row['missed']) != shots - hits:
                return 'inconsistent damage counts'
        if (not 245 <= float(row['fps']) <= 255 or not 88 <= float(row['tick']) <= 92
                or int(row['total_resets']) or row['probe'] != '3' or row['period'] != '2'):
            return 'rate, resets or calibration mismatch'
        values = dict(row)
        for field in ('resets', 'still_pct', 'longest_still_s', 'median_speed', 'max_depth_uu', 'probe',
                      'period', 'shooter_total_resets', 'shooter_hidden_s', 'shooter_radius_uu', 'shots',
                      'shooter_median_speed', 'shooter_still_pct', 'shooter_longest_still_s', 'shooter_moving_events'):
            values[field] = float(row[field])
        timing = bool(row.get('wait_max_ms'))
        if timing:
            for field in ('wait_max_ms', 'wait_shift_ms'):
                values[field] = float(row[field])
        return calibration.review(values, receipt_timing=timing) or None
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        return f'invalid ledger data: {exc}'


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
    design = {'network': network_study.design, 'tus-original': tus_study.design}.get(name)
    pinned = {p['label']: {k: str(v) for k, v in p.items()} for p in design()} if design else {}
    ledger = rows('ledger')
    labels = Counter(row['label'] for row in ledger)
    runs = Counter(row.get('run') for row in ledger)
    evidence = []
    for line, row in enumerate(ledger, 2):
        slot = row['label']
        if labels[slot] > 1 or (row.get('run') and runs[row['run']] > 1):
            error = 'ambiguous label or run'
        else:
            error = ledger_error(name, row, expected.get(slot), pinned)
        evidence.append(dict(slot=slot, record=f'{name}:ledger:{line}', valid=not error, error=error, data=row))
    analysis = dict(script=script)
    for kind in ('cells', 'pairs', 'summary'):
        if (docs / f'netbench-{name}-{kind}-{date}.csv').is_file():
            analysis[kind] = rows(kind)
    payload = dict(title=report.splitlines()[0].lstrip('# '), methodology=plan, report=report,
                   limitations=limitations, analysis=analysis, slots=list(expected),
                   evidence=evidence, provenance=provenance, published=date if name == 'network' else None,
                   coverage=dict(done=len({e['slot'] for e in evidence if e['valid']}), total=len(plan)))
    return envelope(name, payload)


def archive_index(sd, results):
    manifest = results / 'published' / (sd['name'] + '.json')
    selection = json.loads(manifest.read_text())['slots'] if manifest.exists() else None
    records = defaultdict(list)
    for record in suite.archive_evidence(sd, results, results.parent / 'netbench-reviews'):
        key = record['netcode'], record['row']
        if selection is not None:
            if selection.get(':'.join(key)) != suite.contribution(record):
                continue
        elif record['review']:
            continue
        records[key].append(record)
    return records


def selected_evidence(slot, run, records):
    directory = Path(run.get('dir') or '').name
    matches = [r for r in records if r['directory'] == directory]
    raw = matches[0] if len(matches) == 1 else None
    if not raw:
        error = 'missing or ambiguous raw archive record'
    elif raw['error']:
        error = raw['error']
    elif (raw['result'] != run['result'] or raw['stamp'] != run['_when']
          or (run.get('set_id') and raw['set_id'] != run['set_id'])):
        error = 'raw archive disagrees with selected evidence'
    else:
        error = None
    return dict(slot=slot, record=slot + ':' + directory, valid=not error, error=error,
                set_id=run.get('set_id'), stamp=run['_when'], data=run['result'], archive=raw,
                bench=raw['bench'] if raw else run.get('bench') or run.get('pb'))


def suite_exports(results, docs):
    lineup = suite.canonical_lineup()
    for coverage in curated(suite.studies(lineup, results), {'std1-120', 'v20-fleet'}):
        name = coverage['name']
        sd = suite.load_suite(name)
        variants = suite.suite_lineup(sd, lineup)
        idx = suite.published_index(sd, results)
        archive = archive_index(sd, results)
        slots, evidence, validated = [], [], {}
        for variant in variants:
            for row in sd['rows']:
                slot = f"{name}:{variant['key']}:{row['id']}:1"
                slots.append(slot)
                run = suite.pick(idx, variant, row['id'])
                key = variant['key'], row['id']
                if run:
                    item = selected_evidence(slot, run, archive[key])
                    evidence.append(item)
                    if item['valid']:
                        validated[key] = [run]
                else:
                    for record in archive[key]:
                        if record['error'] and record['stamp'] >= variant.get('since', ''):
                            evidence.append(dict(slot=slot, record=slot + ':' + suite.contribution(record),
                                                 valid=False, error=record['error'], archive=record, data=record['result']))
        provenance = {'suite': name, 'selection': 'suite.published_index'}
        payload = dict(title=coverage['title'], methodology=dict(sd, lineup=variants), coverage=coverage,
                       limitations=sd['why'], slots=slots, evidence=evidence, provenance=provenance,
                       published='legacy:' + name, analysis=dict(script='reruns.py'))
        if name == 'std1-120':
            rows = {r['id']: r for r in sd['rows'] if r['part'] == 'lag'}
            standard = suite.load_suite('std1')
            base = suite.published_index(standard, results)
            raw90 = archive_index(standard, results)
            validated90 = {}
            for n in variants:
                for rid in rows:
                    key = n['key'], rid
                    run = suite.pick(base, n, rid)
                    if run and selected_evidence(rid, run, raw90[key])['valid']:
                        validated90[key] = [run]
            paired = {n['key']: tick_study.compare(rows, validated90, validated, n) for n in variants}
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

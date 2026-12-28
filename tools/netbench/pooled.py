#!/usr/bin/env python3
"""Pooled analysis of every NetBench t16 run (night 22./23. 10., morning, equalize set): per netcode x scenario
rates, paired comparisons, TRUNET reasons for unregs (md, victim physics) and for lost headshots (hd)."""
import collections, glob, json, math, os, re, sys

ROOT = os.path.expanduser('~/netbench-results')
NAME = {'TRUUTComp_t23': 'WSUTComp+', 'TRUUTComp_t28': 'TRUnet v4', 'TRUUTComp_t29': 'TRUnet v5', 'TRUUTComp_t34': 'TRUnet v6', 'TRUUTComp_t35': 'TRUnet v7', 'TRUUTComp_t53': 'TRUnet v8', 'TRUUTComp_t55': 'TRUnet v9', 'TRUUTComp_t56': 'TRUnet v10',
        'TRUUTComp_t30': 'TUS Legacy (1.75 * DT)', 'TRUUTComp_t31': 'TUS Legacy (1.75 * DT) + search', 'TRUUTComp_t32': 'TUS Clamp Mode', 'TRUUTComp_t33': 'TUS Clamp Mode + search', 'TRUUTComp_t91': 'TUS Clamp Mode Ultra', 'TRUUTComp_t92': 'TUS Softmax Buffer',
        'MiA_NewNetv4.NewNetMut': 'MiA NewNet (old v4)', 'MiA_NewNet_3e594e7.NewNetMut': 'MiA NewNet (old 3SPN)', 'HexedNET.MutHexedNET__mia1228': 'MiAHexedNET', 'HexedNET.MutHexedNET__mia': 'MiAHexedNET v3 (old)', 'MiAHexedNET.MutHexedNET': 'MiAHexedNET 97f5a435 (old)', 'WSUTComp_V35': 'WSUTComp', 'WSUTComp_V34': 'WSUTComp V34 (old)', 'WSUTComp_V30': 'WSUTComp V30 (old)',
        'HexedNETv10.MutHexedNET': 'HexedNET', 'HexedNETv10rc1.MutHexedNET': 'HexedNET v10rc1 (old)', 'NetcodePlus_WS34.MutNetcodePlus': 'NetcodePlus', 'UTCompv18b': 'UTComp 1.8b'}


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * max(0, c - h), 100 * min(1, c + h))


def kv(line):
    return dict(re.findall(r'(\w+)=(\S+)', line))


# only the runs of the night, morning and later sets (set ids >= 20261022-2349); SINCE=<set id> narrows it,
# e.g. SINCE=20261023-1121 = the TRUnet v7 validation set alone (all four netcodes measured at the same time)
SINCE = os.environ.get('SINCE', '20261022-2349')
DIRS = set()
for f in glob.glob(ROOT + '/sets/*/status.json'):
    if os.path.basename(os.path.dirname(f)) >= SINCE:
        DIRS |= {r.get('dir') for r in json.load(open(f))['runs'] if r.get('dir')}
runs = []
for d in sorted(DIRS):
    try:
        txt = open(d + '/run.txt').read()
        res = json.load(open(d + '/result.json'))
    except OSError:
        continue
    info = kv(txt.replace('\n', ' '))
    if info.get('pb') != 'TRUNetBench_t16' or int(info.get('secs', 0)) < 540:
        continue
    if 'smoke' in info.get('label', ''):
        continue
    netem = re.search(r'netem=(.*?) seed=', txt).group(1).strip()
    target = re.search(r'target=(.*?) bench_instance', txt)
    target = target.group(1).strip() if target else 'bot'
    pkg = info.get('pu', '')
    if info.get('mode') == 'stock':
        nc = 'Stock'
    elif 'Hexed' in pkg or 'hexed' in info.get('label', ''):
        nc = 'HexedNET'
    else:
        nc = NAME.get(pkg, pkg)
    if nc in ('TRUUTComp_t22', 'TRUUTComp_t24', 'TRUUTComp_t27'):
        continue
    net = 'none' if not netem else 'bad' if 'pareto' in netem else 'jitter'
    scen = f"{info['aim']} · {net} · {'moving' if info.get('move') else 'still'} · {'bot' if target in ('', 'bot') else 'player'} · {info.get('tick', 90)} Hz"
    shots = [kv(l) for l in open(d + '/server.log', errors='replace') if 'TRUNET shot' in l]
    runs.append({'dir': d, 'nc': nc, 'scen': scen, 'aim': info['aim'], 'res': res, 'tel': shots})

print(f'{len(runs)} runs\n')

# ---------------------------------------------------------------- pooled per netcode x scenario
agg = collections.defaultdict(lambda: [0, 0, 0, 0, 0])  # runs, shots, unreg, head shots, head lost
for r in runs:
    s = r['res']
    a = agg[(r['scen'], r['nc'])]
    a[0] += 1
    a[1] += s['shots']
    a[2] += round(s['shots'] * s['unreg_pct'] / 100) if s.get('unreg_pct') is not None else 0
    if r['aim'] == 'head' and s.get('head_shots'):
        a[3] += s['head_shots']
        a[4] += round(s['head_shots'] * s['head_lost_pct'] / 100)

scens = sorted({k[0] for k in agg})
ncs = sorted({k[1] for k in agg})
for metric in ('unreg', 'head'):
    print(f'== {metric} (pooled, % [95 % CI], runs)')
    for sc in scens:
        if metric == 'head' and not sc.startswith('head'):
            continue
        print(' ', sc)
        rows = []
        for nc in ncs:
            a = agg.get((sc, nc))
            if not a:
                continue
            k, n = (a[2], a[1]) if metric == 'unreg' else (a[4], a[3])
            if n == 0:
                continue
            lo, hi = wilson(k, n)
            rows.append((100 * k / n, nc, k, n, lo, hi, a[0]))
        for v, nc, k, n, lo, hi, c in sorted(rows):
            print(f'    {nc:22s} {v:5.2f} % [{lo:4.1f}-{hi:4.1f}]  {k}/{n}  ({c} runs)')
    print()

# ---------------------------------------------------------------- overall pooled over the scenarios every compared netcode has
def pooled(metric, group, scen_filter):
    if metric == 'dmg':
        return pooled_dmg(group, scen_filter)
    common = None
    for nc in group:
        have = {sc for (sc, n) in agg if n == nc and scen_filter(sc)}
        common = have if common is None else common & have
    print(f'== {metric}: pooled over the {len(common)} scenarios shared by {", ".join(group)}')
    for sc in sorted(common):
        print('    ', sc)
    out = []
    for nc in group:
        k = n = 0
        for sc in common:
            a = agg[(sc, nc)]
            k += a[2] if metric == 'unreg' else a[4]
            n += a[1] if metric == 'unreg' else a[3]
        lo, hi = wilson(k, n)
        out.append((100 * k / n, nc, k, n, lo, hi))
    for v, nc, k, n, lo, hi in sorted(out):
        print(f'    {nc:22s} {v:5.2f} % [{lo:4.2f}-{hi:4.2f}]  {k}/{n}')
    print()


def pooled_dmg(group, scen_filter):
    """Damage lost (LG body 70, head 140): (unregs + lost headshots) / (seen hits + seen headshots)."""
    common = None
    for nc in group:
        have = {sc for (sc, n) in agg if n == nc and scen_filter(sc)}
        common = have if common is None else common & have
    print(f'== damage lost (overall): pooled over the {len(common)} scenarios shared by {", ".join(group)}')
    out = []
    for nc in group:
        k = n = 0
        for sc in common:
            a = agg[(sc, nc)]
            k += a[2] + a[4]
            n += a[1] + a[3]
        lo, hi = wilson(k, n)
        out.append((100 * k / n, nc, k, n, lo, hi))
    for v, nc, k, n, lo, hi in sorted(out):
        print(f'    {nc:22s} {v:5.2f} % [{lo:4.2f}-{hi:4.2f}]  lost {k} of {n} damage units (70 each)')
    print()


ours = ['WSUTComp+', 'TRUnet v4', 'TRUnet v5', 'TRUnet v6', 'TRUnet v7']
others = ['HexedNET', 'MiA NewNet', 'MiA NewNet (old v4)', 'TUS Legacy (1.75 * DT)', 'TUS Legacy (1.75 * DT) + search', 'TUS Clamp Mode', 'TUS Clamp Mode + search']
ours = [n for n in ours if any(x == n for (_, x) in agg)]
pooled('unreg', ours, lambda sc: sc.endswith('90 Hz'))
pooled('dmg', ours, lambda sc: sc.endswith('90 Hz'))
pooled('head', ours, lambda sc: sc.startswith('head') and sc.endswith('90 Hz'))
present = [o for o in others if any(n == o for (_, n) in agg)]
if present:
    pooled('unreg', ours + present, lambda sc: sc.endswith('90 Hz'))
    pooled('head', ours + present, lambda sc: sc.startswith('head') and sc.endswith('90 Hz'))

# ---------------------------------------------------------------- TRUNET: why shots were lost
print('== TRUNET reasons (our builds)')
for nc in ours:
    tel = [t for r in runs if r['nc'] == nc for t in r['tel']]
    if not tel:
        continue
    res = collections.Counter(t.get('res') for t in tel)
    print(f'  {nc}: {len(tel)} shots, res {dict(res)}')
    un = [t for t in tel if t.get('res') == 'UNREG']
    if un:
        md = sorted(int(t.get('md', -1)) for t in un)
        print(f'    unregs: md {md}  victim phys {dict(collections.Counter(t.get("vph") for t in un))}  first {dict(collections.Counter(t.get("first") for t in un))}  rep {dict(collections.Counter(t.get("rep") for t in un))}')
    lost = [t for t in tel if t.get('belh') == '1' and t.get('head') == '0' and t.get('res') in ('HIT', 'FIX', 'TOL')]
    if lost:
        hd = sorted(int(t.get('hd', -1)) for t in lost)
        q = lambda p: hd[min(len(hd) - 1, int(p * len(hd)))]
        print(f'    lost headshots {len(lost)}: hd median {q(.5)}, p25 {q(.25)}, p75 {q(.75)}, p90 {q(.9)}, max {hd[-1]}; hd<=18 {sum(1 for x in hd if 0 <= x <= 18)}, 18-27 {sum(1 for x in hd if 18 < x <= 27)}, >27 {sum(1 for x in hd if x > 27)}, -1 {hd.count(-1)}')
        print(f'      victim phys {dict(collections.Counter(t.get("vph") for t in lost))}')
    saved = [t for t in tel if t.get('belh') == '1' and t.get('head') == '1' and int(t.get('hd', -1)) >= 0]
    if saved:
        hd = sorted(int(t['hd']) for t in saved)
        print(f'    headshots given by the tolerance (hd>=0, head=1): {len(saved)}, hd max {hd[-1]}, median {hd[len(hd)//2]}')

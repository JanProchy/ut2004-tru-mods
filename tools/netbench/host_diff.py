#!/usr/bin/env python3
"""Do two netcode keys measure the same? Built for one netcode core in two hosts (TRUnet in our UTComp fork and in
TUS TAM, docs/netbench/trunet-v16-measurement.md), usable for any pair measured on the same suite rows.

  host_diff.py compare A B [--suite std2] [--since STAMP] [--json] DIR...
      A, B = lineup keys as suite.py keys runs (TRUUTComp_v20, TAMv45_Alpha__tru16). DIR = result archives
      (~/netbench-results, a review job's ~/netbench-reviews/<job>/<attempt>). Review runs count here. The newest
      run of each row per key is used (--all: every run, summed per row, for repeats); --since drops runs whose
      directory stamp is older (the version's first run). Read only.
      Exit 0 = SAME, 1 = DIFFERENT, 3 = UNDECIDED (no difference found, but the data cannot exclude one).
  host_diff.py plan A_PACKAGE A_MODE B_PACKAGE B_MODE [--suite std2] [--out DIR] [--rows R,...] [--name NAME]
      writes a review set with both netcodes on the rows (default REVIEW_ROWS, the quick host check; --rows takes
      row ids or family names, e.g. net-head,lag-wall for repeats) as scen-review-std2-NAME-1.txt .. -4.txt: the
      ut-admin scenario set review-std2-NAME (review-: kept off the page and coverage; std2-: runner.suite_map runs
      it on std2's map).

Method, per metric with counts (k of n, or events per exposure for rates):
  family level  the rows of one family pooled (family(): one aim under every network condition and seed, weapon
                tests over their conditions), stratified by row because the rows are matched (same seeds):
                Mantel-Haenszel risk difference (shares) or rate ratio (rates). The variance is inflated by the rows'
                heterogeneity (Q / (rows - 1), at least 1): shots of one run share one network draw.
  row level     shares only, each row alone: Fisher's exact test, a screen for a difference confined to one row.
                Rates (snaps) are not tested per row: position snaps come in bursts, far from Poisson.
Holm adjustment within each of three tiers: primary (the page's scored Lightning Gun metrics, HEADLINE, on
PRIMARY_FAMILIES), secondary (every other family), rows. A metric differs when its adjusted p is below ALPHA and the estimate is at least the
metric's margin from zero. SAME: nothing differs and every primary family's 95 % interval lies inside the margin.
DIFFERENT: something differs. UNDECIDED: nothing differs, but a primary interval reaches past the margin (more runs).
Margins (METRICS): 1 percentage point for the Lightning Gun's registration metrics, 2 for weapons (WEAPON_MARGIN)
and trust, 15 % for snaps. HexedNET measured in TAM against the same HexedNET as a mutator (TAMv45_Alpha__tushex vs MiAHexedNET, std2)
gives snaps ratios of 1.07 to 1.10 on duel, wall and move rows: the host's own movement code, not the netcode.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suite as S  # noqa: E402

ALPHA = 0.05
# metric: (kind, margin). kind "p" = share k of n in percentage points; "r" = events per exposure, margin = relative.
# head_lost = headshots the client saw that the server scored as body hits (result.json head_lost_pct of head_shots).
METRICS = {
    "hit.unreg_pct": ("p", 1.0), "head_lost": ("p", 1.0), "hit.ghost_pct": ("p", 1.0),
    "lie.false_head_pct": ("p", 2.0), "lie.false_hit_pct": ("p", 2.0), "lie.body_hit_pct": ("p", 2.0),
    "proj.unreg_pct": ("p", 2.0), "proj.server_only_pct": ("p", 2.0), "kb.other_srv_lost_pct": ("p", 2.0),
    "kb.self_rate_pct": ("p", 2.0), "block.false_pct": ("p", 2.0), "block.leak_pct": ("p", 2.0),
    "combo.reg_pct": ("p", 2.0), "tele.ok_pct": ("p", 2.0),
    "hit.reg_ratio": ("r", 0.02), "snaps": ("r", 0.15),
}
# The primary tier: the page's scored Lightning Gun metrics (scoring.json dmg, ghost, snaps) on the families with
# enough rows to bound them with one suite run per host. SAME needs each of these shown equivalent.
HEADLINE = ("hit.unreg_pct", "head_lost", "hit.ghost_pct", "snaps")
PRIMARY_FAMILIES = ("lag-body", "lag-head", "lag-miss", "lag-duel", "lag-wall", "lag-move", "net-body", "net-head")
WEAPON_MARGIN = 2.0   # percentage points for any share of a weapon test (w-*)
# Quick review set: rows where a host can differ (weapons handed out by the host, its player and pawn classes,
# the Shock Core handoff, head tolerance on the ground, movement) plus RC2's known differences: ghost hits on misses,
# Shield Gun on a bad link, Minigun primary. Both netcodes run every row on the same bench instance.
REVIEW_ROWS = (
    "lag-body-jit-s1", "lag-body-bad-s1", "lag-head-jit-s1", "lag-head-jit-s2", "lag-head-bad-s1",
    "lag-head-bad-move-s1", "lag-miss-jit-s1", "lag-miss-jit-s2", "lag-miss-bad-move-s1", "lag-miss-bad-move-s2",
    "lag-duel-jit-s1", "lag-duel-bad-s1", "lag-wall-jit-s1",
    "w-shield-body-bad", "w-shield-self-bad", "w-mini-body-jit", "w-mini-body-bad", "w-rocket-knock-bad",
    "w-combo-body-jit", "w-shock-body-bad", "w-link-body-bad", "w-sniper-head-bad",
    "lie-head-jit", "lie-body-jit",
)


def family(rid: str) -> str:
    """Rows pooled for the family test: one aim under every network condition and seed (lag-head = jit, bad, bot,
    move rows), high ping apart (hp-head), weapon tests over their conditions (w-shield-body), Network and inbound
    rows by aim, trust tests by weapon."""
    if m := re.fullmatch(r"(net|in)-(body|head)-.*", rid):
        return f"{m[1]}-{m[2]}"
    if m := re.fullmatch(r"lag-(\w+)-(100|150)-s\d+", rid):
        return "hp-" + m[1]
    if m := re.fullmatch(r"lag-(\w+?)-.*", rid):
        return "lag-" + m[1]
    if rid.startswith("w-"):
        return re.sub(r"-(jit|bad|clean)(-s\d+)?$", "", rid)
    return re.sub(r"-(jit|s\d+)$", "", rid)


def counts(res: dict, miss: bool = False) -> dict:
    """{metric: (kind, k, n)} of one result.json, only metrics with usable counts. miss: a near-miss row."""
    if "_counts" in res:
        return {m: v for m, v in res["_counts"].items() if miss or m != "hit.ghost_pct"}
    out = {}
    for name, m in ((res.get("w") or {}).get("metrics") or {}).items():
        if name not in METRICS or not isinstance(m, dict):
            continue
        k, n = m.get("k"), m.get("n")
        if not isinstance(k, (int, float)) or not isinstance(n, (int, float)) or n <= 0 or k < 0:
            continue
        if METRICS[name][0] == "p" and k > n:
            continue
        if name == "hit.ghost_pct" and not miss:   # a hit row's ghost share has a handful of shots: noise
            continue
        out[name] = (METRICS[name][0], k, n)
    if "hit.unreg_pct" in out:
        # server hit events per client hit: above 1 where a beam counts twice; only for weapons without an unreg share
        out.pop("hit.reg_ratio", None)
    hs, hl = res.get("head_shots"), res.get("head_lost_pct")
    if isinstance(hs, int) and hs > 0 and isinstance(hl, (int, float)):
        out["head_lost"] = ("p", round(hl * hs / 100), hs)
    sm = res.get("smooth") or {}
    if isinstance(sm.get("snaps"), int) and sm.get("secs"):
        out["snaps"] = ("r", sm["snaps"], sm["secs"] / 60)
    return out


def merge(results: list) -> dict:
    """One row's runs as one result: counts summed (the row stays one stratum)."""
    if len(results) == 1:
        return results[0]
    total = {}
    for res in results:
        for m, (kind, k, n) in counts(res, True).items():
            t = total.setdefault(m, [kind, 0, 0])
            t[1] += k
            t[2] += n
    return {"_counts": {m: tuple(v) for m, v in total.items()}}


def runs_of(dirs, sd, key, since="", every=False):
    """{row id: result} of key: the newest run per row (review runs included), or with every=True all its runs
    merged."""
    ids = {r["id"] for r in sd["rows"]}
    found = {}
    for k, rid, d, _info, res in S.direct_runs(sd, [Path(x) for x in dirs], ids, since, isolated=True):
        if k == key:
            found.setdefault(rid, []).append((d.name, res))
    if every:
        return {rid: merge([res for _, res in sorted(v)]) for rid, v in found.items()}
    return {rid: max(v, key=lambda x: x[0])[1] for rid, v in found.items()}


# --- exact tests -------------------------------------------------------------------------------------------------
def _logc(n, k):
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher(k1, n1, k2, n2):
    """Two-sided Fisher exact p for k1/n1 vs k2/n2."""
    t, n = k1 + k2, n1 + n2
    lo, hi = max(0, t - n2), min(t, n1)
    lp = lambda x: _logc(n1, x) + _logc(n2, t - x) - _logc(n, t)  # noqa: E731
    obs = lp(k1)
    return min(1.0, sum(math.exp(lp(x)) for x in range(lo, hi + 1) if lp(x) <= obs + 1e-7))


def norm_p(z):
    return math.erfc(abs(z) / math.sqrt(2))


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = run
    return adj


# --- comparisons -------------------------------------------------------------------------------------------------
def row_test(a, b):
    """(B - A in percentage points, Fisher p) of one row's share."""
    (k1, n1), (k2, n2) = a, b
    return 100 * (k2 / n2 - k1 / n1), fisher(int(k1), int(n1), int(k2), int(n2))


def family_test(kind, strata):
    """Pooled (estimate, low, high, p, rows) over matched rows [(kA, nA, kB, nB)], heterogeneity-inflated."""
    if kind == "p":
        w = [na * nb / (na + nb) for _, na, _, nb in strata]
        d = [kb / nb - ka / na for ka, na, kb, nb in strata]
        sw = sum(w)
        dm = sum(wi * di for wi, di in zip(w, d)) / sw
        v0 = []
        for ka, na, kb, nb in strata:
            p = (ka + kb) / (na + nb)
            v0.append(p * (1 - p) * (1 / na + 1 / nb))
        q = [(di - dm) ** 2 / vi for di, vi in zip(d, v0) if vi > 0]
        phi = max(1.0, sum(q) / (len(q) - 1)) if len(q) > 1 else 1.0
        var0 = sum(wi * wi * vi for wi, vi in zip(w, v0)) / sw ** 2
        varu = sum(wi * wi * ((ka + .5) / (na + 1) * (1 - (ka + .5) / (na + 1)) / (na + 1)
                              + (kb + .5) / (nb + 1) * (1 - (kb + .5) / (nb + 1)) / (nb + 1))
                   for wi, (ka, na, kb, nb) in zip(w, strata)) / sw ** 2
        p = norm_p(dm / math.sqrt(phi * var0)) if var0 > 0 else (1.0 if dm == 0 else 0.0)
        h = 1.96 * math.sqrt(phi * varu)
        return 100 * dm, 100 * (dm - h), 100 * (dm + h), p, len(strata)
    # rates: Mantel-Haenszel rate ratio B/A, Greenland-Robins variance of its log
    num = sum(kb * na / (na + nb) for ka, na, kb, nb in strata) + 0.5
    den = sum(ka * nb / (na + nb) for ka, na, kb, nb in strata) + 0.5
    rr = num / den
    var = sum(na * nb * (ka + kb) / (na + nb) ** 2 for ka, na, kb, nb in strata) / (num * den)
    q = []
    for ka, na, kb, nb in strata:
        m = ka + kb
        if m == 0:
            continue
        pi = nb * rr / (nb * rr + na)
        if 0 < pi < 1:
            q.append((kb - m * pi) ** 2 / (m * pi * (1 - pi)))
    phi = max(1.0, sum(q) / (len(q) - 1)) if len(q) > 1 else 1.0
    se = math.sqrt(phi * var)
    est = math.log(rr)
    return est, est - 1.96 * se, est + 1.96 * se, norm_p(est / se), len(strata)


def compare(a: dict, b: dict) -> dict:
    """a, b = {row id: result.json}. Rows only one side has are listed, never compared."""
    both = sorted(set(a) & set(b))
    rows, fams = [], {}
    for rid in both:
        miss = "-miss" in rid
        ca, cb = counts(a[rid], miss), counts(b[rid], miss)
        for m in sorted(set(ca) & set(cb)):
            kind = METRICS[m][0]
            (_, ka, na), (_, kb, nb) = ca[m], cb[m]
            if kind == "p":
                est, p = row_test((ka, na), (kb, nb))
                rows.append(dict(tier="rows", row=rid, metric=m, kind=kind, a=[ka, na], b=[kb, nb], est=est, p=p))
            fams.setdefault((family(rid), m), []).append((ka, na, kb, nb))
    families = []
    for (fam, m), strata in sorted(fams.items()):
        kind = METRICS[m][0]
        est, lo, hi, p, n = family_test(kind, strata)
        primary = m in HEADLINE and fam in PRIMARY_FAMILIES
        families.append(dict(tier="primary" if primary else "secondary", family=fam, metric=m, kind=kind,
                             est=est, lo=lo, hi=hi, p=p, rows=n,
                             a=[sum(s[0] for s in strata), sum(s[1] for s in strata)],
                             b=[sum(s[2] for s in strata), sum(s[3] for s in strata)]))
    for tier in ("primary", "secondary", "rows"):
        group = [x for x in families + rows if x["tier"] == tier]
        for item, adj in zip(group, holm([x["p"] for x in group])):
            margin = METRICS[item["metric"]][1]
            if item["kind"] == "p" and (item.get("family") or item.get("row", "")).startswith("w-"):
                margin = max(margin, WEAPON_MARGIN)
            size = margin if item["kind"] == "p" else math.log(1 + margin)
            item["p_holm"] = adj
            item["margin"] = margin
            item["differs"] = adj < ALPHA and abs(item["est"]) >= size
            if "lo" in item:
                item["equivalent"] = -size < item["lo"] and item["hi"] < size
    flagged = [x for x in families + rows if x["differs"]]
    open_ = [x for x in families if x["tier"] == "primary" and not x["equivalent"]]
    primary = [x for x in families if x["tier"] == "primary"]
    verdict = "DIFFERENT" if flagged else ("UNDECIDED" if open_ or not primary else "SAME")
    return dict(verdict=verdict, rows_compared=len(both), only_a=sorted(set(a) - set(b)), only_b=sorted(set(b) - set(a)),
                flagged=flagged, undecided=open_, families=families, row_tests=rows)


def fmt(x):
    if x["kind"] == "p":
        return f"{x['est']:+6.2f} pp" + (f" [{x['lo']:+.2f}, {x['hi']:+.2f}]" if "lo" in x else "")
    r = lambda v: f"{math.exp(v):.3f}"  # noqa: E731
    return f"x{r(x['est'])}" + (f" [{r(x['lo'])}, {r(x['hi'])}]" if "lo" in x else "")


def report(out: dict, a: str, b: str) -> str:
    lines = [f"{b} vs {a}: {out['verdict']} ({out['rows_compared']} rows in both; only {a}: {len(out['only_a'])}, "
             f"only {b}: {len(out['only_b'])})"]
    for title, items in (("differs", out["flagged"]), ("not shown equivalent (headline)", out["undecided"])):
        if items:
            lines.append(f"{title}:")
            for x in items:
                where = x.get("family") or x["row"]
                lines.append(f"  {where:<24} {x['metric']:<22} A {x['a'][0]:g}/{x['a'][1]:g}  B {x['b'][0]:g}/{x['b'][1]:g}"
                             f"  {fmt(x)}  p_holm={x['p_holm']:.3g}")
    lines.append("families (B - A, 95% interval, Holm p within the tier; ! differs, = equivalent, ? open):")
    for x in sorted(out["families"], key=lambda x: x["tier"]):
        mark = "!" if x["differs"] else ("=" if x["equivalent"] else "?")
        lines.append(f" {mark} {x['tier'][:3]} {x['family']:<20} {x['metric']:<22} n={x['rows']:<2} {fmt(x)}  p_holm={x['p_holm']:.3g}")
    return "\n".join(lines)


def plan(a_pkg, a_mode, b_pkg, b_mode, sd, out: Path, select=REVIEW_ROWS, name="host"):
    """Scenario files of a review set: both netcodes on every selected row (row ids or family() names), a row's two
    runs on the same bench instance; a row pinned to an instance (net-*) runs there."""
    rows = {r["id"]: r for r in sd["rows"]}
    chosen = [rid for rid in rows if rid in select or family(rid) in select]
    unknown = [x for x in select if x not in rows and not any(family(rid) == x for rid in rows)]
    if unknown or not chosen:
        raise SystemExit(f"not rows or families of suite {sd['name']}: {unknown or list(select)}")
    parts = [[] for _ in range(4)]
    free = 0
    for rid in chosen:
        k = rows[rid]["bench"] - 1 if rows[rid].get("bench") else free % 4
        free += not rows[rid].get("bench")
        for tag, pkg, mode in (("rha", a_pkg, a_mode), ("rhb", b_pkg, b_mode)):
            parts[k].append(S.scenario_rows(dict(sd, rows=[rows[rid]]), dict(slug=tag, mode=mode, package=pkg))[0])
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for k, part in enumerate(parts, 1):
        p = out / f"scen-review-{sd['name']}-{name}-{k}.txt"
        p.write_text(S.scenario_file(part, f"review-{sd['name']}-{name} part {k}/4: {a_pkg} (rha-) vs {b_pkg} (rhb-) on "
                                           f"{sd['name']} rows, map {sd['map']}, {sd['secs']} s; both netcodes of a row "
                                           "on this instance"))
        written.append(p)
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare")
    c.add_argument("a"), c.add_argument("b"), c.add_argument("dirs", nargs="+")
    c.add_argument("--suite", default="std2"), c.add_argument("--since", default=""), c.add_argument("--json", action="store_true")
    c.add_argument("--all", action="store_true", help="every run of a row counts (repeats), not only the newest")
    p = sub.add_parser("plan")
    for x in ("a_package", "a_mode", "b_package", "b_mode"):
        p.add_argument(x)
    p.add_argument("--suite", default="std2"), p.add_argument("--out", default=".")
    p.add_argument("--rows", default=",".join(REVIEW_ROWS), help="row ids or families, comma-separated")
    p.add_argument("--name", default="host", help="set name: review-<suite>-<name>")
    args = ap.parse_args(argv)
    sd = S.load_suite(args.suite)
    if args.cmd == "plan":
        if not re.fullmatch(r"[a-z0-9-]{1,30}", args.name):
            raise SystemExit("--name: lower-case letters, digits and -")
        for p in plan(args.a_package, args.a_mode, args.b_package, args.b_mode, sd, Path(args.out),
                      tuple(args.rows.split(",")), args.name):
            print(p)
        return 0
    out = compare(runs_of(args.dirs, sd, args.a, args.since, args.all), runs_of(args.dirs, sd, args.b, args.since, args.all))
    print(json.dumps(out, indent=1) if args.json else report(out, args.a, args.b))
    return {"SAME": 0, "DIFFERENT": 1, "UNDECIDED": 3}[out["verdict"]]


if __name__ == "__main__":
    sys.exit(main())

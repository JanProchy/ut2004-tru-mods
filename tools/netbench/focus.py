"""Isolated follow-up of the two wide-study exceptions: is the spread between connections more than sampling noise?

Two cells, each 32 connections: HexedNET head and Stock body under the asymmetric profile of wide.py. Every cell
crosses four fresh network draws with the four bench instances and runs each combination twice, so the spread can be
split into same-condition repeats, instances and network draws. Unscored. Plan and reading rule are fixed in this
file before launch."""

import argparse
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import repeatability
import suite
import timing
import wide

# (lineup slug, aim, outcome column): the outcome is the one that crossed or approached the wide-study limit.
CELLS = (("hexed", "head", "head_hits"), ("stock", "body", "hits"))
# Four fresh network draws, independently seeded per direction. None was used by an earlier study.
SEEDS = (
    (791749225, 2771935747, 3190248252, 467229954),
    (3344515373, 2805166385, 3666187768, 3766482679),
    (1764826530, 3263842280, 2295342248, 2010311321),
    (3671120722, 3651570128, 1585734315, 345669694),
)
# Upper 5% point of chi-square with 31 degrees of freedom (32 connections).
CHI2_95 = {31: 44.985}
# Upper 5% points of F(3, n): a factor's spread (four draws or four instances) against the spread left over.
F3_95 = {24: 3.009, 25: 2.991, 26: 2.975, 27: 2.960, 28: 2.947}
MIN_VALID = 28   # fewer valid connections in a cell: no reading


def design():
    lineup = {p["slug"]: p for p in suite.load_lineup()}
    for wave in range(16):
        block = wave // 2
        for i in range(4):
            slug, aim, _ = CELLS[(i + wave) % 2]
            draw = (block + i) % 4
            package = lineup[slug]
            yield dict(
                label=f"focus-w{wave + 1:02d}-i{i + 1}-{slug}-{aim}-d{draw + 1}",
                wave=wave + 1,
                bench_instance=i + 1,
                slug=slug,
                mode=package["mode"],
                pu=package["package"] or "TRUUTComp_t23",
                aim=aim,
                draw=draw + 1,
                network="asymmetric",
                seed=431,
                move=887,
                **{
                    key: f"{shape} seed {seed}"
                    for key, shape, seed in zip(timing.DIRECTIONS, (wide.OUTBOUND, wide.INBOUND) * 2, SEEDS[draw])
                },
            )


def audit(root):
    plan = list(design())
    dirs = repeatability.planned_paths(root, plan)
    rows = []
    for r in plan:
        paths = [p for p in dirs if p.name[16:] == r["label"]]
        base = {k: r[k] for k in ("label", "wave", "bench_instance", "slug", "aim", "draw")}
        try:
            if len(paths) != 1:
                raise ValueError("missing or duplicate connection")
            rows.append({**base, **repeatability.inspect_join(paths[0], r, build="TRUNetBench_cal7")})
        except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
            rows.append(dict(base, review=str(exc) or type(exc).__name__))
    return rows


def chi2(groups):
    """Pearson homogeneity statistic for (successes, trials) groups, and the pooled rate."""
    k, n = sum(g[0] for g in groups), sum(g[1] for g in groups)
    p = k / n
    if p in (0, 1):
        return 0.0, p
    return sum((x - m * p) ** 2 / (m * p * (1 - p)) for x, m in groups), p


def pooled(rows, key, column):
    out = {}
    for r in rows:
        k, n = out.get(r[key], (0, 0))
        out[r[key]] = (k + int(r[column]), n + int(r["shots"]))
    return [out[k] for k in sorted(out)]


def summarize(rows):
    """One row per cell. Connections with a review flag are counted and left out; none is rerun."""
    out = []
    for slug, aim, column in CELLS:
        cell = [r for r in rows if r["slug"] == slug]
        valid = [r for r in cell if not r["review"]]
        row = dict(slug=slug, aim=aim, outcome=column, planned=len(cell), valid=len(valid))
        if len(valid) < MIN_VALID:
            out.append(dict(row, reading="inconclusive: too few valid connections"))
            continue
        runs = [(int(r[column]), int(r["shots"])) for r in valid]
        rates = [100 * k / n for k, n in runs]
        stat, p = chi2(runs)
        df = len(runs) - 1
        # 95% point by Wilson-Hilferty when connections are missing; exact table value for the full cell
        limit = CHI2_95.get(df) or df * (1 - 2 / (9 * df) + 1.6449 * math.sqrt(2 / (9 * df))) ** 3
        by_draw, _ = chi2(pooled(valid, "draw", column))
        by_instance, _ = chi2(pooled(valid, "bench_instance", column))
        repeats = {}
        for r in valid:
            repeats.setdefault((r["draw"], r["bench_instance"]), []).append(100 * int(r[column]) / int(r["shots"]))
        gaps = [abs(v[0] - v[1]) for v in repeats.values() if len(v) == 2]
        events = sum(n for _, n in runs) / len(runs)
        if stat <= limit:
            reading = "consistent with sampling noise at this number of events per connection"
        else:
            # against the remaining spread, not binomial noise: an overdispersed cell inflates every grouping
            factors = [name for name, s in (("network draw", by_draw), ("instance", by_instance))
                       if s / 3 > F3_95[df - 3] * (stat - s) / (df - 3)]
            reading = "more spread than sampling noise" + (": differs by " + " and ".join(factors) if factors else ", not tied to draw or instance")
        out.append(dict(
            row,
            events=sum(n for _, n in runs),
            pooled_pct=round(100 * p, 2),
            min_pct=round(min(rates), 2),
            max_pct=round(max(rates), 2),
            binomial_sd_pp=round(100 * math.sqrt(p * (1 - p) / events), 2),
            observed_sd_pp=round(math.sqrt(sum((x - sum(rates) / len(rates)) ** 2 for x in rates) / (len(rates) - 1)), 2),
            chi2=round(stat, 2), df=df, chi2_limit=round(limit, 2), dispersion=round(stat / df, 2),
            chi2_draw=round(by_draw, 2), chi2_instance=round(by_instance, 2),
            f_draw=round(by_draw / 3 / ((stat - by_draw) / (df - 3)), 2) if stat > by_draw else "",
            f_instance=round(by_instance / 3 / ((stat - by_instance) / (df - 3)), 2) if stat > by_instance else "",
            f_limit=F3_95[df - 3],
            repeat_pairs=len(gaps),
            repeat_gap_max_pp=round(max(gaps), 2) if gaps else "",
            repeat_gap_rms_pp=round(math.sqrt(sum(g * g for g in gaps) / len(gaps)), 2) if gaps else "",
            reading=reading,
        ))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--launch", type=Path)
    group.add_argument("--audit", type=Path)
    group.add_argument("--summary", type=Path)
    args = parser.parse_args()
    if args.launch:
        repeatability.run_waves(args.launch, list(design()), wide=True, prefix="focus.")
    elif args.audit or args.summary:
        rows = audit(args.audit or args.summary)
        timing.write_csv(summarize(rows) if args.summary else rows, sys.stdout)
        sys.exit(int(any(r["review"] for r in rows)))
    else:
        timing.write_csv(list(design()), sys.stdout)

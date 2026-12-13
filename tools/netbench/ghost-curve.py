#!/usr/bin/env python3
"""Ghost hits against miss distance: how the ghost-hit rate of each netcode depends on how far the shot missed.

  ghost-curve.py [DIR ...] [--weapon lg|sniper|shock] [--sigma UU] [--bins 2,5,10,15,20,30] [--since YYYYMMDD]
                 [--netem SLUG] [--min-secs S] [--json FILE] [--md FILE]
  ghost-curve.py --self-test

The miss aim (aim=miss) shoots a uniform random gap of MissMin-MissMax = 2-30 uu past the target's collision cylinder
(NBClient), so the published ghost % is an average over that arbitrary uniform ramp. This script bins every
client-missed shot by its gap (NBSHOT gap=, uu) and reports per condition = netcode x server tick x network (egress
netem, ingress netem, target; wmetrics.netem_slug), so tick variants and network conditions never pool:

  bins        ghost % per gap bin [lo, hi) uu (last bin closed) with the 95 % Wilson interval;
  uniform     all bins pooled = the uniform average over the bin range (2-30 uu by default) the page uses;
  halfnormal  sum_b w_b * ghost%_b with w_b = P(gap in bin b) for a half-normal aim error from the cylinder edge,
              gap ~ |N(0, sigma)|, truncated to the measured range [first lo, last hi] (no shots exist outside it, so
              gaps < 2 uu, where ghost hits are most likely, stay out: for tight tolerances this is a lower bound).
              Default sigma 8 uu: an assumption, not a measured aim-error distribution; pass --sigma to change it.
              95 % interval: normal approximation, var = sum_b w_b^2 * p~_b (1 - p~_b) / (n_b + 4) with the
              Agresti-Coull p~_b; null when a bin with weight has no shots.

Data: run dirs (run.txt + result.json + client.log + server.log, default ~/netbench-results) of aim=miss runs with the
per-shot server log of bench t21+ (wmetrics.miss_gap_shots). Like suite.py / showcase-highping.py, only the newest run
of each (netcode, tick, label) counts (a re-run replaces the earlier one); smoke runs ("smoke" in the label, or shorter
than --min-secs, default 180 s: the scen-weapons-smoke files run 90-120 s) and runs without result.json are skipped.
--netem keeps one network condition (its slug as in the output, e.g. d25j8l0.5). The Lightning Gun lag-test miss runs of suite std1 run on t19 and have no
per-shot server log: they are listed as skipped; the curve needs t21+ runs (e.g. PB=TRUNetBench_t23).
Output: JSON (--json) and a markdown table (--md, else stdout).
"""
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wmetrics as W  # noqa: E402

RESULTS = Path.home() / "netbench-results"
BINS = (2, 5, 10, 15, 20, 30)
SIGMA = 8.0


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | tuple[None, None]:
    lo, hi = W.wilson(k, n, z)
    return (lo, hi)


def bin_of(gap: float, edges: tuple) -> int | None:
    """Index of the bin [edges[i], edges[i+1]) holding gap; the last bin includes its upper edge."""
    for i in range(len(edges) - 1):
        if edges[i] <= gap < edges[i + 1] or (i == len(edges) - 2 and gap == edges[-1]):
            return i
    return None


def halfnormal_cdf(x: float, sigma: float) -> float:
    return math.erf(max(0.0, x) / (sigma * math.sqrt(2.0)))


def halfnormal_weights(edges: tuple, sigma: float) -> list[float]:
    """P(gap in bin) for gap ~ |N(0, sigma)| truncated to [edges[0], edges[-1]]."""
    mass = [halfnormal_cdf(b, sigma) - halfnormal_cdf(a, sigma) for a, b in zip(edges, edges[1:])]
    tot = sum(mass)
    return [m / tot for m in mass] if tot > 0 else [0.0] * len(mass)


def curve(shots: list[dict], edges: tuple = BINS, sigma: float = SIGMA) -> dict:
    """shots = [{"gap", "ghost"}] of one netcode -> bins, uniform pooled rate, half-normal re-weighted rate (all in %)."""
    nb = len(edges) - 1
    n, k = [0] * nb, [0] * nb
    outside = 0
    for s in shots:
        b = bin_of(s["gap"], edges)
        if b is None:
            outside += 1
            continue
        n[b] += 1
        k[b] += s["ghost"]
    r1 = lambda x: None if x is None else round(100.0 * x, 1)  # noqa: E731
    bins = []
    for i in range(nb):
        lo, hi = wilson(k[i], n[i])
        bins.append({"lo_uu": edges[i], "hi_uu": edges[i + 1], "shots": n[i], "ghosts": k[i],
                     "ghost_pct": r1(k[i] / n[i]) if n[i] else None, "ci": [r1(lo), r1(hi)] if n[i] else None})
    tn, tk = sum(n), sum(k)
    ulo, uhi = wilson(tk, tn)
    uniform = {"shots": tn, "ghosts": tk, "ghost_pct": r1(tk / tn) if tn else None, "ci": [r1(ulo), r1(uhi)] if tn else None}
    w = halfnormal_weights(edges, sigma)
    if all(n[i] or w[i] == 0 for i in range(nb)) and tn:
        est = sum(w[i] * k[i] / n[i] for i in range(nb) if n[i])
        var = 0.0
        for i in range(nb):
            if n[i]:
                pt = (k[i] + 2.0) / (n[i] + 4.0)
                var += w[i] ** 2 * pt * (1 - pt) / (n[i] + 4.0)
        h = 1.96 * math.sqrt(var)
        hn = {"sigma_uu": sigma, "weights": [round(x, 4) for x in w], "ghost_pct": r1(est),
              "ci": [r1(max(0.0, est - h)), r1(min(1.0, est + h))]}
    else:
        hn = {"sigma_uu": sigma, "weights": [round(x, 4) for x in w], "ghost_pct": None, "ci": None,
              "note": "a weighted bin has no shots"}
    return {"bins": bins, "uniform": uniform, "halfnormal": hn, "outside_bins": outside}


def netcode_key(info: dict) -> str:
    """Lineup key convention (as showcase-lie.py / suite.py): package, config variant (__suffix) kept."""
    if info.get("mode") == "stock" or not info.get("pu"):
        return "stock"
    pu = info["pu"]
    if "." in pu:
        pkg, rest = pu.split(".", 1)
        return pkg + (("__" + rest.split("__", 1)[1]) if "__" in rest else "")
    return pu


def condition(info: dict) -> str:
    """Network condition of a run: egress netem, ingress netem (when set) and target, as slugs."""
    c = W.netem_slug(info.get("netem", ""))
    if info.get("netem_in"):
        c += "/in-" + W.netem_slug(info["netem_in"])
    t = info.get("target", "bot") or "bot"
    return c + ("" if t == "bot" else "/tgt-" + W.netem_slug("" if t == "none" else t))


NETEM_IN = re.compile(r"\bnetem_in=(.*?)(?:\s+target_in=|\n|$)")


def run_info(d: Path) -> dict:
    """wmetrics.run_info plus the full multi-word netem_in (its key=value parser keeps only the first word)."""
    info = W.run_info(d)
    m = NETEM_IN.search((d / "run.txt").read_text(errors="replace"))
    if m:
        info["netem_in"] = m.group(1).strip()
    return info


def scan(dirs: list[Path], weapon: str, since: str, netem: str = "", min_secs: int = 180) -> tuple[dict, list]:
    """{(netcode key, tick, condition): [shots]} over aim=miss runs of the weapon, newest run per (netcode, tick, label);
    skipped = [(run dir, reason)]."""
    latest = {}
    skipped = []
    for root in dirs:
        if not root.exists():
            continue
        for rt in sorted(root.rglob("run.txt")):
            d = rt.parent
            if since and d.name[:len(since)] < since:
                continue
            info = run_info(d)
            if info.get("aim") != "miss" or (info.get("weapon") or "lg") != weapon:
                continue
            label = info.get("label", d.name)
            if "smoke" in label or int(W.f(info.get("secs"), 0) or 0) < min_secs:
                skipped.append((d.name, "smoke / short run"))
                continue
            if not (d / "result.json").is_file():
                skipped.append((d.name, "no result.json (failed or unfinished run)"))
                continue
            cond = condition(info)
            if netem and cond.split("/")[0] != netem and cond != netem:
                continue
            slot = (netcode_key(info), info.get("tick", "90"), label)
            if slot in latest and latest[slot][0] > d.name:
                skipped.append((d.name, "older run of the same label"))
                continue
            if slot in latest:
                skipped.append((latest[slot][0], "older run of the same label"))
            latest[slot] = (d.name, d, cond)
    by = defaultdict(list)
    for (k, tick, _label), (_dn, d, cond) in sorted(latest.items()):
        shots, why = W.miss_gap_shots(d)
        if not shots:
            skipped.append((d.name, why))
            continue
        by[(k, tick, cond)].extend(shots)
    return by, skipped


def markdown(res: dict) -> str:
    edges = res["params"]["bins_uu"]
    hdr = ["netcode", "tick", "network"] + [f"{a}-{b} uu" for a, b in zip(edges, edges[1:])] + \
          [f"uniform {edges[0]}-{edges[-1]}", f"half-normal s={res['params']['sigma_uu']:g}"]
    out = ["| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)]
    fmt = lambda e: "–" if e.get("ghost_pct") is None else f"{e['ghost_pct']}% [{e['ci'][0]}–{e['ci'][1]}]"  # noqa: E731
    for row in res["netcodes"]:
        c = row["curve"]
        cells = [row["netcode"], str(row["tick"]), row["network"]]
        cells += [fmt(b) + f" n={b['shots']}" for b in c["bins"]]
        cells += [fmt(c["uniform"]) + f" n={c['uniform']['shots']}", fmt(c["halfnormal"])]
        out.append("| " + " | ".join(cells) + " |")
    if res.get("skipped"):
        out.append("")
        out.append(f"{len(res['skipped'])} run(s) skipped (first 10): " +
                   "; ".join(f"{d}: {why}" for d, why in res["skipped"][:10]))
    return "\n".join(out) + "\n"


def build(by: dict, skipped: list, weapon: str, edges: tuple, sigma: float) -> dict:
    rows = [{"netcode": k, "tick": t, "network": c, "curve": curve(v, edges, sigma)} for (k, t, c), v in sorted(by.items())]
    return {"params": {"weapon": weapon, "bins_uu": list(edges), "sigma_uu": sigma,
                       "miss_aim": "uniform MissMin..MissMax = 2..30 uu past the collision cylinder (NBClient)"},
            "netcodes": rows, "skipped": skipped}


def self_test() -> int:
    """Synthetic shots with known ghost behaviour; checks binning, pooling and the half-normal re-weighting."""
    import random
    rng = random.Random(7)
    edges, sigma = BINS, SIGMA
    # netcode A: accepts every miss closer than 10 uu (a 10 uu body tolerance), none farther
    a = [{"gap": float(int(rng.uniform(2, 30))), "ghost": 0} for _ in range(4000)]
    for s in a:
        s["ghost"] = 1 if s["gap"] < 10 else 0
    ca = curve(a, edges, sigma)
    assert [b["ghost_pct"] for b in ca["bins"]] == [100.0, 100.0, 0.0, 0.0, 0.0], ca["bins"]
    w = halfnormal_weights(edges, sigma)
    expect = 100 * (w[0] + w[1])   # = P(2 <= |N(0,8)| < 10 | 2 <= |N(0,8)| <= 30)
    analytic = 100 * (halfnormal_cdf(10, sigma) - halfnormal_cdf(2, sigma)) / (halfnormal_cdf(30, sigma) - halfnormal_cdf(2, sigma))
    assert abs(expect - analytic) < 1e-9 and abs(ca["halfnormal"]["ghost_pct"] - round(expect, 1)) < 0.051, (ca["halfnormal"], expect)
    # uniform pooled ~ share of integer gaps 2..9 in 2..29 = 8/28
    assert abs(ca["uniform"]["ghost_pct"] - 100 * 8 / 28) < 3.0, ca["uniform"]
    # netcode B: flat 5 % at every gap: both averages agree within noise
    b = [{"gap": rng.uniform(2, 30), "ghost": 1 if rng.random() < 0.05 else 0} for _ in range(4000)]
    cb = curve(b, edges, sigma)
    assert abs(cb["uniform"]["ghost_pct"] - 5) < 1.5 and abs(cb["halfnormal"]["ghost_pct"] - 5) < 2.0, cb
    # empty bin with weight -> no half-normal estimate; out-of-range gap counted, not binned
    cc = curve([{"gap": 3.0, "ghost": 1}, {"gap": 40.0, "ghost": 0}], edges, sigma)
    assert cc["halfnormal"]["ghost_pct"] is None and cc["outside_bins"] == 1
    assert bin_of(30.0, edges) == 4 and bin_of(2.0, edges) == 0 and bin_of(1.9, edges) is None
    # ingress netem is multi-word: two different netem_in values must give two conditions
    import tempfile as _tf
    with _tf.TemporaryDirectory() as tmp2:
        conds = set()
        for i, nin in enumerate(("delay 40ms 6ms distribution normal loss 0.25%", "delay 65ms 6ms distribution normal loss 0.25%")):
            dd = Path(tmp2) / f"r{i}"
            dd.mkdir()
            (dd / "run.txt").write_text(f"label=x{i} aim=miss secs=240 netem=delay 25ms tick=90 target=bot "
                                        f"netem_in={nin} target_in=\npu=Fake.Mut__x pb=TRUNetBench_t23 weapon=lg\n")
            info = run_info(dd)
            assert info["netem_in"] == nin, info
            conds.add(condition(info))
        assert len(conds) == 2, conds
    # end to end through wmetrics.miss_gap_shots and scan(): a synthetic t21+ run dir (server clock 3.2 s ahead,
    # 40 ms one-way), ghosts on every shot closer than 10 uu, plus a t19-style run without NBSSHOT (skipped)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rd = root / "20990101-000000-test-lag-miss-jit-s1"
        rd.mkdir()
        (rd / "run.txt").write_text("label=test-lag-miss-jit-s1 mode=newnet aim=miss secs=240 netem=delay 25ms seed=131 tick=90 "
                                    "map=DM-Rankin fps=120 netspeed=25000 move= target=bot bench_instance=1\n"
                                    "pu=Fake.Mut__x pb=TRUNetBench_t23 weapon=lg date=x\n")
        cl, sv, want = [], ["NBCFG weapon id=lg class=XWeapons.SniperRifle mode=0 style=0 aimkind=2"], []
        for i in range(200):
            t = 10.0 + 1.6 * i + rng.uniform(0, 0.05)
            g = int(rng.uniform(2, 30))
            cl.append(f"ScriptLog: NBSHOT t={t:.3f} n={i + 1} body=0 head=0 miss=1 gap={g} mode=0 w=lg p=0.000000 edmg=0")
            ts = t + 3.2 + 0.04
            sv.append(f"ScriptLog: NBSSHOT t={ts:.3f} mode=0 n={i + 1} bang=-1 tv=400 sh=0")
            if g < 10:
                sv.append(f"ScriptLog: NBDMG t={ts + 0.001:.3f} who=t by=1 dmg=70 odmg=70 head=0")
            want.append((g, 1 if g < 10 else 0))
        (rd / "client.log").write_text("\n".join(cl) + "\n")
        (rd / "server.log").write_text("\n".join(sv) + "\n")
        (rd / "result.json").write_text("{}")
        # an older run of the same label (must be replaced) and a smoke run (must be skipped), all ghosts
        for name, lab, secs in (("20981231-000000-test-lag-miss-jit-s1", "test-lag-miss-jit-s1", 240),
                                ("20990101-000002-stock-w-lg-miss-0", "stock-w-lg-miss-0", 90)):
            od = root / name
            od.mkdir()
            (od / "run.txt").write_text((rd / "run.txt").read_text().replace("test-lag-miss-jit-s1", lab).replace("secs=240", f"secs={secs}"))
            (od / "client.log").write_text("\n".join(cl) + "\n")
            (od / "server.log").write_text("\n".join(sv + [f"ScriptLog: NBDMG t={13.3 + 1.6 * i + 0.001:.3f} who=t by=1 dmg=70 odmg=70" for i in range(200)]) + "\n")
            (od / "result.json").write_text("{}")
        old = root / "20990101-000001-test-lag-miss-jit-s2"
        old.mkdir()
        (old / "run.txt").write_text((rd / "run.txt").read_text().replace("t23", "t19").replace("jit-s1", "jit-s2"))
        (old / "client.log").write_text("\n".join(cl) + "\n")
        (old / "server.log").write_text("ScriptLog: NBHIT t=13.0 dmg=70 type=DamTypeSniperShot head=0\n")
        (old / "result.json").write_text("{}")
        sb, sk = scan([root], "lg", "")
        assert list(sb) == [("Fake__x", "90", "d25")], (list(sb), sk)
        got = sorted((int(s["gap"]), s["ghost"]) for s in sb[("Fake__x", "90", "d25")])
        assert got == sorted(want), "miss_gap_shots pairing / newest run per label"
        why = sorted(w for _, w in sk)
        assert any("NBSSHOT" in w for w in why) and "smoke / short run" in why and "older run of the same label" in why, sk
        assert not scan([root], "lg", "", netem="d40")[0], "--netem filter"
    res = build({("A_10uu_tolerance", "90", "d25j8l0.5"): a, ("B_flat_5pct", "90", "d25j8l0.5"): b}, [], "lg", edges, sigma)
    print(markdown(res), end="")
    print(f"half-normal weights (sigma {sigma:g} uu) per bin: {[round(x, 3) for x in w]}")
    print("self-test OK")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    opt = {"--weapon": "lg", "--sigma": str(SIGMA), "--bins": ",".join(map(str, BINS)), "--since": "", "--json": "", "--md": "",
           "--netem": "", "--min-secs": "180"}
    dirs = []
    args = argv[1:]
    i = 0
    while i < len(args):
        a = args[i]
        if a in opt:
            if i + 1 >= len(args) or args[i + 1].startswith("--"):
                print(f"{a} needs a value", file=sys.stderr)
                return 2
            opt[a] = args[i + 1]
            i += 2
            continue
        if a.startswith("-"):
            print(f"unknown option: {a}", file=sys.stderr)
            return 2
        dirs.append(Path(a))
        i += 1
    try:
        edges = tuple(float(x) if "." in x else int(x) for x in re.split(r"[,\s]+", opt["--bins"].strip()) if x)
        sigma = float(opt["--sigma"])
        min_secs = int(opt["--min-secs"])
    except ValueError as e:
        print(f"bad number: {e}", file=sys.stderr)
        return 2
    if len(edges) < 2 or edges[0] < 0 or any(b <= a for a, b in zip(edges, edges[1:])):
        print("--bins: at least two strictly increasing non-negative edges, e.g. 2,5,10,15,20,30", file=sys.stderr)
        return 2
    if not (sigma > 0 and math.isfinite(sigma)):
        print("--sigma: a positive number of uu", file=sys.stderr)
        return 2
    by, skipped = scan(dirs or [RESULTS], opt["--weapon"], opt["--since"], opt["--netem"], min_secs)
    res = build(by, skipped, opt["--weapon"], edges, sigma)
    md = markdown(res)
    if opt["--json"]:
        Path(opt["--json"]).write_text(json.dumps(res, indent=1) + "\n")
    if opt["--md"]:
        Path(opt["--md"]).write_text(md)
    else:
        print(md, end="")
    if not res["netcodes"]:
        print(f"ghost-curve: no {opt['--weapon']} aim=miss runs with per-shot server logs (bench t21+) found", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

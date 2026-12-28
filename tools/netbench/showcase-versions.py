#!/usr/bin/env python3
"""Fills the page's VERSIONS block: what the version before the current one measured on the same suite, for the page's
"Compare with previous version". publish.sh runs it last, when the page holds the current results.

    python3 -I tools/netbench/showcase-versions.py --suite std1 --html page.html [--results DIR] [--dry]

A netcode takes part when lineup.json names its predecessor ("was", per suite in "suites"), the page shows the current
version, and the predecessor has the whole lag part of the suite. "compare": false in lineup.json leaves out a
predecessor that is not an earlier version of the same netcode (the TAMv45 modes: "was" is a rebuild of ours).
The numbers come from the page's own builders (showcase-lag / -weapons / -lie / -ingress / -highping, network_publish,
scoring.py) run over a lineup of the predecessors, so both versions are scored by the same rules. A part the
predecessor never ran stays out and the page says "not measured".
"""
import argparse
import json
import re
import runpy
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import network_publish as N  # noqa: E402
import network_results  # noqa: E402
import scoring  # noqa: E402
import suite as S  # noqa: E402

BLOCK_RE = re.compile(r"/\* VERSIONS:BEGIN[^\n]*\*/\n.*?\n/\* VERSIONS:END \*/", re.S)
RAW_RE = re.compile(r"^const RAW = (\{.*\});$", re.M)
FIELDS = ("value", "range95", "n", "points", "points_range", "complete", "missing", "components", "tests")


def tool(name: str) -> dict:
    return runpy.run_path(str(HERE / f"showcase-{name}.py"))


def predecessors(html: str, sd: dict) -> list[dict]:
    """The lineup of the previous versions: each current netcode's entry under its old package's key."""
    src = json.loads(RAW_RE.search(html).group(1)).get("src", {})
    out = []
    for n in S.suite_lineup(sd, S.load_lineup()):
        shown = src.get(n["key"]) or {}
        if not n.get("was") or n.get("compare") is False or shown.get("suite") != sd["name"] or shown.get("previous"):
            continue
        out.append({**{k: v for k, v in n.items() if k not in ("was", "was_version", "since", "outdated")},
                    "key": n["was"], "version": n.get("was_version") or "", "current": n["key"]})
    return out


def rounded(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items() if k not in ("points_raw", "excess", "stock_rate", "severity")}
    return [rounded(v) for v in x] if isinstance(x, (list, tuple)) else x


def build(html: str, name: str, results: Path) -> dict:
    sd = S.load_suite(name)
    prev = predecessors(html, sd)
    out = {"suite": name, "netcodes": {}}
    if not prev:
        return out
    page = json.loads(RAW_RE.search(html).group(1))
    # the page without its own runs: a predecessor that lacks runs stays empty instead of keeping someone else's
    page["runs"], page["src"] = [], {}
    blank = html.replace(RAW_RE.search(html).group(0), "const RAW = " + json.dumps(page, separators=(",", ":"), ensure_ascii=False) + ";", 1)
    load, load_suite, published = S.load_lineup, S.load_suite, S.published_index
    index = published(sd, results)   # reading the archive is the slow part: once for all builders
    S.published_index = lambda x, *a: index if x["name"] == name else published(x, *a)
    S.load_lineup = lambda: [dict(n) for n in prev]
    # a suite file pins its page's netcodes ("# netcodes:"), which are the current ones
    S.load_suite = lambda *a: {**load_suite(*a), "netcodes": []}
    sd = S.load_suite(name)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "page.html"
            f.write_text(blank)
            raw, _ = tool("lag")["build"](blank, name, results)
            lineup = S.publication_lineup(f, sd)
            weapons = tool("weapons")
            dirs = weapons["suite_runs"](name, results, f)[0]
            wpn = weapons["build"](dirs) if dirs else {"scen": []}
            lie, ing, hp = (tool(t)["scan"]([results], "", lineup, sd)["netcodes"] for t in ("lie", "ingress", "highping"))
            cells = N.suite_cells(f, name, [results]) if S.network_source(sd, index) == "suite" else {}
    finally:
        S.load_lineup, S.load_suite, S.published_index = load, load_suite, published
    spec = scoring.load()
    draws = N.resample(cells, spec, N.SUITE_SAMPLES, N.SUITE_SEED) if cells else {}
    net = ({}, {})
    for k, c in cells.items():
        rows = N.suite_rows(c)
        net[0][k] = {**rows[0], "cal7": {"bootstrap": network_results.interval(draws[k])}}
        net[1][k] = rows[1]
    X = N.export
    rows, _ = X["lag_overview"](X["lag_runs"](raw), {n["key"]: n for n in prev}, spec, raw["ranked_lag"])
    per, _ = X["rankings"](rows, {"LIE": {"netcodes": lie}, "INGRESS": {"netcodes": net[0]}, "HIGHPING": {"netcodes": net[1]}}, spec)
    for n in prev:
        k, src = n["key"], raw["src"].get(n["key"]) or {}
        if src.get("suite") != name or k not in per:
            continue
        out["netcodes"][n["current"]] = {
            "was": k, "version": n["version"], "from": src["from"], "to": src["to"],
            "metrics": {m: rounded({f: x[f] for f in FIELDS if f in x}) if x else None for m, x in per[k].items()},
            # the main metric of every weapon test, as WEAPONS cells: [value, lo, hi, n(, minutes)]
            "weapons": {s["id"]: {s["head"][0]: s["cells"][k][s["head"][0]]} for s in wpn["scen"]
                        if s["head"] and s["head"][0] in s["cells"].get(k, {})}}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--suite", default=S.DEFAULT)
    ap.add_argument("--results", type=Path, default=S.RESULTS)
    ap.add_argument("--html", type=Path, required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    html = a.html.read_text()
    if not BLOCK_RE.search(html):
        sys.exit(f"VERSIONS markers not found in {a.html}")
    data = build(html, a.suite, a.results)
    for k, v in data["netcodes"].items():
        missing = [m for m, x in v["metrics"].items() if not x or x.get("complete") is False]
        print(f"showcase-versions: {k} <- {v['was']}: {len(v['weapons'])} weapon tests" + (f", not measured: {', '.join(missing)}" if missing else ""))
    if not a.dry:
        text = ("/* VERSIONS:BEGIN generated by tools/netbench/showcase-versions.py */\n"
                f"const VERSIONS = {json.dumps(data, separators=(',', ':'), ensure_ascii=False)};\n/* VERSIONS:END */")
        a.html.write_text(BLOCK_RE.sub(lambda _: text, html, count=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

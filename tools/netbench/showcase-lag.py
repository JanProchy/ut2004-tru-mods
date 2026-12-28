#!/usr/bin/env python3
"""Puts the Lightning Gun lag test of the standard suite into the showcase page (docs/netbench-showcase.html,
const RAW: the Results ranking and the Lag test tab).

  showcase-lag.py [--suite NAME] [--results DIR] [--html FILE] [--dry]

A netcode whose lag part of the suite is complete (suite.py status) gets the suite's runs, the newest run of each
row (a new version: lineup "since" under the same key, "was" for a new package: the previous complete set, marked
outdated, until the new one is complete); the
others keep the runs the page has (older data, RAW.src says which). Lineup netcodes without any runs are left out. RAW.lineup carries the names, colours
and descriptions of lineup.json; RAW.netcodes lists every lineup netcode (author, version, suite coverage) for the
Netcodes tab. Run tuple: [netcode, aim, netem index, shooter moves, target index, tick, set id,
shots, unreg %, head shots, dropped head %, ghost %, snaps, measured seconds, scenario id, game seed, shooter and target ingress, ping ms, observed fps]."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suite as S  # noqa: E402
import tick_study  # noqa: E402

HTML = Path(__file__).resolve().parents[2] / "docs/netbench-showcase.html"
RAW_RE = re.compile(r"^const RAW = (\{.*\});$", re.M)
TEL = ("HIT", "FIX", "TOL", "UNREG", "REV", "GHOST", "MISS")



def highping_cov(suite: dict, cov: dict) -> dict:
    """The high-ping rows inside the suite's lag part ({done, total}): the page shows them under Network and the rest of
    the lag part under Hitreg, and both must add up to the suite's own coverage (the number ut-admin shows)."""
    rows = [r["id"] for r in suite["rows"] if r["part"] == "lag" and re.fullmatch(r"lag-[a-z]+-1[05]0-s\d+", r["id"])]
    return {"done": len(set(rows) - set(cov["lag"]["missing"])), "total": len(rows)}

def ensure_idx(lst: list, val: str) -> int:
    if val not in lst:
        lst.append(val)
    return lst.index(val)


def tuple_of(r: dict, raw: dict) -> list:
    res = r["result"]
    sm = res.get("smooth") or {}
    move = r["aim"] == "move"
    return [S.run_key(r), r["aim"], ensure_idx(raw["netems"], r.get("netem") or ""), 1 if r.get("move") else 0,
            ensure_idx(raw["targets"], r.get("target") or "bot"), int(r.get("tick") or 90), r["set_id"],
            res.get("shots") or 0, None if move else res.get("unreg_pct"), res.get("head_shots") or 0, res.get("head_lost_pct"),
            res.get("ghost_pct"), sm.get("snaps") if move else None, sm.get("secs") if move else None,
            r.get("scenario_id"), r.get("seed"), r.get("netem_in") or "", r.get("target_in") or "",
            res.get("ping_ms"), res.get("client_fps")]


def build(html: str, suite_name: str, results: Path) -> tuple[dict, list[str]]:
    raw = json.loads(RAW_RE.search(html).group(1))
    suite = S.load_suite(suite_name)
    lineup = S.suite_lineup(suite, S.load_lineup())   # a suite with its own netcode list has its own page
    # Keep the ranked scenario set independent of lineup visibility and optional studies.
    manifest = {}
    for r in suite["rows"]:
        if r["part"] != "lag" or r["netem_in"] or r["target_in"]:
            continue
        key = (r["aim"], r["netem"], int(bool(r["move"])), r["target"], r["tick"])
        manifest[key] = manifest.get(key, 0) + 1
    raw["ranked_lag"] = [[*key, repeats] for key, repeats in manifest.items()]
    idx = S.published_index(suite, results)
    cov = S.coverage(suite, lineup, idx)
    lag = [row["id"] for row in suite["rows"] if row["part"] == "lag"]
    suite120 = S.load_suite("std1-120") if suite_name == "std1" and (S.HERE / "suite-std1-120.txt").exists() else None
    idx120 = S.published_index(suite120, results) if suite120 else {}
    lag120 = {row["id"]: row for row in suite120["rows"] if row["part"] == "lag"} if suite120 else {}
    runs, src, log, tel_runs = [], {}, [], None
    for n in lineup:
        k = n["key"]
        mine, which = S.part_runs(suite, idx, n, "lag")
        if mine:
            runs += [[k, *tuple_of(r, raw)[1:]] for r in mine]   # an old package's runs (lineup "was") go under the new key
            when = sorted(r["_when"] for r in mine)
            src[k] = {"suite": suite["name"], "runs": len(mine), "from": when[0][:8], "to": when[-1][:8]}
            if which == "previous":
                src[k]["previous"] = n.get("was_version") or True
            if n.get("outdated"):
                src[k]["outdated"] = n["outdated"]   # ut-admin's Outdated switch: these results are marked outdated as they are
            if n.get("slug", "").startswith("trunet"):
                tel_runs = [r["result"].get("tel") or {} for r in mine]
                tru_key = k
            log.append(f"{n['name']}: {suite['name']}{' (previous version)' if which == 'previous' else ''} ({len(mine)} runs,"
                       f" now {cov[k]['lag']['done']}/{cov[k]['lag']['total']})")
        else:
            mine_old = [t for t in raw["runs"] if t[0] == k and t[5] == 90]
            # no runs of this key on the page yet: the old package's (lineup "was") runs, marked as the previous version
            prev = not mine_old and n.get("was")
            old = [[k, *t[1:]] for t in (mine_old or [t for t in raw["runs"] if prev and t[0] == n["was"] and t[5] == 90])]
            runs += old
            sets = sorted({t[6] for t in old})
            src[k] = {"suite": "older", "runs": len(old), "from": sets[0][:8] if sets else None, "to": sets[-1][:8] if sets else None}
            if prev and old:
                src[k]["previous"] = n.get("was_version") or True
            elif mine_old and (raw.get("src") or {}).get(k, {}).get("previous"):
                src[k]["previous"] = raw["src"][k]["previous"]   # kept runs were already the previous version
            log.append(f"{n['name']}: kept {len(old)} older runs ({cov[k]['lag']['done']}/{cov[k]['lag']['total']} of {suite['name']})")
        if suite120 and mine and which == "current":
            rows120 = [S.pick(idx120, n, rid) for rid, row in lag120.items()
                       if tick_study.matched_pair(row, idx, idx120, n)]
            if rows120:
                runs += [[k, *tuple_of(r, raw)[1:]] for r in rows120]
                log.append(f"  + {n['name']}: {len(rows120)} runs at 120 Hz (std1-120)")
    raw["runs"] = runs
    # Never attribute telemetry carried in an old page to today's lineup.
    for field in ("telV7", "v7Runs", "v7Source"):
        raw.pop(field, None)
    if tel_runs is not None:
        raw["v7Source"] = tru_key
        raw["telV7"] = {t: sum(int(x.get(t) or 0) for x in tel_runs) for t in TEL}
        raw["v7Runs"] = sum(1 for t in runs if t[0] == tru_key)
    raw["totalShots"] = sum(t[7] or 0 for t in runs)
    raw["totalRuns"] = len(runs)
    raw["src"] = src
    raw["suite"] = {"name": suite["name"], "map": suite.get("map", S.DEFAULT_MAP), "secs": suite["secs"], "lag": len(lag),
                    **{part: sum(1 for row in suite["rows"] if row["part"] == part) for part in ("weapons", "trust", "inbound")}}
    raw["lineup"] = [{**{f: n.get(f, "") for f in ("key", "name", "short", "principle", "version", "color", "tag", "desc")},
                      **{f: n[f] for f in ("was", "was_version", "pros", "cons") if n.get(f)}}
                     for n in lineup if src[n["key"]]["runs"]]
    # Netcodes tab: every lineup netcode with its version and how far the suite is, measured or not
    raw["netcodes"] = [{**{f: n.get(f, "") for f in ("key", "name", "short", "principle", "color", "author", "version", "source", "tag")},
                        **{f: n[f] for f in ("pros", "cons") if n.get(f)},
                        "cov": {**{p: {"done": cov[n["key"]][p]["done"], "total": cov[n["key"]][p]["total"],
                                       "last": cov[n["key"]][p]["last"]} for p in S.PARTS},
                                "highping": highping_cov(suite, cov[n["key"]])}} for n in lineup]
    # Netcodes tab: studies, the suites outside the standard one (every other suite-*.txt)
    raw.pop("open", None)   # their name in pages of 2026-12-13
    raw["studies"] = S.studies(lineup, results) if suite_name == S.DEFAULT else []
    for m in raw["studies"]:
        if m["name"] == "std1-120" and suite120:
            for n in lineup:
                if n["key"] in m["netcodes"] and not src[n["key"]].get("previous"):
                    m["netcodes"][n["key"]]["paired"] = tick_study.compare(lag120, idx, idx120, n)
        log.append(f"study: {m['name']} {m['done']}/{m['runs']}")
    return raw, log


def main(argv: list[str]) -> int:
    opt, it = {"--suite": S.DEFAULT, "--results": str(S.RESULTS), "--html": str(HTML)}, iter(argv[1:])
    dry = False
    for a in it:
        if a in opt:
            opt[a] = next(it)
        elif a == "--dry":
            dry = True
        else:
            print(__doc__)
            return 2
    html = Path(opt["--html"])
    s = html.read_text()
    raw, log = build(s, opt["--suite"], Path(opt["--results"]))
    print("\n".join(log), file=sys.stderr)
    if not dry:
        js = "const RAW = " + json.dumps(raw, separators=(",", ":"), ensure_ascii=False) + ";"
        html.write_text(RAW_RE.sub(lambda m: js, s, count=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

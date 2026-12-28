#!/usr/bin/env python3
"""Standard benchmark suite: the fixed runs every published netcode gets (docs/netbench/universal-benchmark.md,
"Standard suite"). Rows: suite-<name>.txt, netcodes: lineup.json.

  suite.py status [--suite NAME] [--results DIR]             coverage of every netcode of the suite
  suite.py studies [--results DIR]                           studies: coverage of every suite except std1
  suite.py files NETCODE [--only all|lag|weapons|missing] [--suite NAME] [--out DIR]
                                                             scenario files for matrix.sh (4 parts, run them at the same time)
  suite.py files all [--block ROWS] [--suite NAME] [--out DIR]
                                                             every netcode, row by row: all netcodes run a row before the next one
                                                             starts, in blocks of 10 rows (4 parts each). Finished runs are left out,
                                                             so the same command resumes a stopped re-test

NETCODE = lineup key or slug. Runs come from <results>/sets/*/status.json (default ~/netbench-results). A run counts for
a row when it is done with a result, its label ends with -<row id>, its netcode is the lineup key (package as status.py
stores it; mode stock = "stock"; mode game = TUS-style game type, its package from run.txt when the feed lacks it) and aim, netem, target, tick, weapon, seconds and game seed match the row.
Older feeds recover the seed from run.txt. The newest such run of each row is the one the page uses; a netcode's part is complete when every row
of it has a run. A lineup entry's "since" (run dir stamp, e.g. 20261205-1200: a new version under the same key) leaves
older runs out; until the new runs are complete the page keeps the previous complete set (part_runs).

Suite header lines: "# name:" and "# secs:" (required), "# map:" (default DM-Rankin; only runs on that map count), "# short:" (bar label), "# title:" and "# why:" (what the suite measures
beyond the standard one; shown on /netcode/), "# netcodes:" (space-separated keys; default: every lineup netcode). A key may be a
lineup.json "variants" entry (a lineup netcode's package under other server settings, e.g. UTCompv20__fleet); a
variant's coverage counts towards its "base" lineup netcode on the page. Every suite except std1 is a study:
tracked and shown on /netcode/ (Studies) with what is still missing, never part of the published ranking."""
import functools
import hashlib
import json
import os
import re
import shlex
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = Path(os.environ.get("OUT", Path.home() / "netbench-results"))
DEFAULT = "std1"
DEFAULT_MAP = "DM-Rankin"   # a suite without "# map:", and every status feed older than the map field
MOVE_AIMS = ("move", "duel", "duel-wall", "move-lift", "move-pad")
REVIEW_ONLY = ("ride", "ride2")       # suites run as review sets only: never a study on the public page
PARTS = ("lag", "weapons", "trust", "inbound")


# Client trust (lie-*): the oldest bench (TRUNetBench_t<N>, run.txt pb=) whose results mean the same as today's for that
# test. Results of older benches are never pooled or shown (showcase-lie.py, _scan_direct below); a semantic change of a
# lie test in NBMut/NBClient is one line here. t22 = first lying-client bench; t23 = lie-high target no longer jumps
# (NBMut.ApplyAim JumpChance=0: under t22 the ±time claim search could find the head higher in a jump arc) and lie-eye.
LIE_MIN_BENCH = {"head": 22, "body": 24, "wall": 22, "high": 23, "eye": 23}
# why a test's older results are left out (shown with the pending label); "" = generic text
LIE_CHANGE_NOTE = {"body": "aim advanced before server confirmation", "high": "target could jump"}


def bench_label(v: int) -> str:
    """23 -> "t23"; 0 (no / unparseable pb=) -> "unknown"."""
    return f"t{v}" if v else "unknown"


def lie_pending_label(aim_lie: str, excluded: list[int]) -> str:
    """Cell text for a lie test that has only results older than LIE_MIN_BENCH, e.g.
    "re-run pending (t22 data, target could jump)" or "re-run pending (unknown-bench data, needs t23+)"."""
    vs = sorted(set(excluded))
    src = "/".join(bench_label(v) for v in vs) + ("-bench" if vs == [0] else "")
    note = LIE_CHANGE_NOTE.get(aim_lie) if vs and all(v and v < LIE_MIN_BENCH.get(aim_lie, 0) for v in vs) else ""
    return f"re-run pending ({src} data, {note or 'needs t' + str(LIE_MIN_BENCH.get(aim_lie, '?')) + '+'})"


def bench_version(pb: str | None) -> int:
    """TRUNetBench_t23 -> 23; unknown / missing -> 0 (older than any test)."""
    m = re.fullmatch(r"TRUNetBench_t(\d+)", pb or "")
    return int(m.group(1)) if m else 0


def lie_bench_ok(aim_lie: str, pb: str | None) -> bool:
    """A lying-client result of this bench version counts for test aim_lie (head, high, body, wall, eye)."""
    return bench_version(pb) >= LIE_MIN_BENCH.get(aim_lie, 10 ** 6)


def row_part(rid: str) -> str:
    if rid.startswith("lag-"):
        return "lag"
    if rid.startswith("lie-"):
        return "trust"
    if rid.startswith(("in-", "net-")):   # net-*: the four matched connections per Network cell (network_rows.py)
        return "inbound"
    return "weapons"


def load_suite(name: str = DEFAULT) -> dict:
    path = HERE / f"suite-{name}.txt"
    head, rows = {}, []
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            k, _, v = line[1:].partition(":")
            if k.strip() in ("name", "secs", "short", "title", "why", "netcodes", "map") and v.strip():
                head[k.strip()] = v.strip()
            continue
        if not line.strip():
            continue
        f = shlex.split(line) + ["", "", ""]
        rows.append({"id": f[0], "aim": f[1], "netem": f[2], "seed": int(f[3]), "move": f[4], "target": f[5],
                     "tick": int(f[6]), "weapon": f[7], "netem_in": f[8], "target_in": f[9], "part": row_part(f[0])})
        if f[10]:   # column 11: the bench instance this row always runs on (ut-admin SuiteRow.bench)
            rows[-1]["bench"] = int(f[10])
    if head.get("name") != name or not head.get("secs"):
        raise SystemExit(f"{path}: header needs '# name: {name}' and '# secs: N'")
    return {"name": name, "secs": int(head["secs"]), "rows": rows, "short": head.get("short", ""), "map": head.get("map", DEFAULT_MAP), "title": head.get("title", ""), "why": head.get("why", ""),
            "netcodes": head.get("netcodes", "").split()}


META_OVERRIDE_FIELDS = ("name", "short", "color", "author", "version", "principle", "desc")


def canonical_lineup() -> list[dict]:
    return json.loads((HERE / "lineup.json").read_text())["netcodes"]


def load_lineup() -> list[dict]:
    items = canonical_lineup()
    meta_file = os.environ.get("NETCODE_META_FILE", "")
    if meta_file:
        try:
            ov = json.loads(Path(meta_file).read_text())
            if isinstance(ov, dict):
                for n in items:
                    patch = ov.get(n.get("key"))
                    if isinstance(patch, dict):
                        for f in META_OVERRIDE_FIELDS:
                            val = patch.get(f)
                            if isinstance(val, str) and val.strip():
                                n[f] = val.strip()
                        if patch.get("outdated"):   # the switch in ut-admin (Netcodes): the reason, or True without one
                            n["outdated"] = patch["outdated"]
        except (OSError, ValueError):
            pass
    return items


def publication_lineup(html: Path, suite: dict | None = None) -> list[dict]:
    """Follow the lag stage's package snapshot even if a run finishes mid-build. With a suite: the netcodes of its page."""
    lineup = suite_lineup(suite, load_lineup()) if suite else load_lineup()
    raw = re.search(r"^const RAW = (\{.*\});$", html.read_text(), re.M)
    if not raw:
        raise ValueError("Missing RAW data in the benchmark page")
    sources = json.loads(raw[1]).get("src", {})
    for n in lineup:
        if not sources.get(n["key"], {}).get("previous"):
            continue
        if n.get("was"):
            n["display_key"] = n["was"]
        elif n.get("since"):
            n["display_before"] = n["since"]   # same key rebuilt: the runs older than the cutoff
    return lineup


def load_variants() -> list[dict]:
    """lineup.json "variants": a lineup netcode's package under other server settings (netcodes/<key>.ini), run by
    study suites only and never published as a netcode of its own. Fields as a lineup entry, plus "base"."""
    return json.loads((HERE / "lineup.json").read_text()).get("variants", [])


def for_suite(n: dict, name: str | None) -> dict:
    """A lineup entry as one suite shows it: "suites": {name: {"was", "was_version"}} replaces the entry's own
    predecessor where that suite last measured another version."""
    return {**{k: v for k, v in n.items() if k != "suites"}, **n.get("suites", {}).get(name, {})}


def suite_lineup(suite: dict, lineup: list[dict]) -> list[dict]:
    """The netcodes a suite runs on: its "# netcodes:" keys (lineup entries or variants), else the whole lineup."""
    lineup = [for_suite(n, suite.get("name")) for n in lineup]
    if not suite.get("netcodes"):
        return lineup
    by_key = {n["key"]: n for n in lineup + load_variants()}
    unknown = [k for k in suite["netcodes"] if k not in by_key]
    if unknown:
        raise SystemExit(f"suite {suite['name']}: unknown netcodes {unknown} (lineup.json netcodes or variants)")
    return [by_key[k] for k in suite["netcodes"]]


def suite_names() -> list[str]:
    return sorted(p.stem.removeprefix("suite-") for p in HERE.glob("suite-*.txt"))


def catalogs() -> list[dict]:
    """Use the same unmodified manifest for scenario import and evidence sync."""
    lineup = canonical_lineup()
    return [dict(sd, lineup=suite_lineup(sd, lineup), lie_min_bench=LIE_MIN_BENCH)
            for sd in map(load_suite, suite_names())]


def studies(lineup: list[dict], results: Path = RESULTS) -> list[dict]:
    """Every suite except the standard one, with its coverage per lineup netcode (a variant counts towards its base):
    [{name, short, title, why, secs, runs, done, requires, netcodes: {lineup key: {done, total, last}}}]. For /netcode/ and suite.py studies."""
    out = []
    for name in suite_names():
        if name == DEFAULT or name in REVIEW_ONLY:
            continue
        suite = load_suite(name)
        ncs = suite_lineup(suite, lineup)
        cov = coverage(suite, ncs, published_index(suite, results))
        per = {}
        for n in ncs:
            c = per.setdefault(n.get("base") or n["key"], {"done": 0, "total": 0, "last": None})
            for part in PARTS:
                pc = cov[n["key"]][part]
                c["done"] += pc["done"]
                c["total"] += pc["total"]
                if pc["last"] and (not c["last"] or pc["last"] > c["last"]):
                    c["last"] = pc["last"]
        out.append({"name": name, "short": suite["short"] or name, "title": suite["title"] or name, "why": suite["why"], "secs": suite["secs"],
                    "runs": sum(c["total"] for c in per.values()), "done": sum(c["done"] for c in per.values()),
                    "requires": sorted(set(per).union(n["key"] for n in ncs)), "netcodes": per})
    return out


def netcode(lineup: list[dict], which: str) -> dict:
    for n in lineup:
        if which in (n["key"], n["slug"]):
            return n
    raise SystemExit(f"unknown netcode {which!r} (lineup.json keys or slugs: {', '.join(n['slug'] for n in lineup)})")


def run_key(r: dict) -> str:
    if r.get("mode") == "stock":
        return "stock"
    if r.get("mode") == "game" and not r.get("package") and r.get("dir"):
        # status feeds before game mode support stored no package for game runs: the run's own record has it
        try:
            info = parse_run_txt(Path(r["dir"]) / "run.txt")
        except OSError:
            return ""
        return key_from_info(info) if info.get("mode") == "game" and info.get("pu") else ""
    return r.get("package", "")


def run_bench(r: dict) -> str:
    """Bench package of a status-feed run: r["bench"] (status.py, from run.txt pb=), else pb= of <dir>/run.txt."""
    if r.get("bench") or r.get("pb"):
        return str(r.get("bench") or r["pb"])
    d = r.get("dir")
    if d:
        try:
            m = re.search(r"\bpb=(\S+)", (Path(d) / "run.txt").read_text(errors="replace"))
            if m:
                return m.group(1)
        except OSError:
            pass
    return ""


def matches(r: dict, row: dict, secs: int, *, check_bench=True) -> bool:
    label = str(r.get("label", "")).split(" ")[0]
    # trust rows: only runs of a bench whose lie test means what today's does (LIE_MIN_BENCH)
    if check_bench and row["aim"].startswith("lie-") and not lie_bench_ok(row["aim"][4:], run_bench(r)):
        return False
    return (label.endswith("-" + row["id"]) and r.get("aim") == row["aim"] and (r.get("netem") or "") == row["netem"]
            and (r.get("target") or "bot") == row["target"] and int(r.get("tick") or 90) == row["tick"]
            and (r.get("weapon") or "lg") == row["weapon"] and str(r.get("move") or "") == row["move"]
            and (r.get("netem_in") or "") == (row.get("netem_in") or "")
            and (r.get("target_in") or "") == (row.get("target_in") or "")
            and int(r.get("secs") or 0) == secs and str(r.get("seed")) == str(row["seed"]))


def parse_run_txt(p: Path) -> dict:
    """run.sh writes space-separated key=value fields. Network profiles contain spaces."""
    return dict(re.findall(r"(?:^|[ \t])(\w+)=(.*?)(?=[ \t]+\w+=|$)", p.read_text(errors="replace"), re.M))


def key_from_info(info: dict) -> str:
    if info.get("mode") == "stock" or not info.get("pu"):
        return "stock"
    pu = info["pu"]
    if "." in pu:
        pkg, rest = pu.split(".", 1)
        suf = ("__" + rest.split("__", 1)[1]) if "__" in rest else ""
        return pkg + suf
    return pu


def reference_slots(base, accepted):
    return {**base, **accepted}


def review_status(status: dict) -> bool:
    """A review or private set: shown on its own, never pooled into references, coverage or comparisons.
    Only original feed metadata can classify a review. Label guesses can change after edits. Any scenario name
    starting with review- counts, so a new kind of review batch cannot become reference data by default."""
    scenario = status.get("scenario")
    name = str(scenario.get("name") or "") if isinstance(scenario, dict) else ""
    return bool(status.get("review") or status.get("no_feed") or name.strip().lower().startswith("review-"))


def direct_runs(suite, dirs, ids, since="", *, isolated=False):
    """Read only manifest-matching disk runs. Yield obsolete benches too, for pending notices."""
    rows = {r["id"]: r for r in suite["rows"] if r["id"] in ids}
    if not rows:
        return
    for root in dirs:
        excluded = set()
        for status in (root / "sets").glob("*/status.json"):
            try:
                st = json.loads(status.read_text())
            except (OSError, ValueError):
                continue
            if review_status(st) and not isolated:
                excluded.update(Path(r["dir"]).name for r in st.get("runs", []) if isinstance(r, dict) and r.get("dir"))
        for rp in sorted(root.rglob("result.json")):
            d = rp.parent
            if d.name < since or d.name in excluded:
                continue
            try:
                info = parse_run_txt(d / "run.txt")
                # scen-lie-weapons uses a weapon-specific suffix for the same std1 LG seed.
                # Only this alias is equivalent. Seed 2 remains a separate experiment.
                label = re.sub(r"-lie-(body|high|head)-lg-s1$", r"-lie-\1-jit", info.get("label", ""))
                info["label"] = label
                rid = next((i for i in rows if label.endswith("-" + i)), None)
                if not rid or info.get("mode") not in ("stock", "newnet", "game"):
                    continue
                if info["mode"] != "stock" and not info.get("pu"):
                    continue
                if not all(info.get(k) for k in ("seed", "tick", "weapon", "target", "map", "fps", "netspeed")):
                    continue
                if (info["map"], info["fps"], info["netspeed"]) != (suite.get("map", DEFAULT_MAP), "120", "25000"):
                    continue
                if not matches(info, rows[rid], suite["secs"], check_bench=False):
                    continue
                # a row with a fixed bench instance (Network draws) counts only when it ran there
                if rows[rid].get("bench") and info.get("bench_instance") != str(rows[rid]["bench"]):
                    continue
                res = json.loads(rp.read_text())
            except (OSError, ValueError):
                continue
            if not isinstance(res, dict):
                continue
            if info["aim"].startswith("lie-") and res.get("aim_lie") != info["aim"][4:]:
                continue
            if info["aim"] in MOVE_AIMS:
                if not (res.get("smooth") or {}).get("secs"):
                    continue
            elif not res.get("shots"):
                continue
            if info["aim"] in ("body", "head", "lift-body", "lift-head") and res.get("hits") is None:
                continue
            if info["aim"] in ("head", "lift-head") and (not res.get("head_shots") or res.get("head_lost_pct") is None):
                continue
            if info["aim"] == "miss" and res.get("ghost_pct") is None:
                continue
            yield key_from_info(info), rid, d, info, res


def paired_lie(res):
    """Only paired outcomes have a common denominator for the table and gap curve."""
    bins = (res.get("w") or {}).get("lie_bins") or {}
    if not isinstance(bins, dict) or not bins:
        return False
    for gap, b in bins.items():
        if not gap.isdecimal() or not isinstance(b, dict):
            return False
        if not all(isinstance(b.get(k), int) for k in ("heads", "hits", "shots")):
            return False
        if not 0 <= b["heads"] <= b["hits"] <= b["shots"]:
            return False
    total = sum(b["shots"] for b in bins.values())
    if res.get("aim_lie") == "body":
        # An absent server confirmation can stall the client. A normal 240 s
        # run has at least 150 trials, with two per gap per complete block.
        pairing = res["w"].get("pairing") or {}
        if pairing.get("method") != "server-ack" or pairing.get("pairs") != total:
            return False
        if total < 100 or res["shots"] - total not in (0, 1):
            return False
        if set(bins) != {"5", "8", "13", "25", "50", "100"}:
            return False
        if any(not 2 * (total // 12) <= b["shots"] <= 2 * (total // 12) + 2 for b in bins.values()):
            return False
    return 0 < total <= res["shots"]


def publication_runs(sd, dirs, ids, since):
    pinned = [root for root in dirs if (root/'published'/(sd['name']+'.json')).exists()]
    if not pinned:
        yield from direct_runs(sd, dirs, ids, since)
        return
    if len(dirs) != 1:
        raise ValueError('cannot mix a pinned publication with other archives')
    for (key,rid),runs in published_index(sd,pinned[0]).items():
        run = runs[-1]
        if rid in ids and run['_when'] >= since:
            yield key,rid,Path(run['dir']),run,run['result']


def selected_runs(dirs, ids, since, lineup, old=None, suite=None):
    """Newest eligible result of the suite (default std1) per netcode and row, respecting the version cutoff."""
    aliases = {n.get("display_key", n["key"]): n["key"] for n in lineup}
    cutoffs = {n["key"]: "" if n.get("display_key") or n.get("display_before") else n.get("since", "") for n in lineup}
    before = {n["key"]: n["display_before"] for n in lineup if n.get("display_before")}
    latest = {}
    for key, rid, d, info, res in publication_runs(suite or load_suite(), dirs, ids, since):
        key = aliases.get(key)
        if key not in cutoffs or d.name < cutoffs[key] or (key in before and d.name >= before[key]):
            continue
        if info["aim"].startswith("lie-"):
            test = res["aim_lie"]
            if not lie_bench_ok(test, info.get("pb")):
                if old is not None and info["weapon"] == "lg":
                    old.setdefault((key, test), []).append(bench_version(info.get("pb")))
                continue
            if not paired_lie(res):
                continue
        slot = (key, rid)
        if slot not in latest or d.name > latest[slot][0]:
            latest[slot] = (d.name, info, res)
    return latest


def direct_row(row):
    return row["part"] in ("trust", "inbound") or (row["part"] == "lag" and bool(row.get("netem_in")))


def _scan_direct(suite: dict, results: Path, out: dict, set_ids: dict) -> None:
    ids = {r["id"] for r in suite["rows"] if direct_row(r)}
    for key, rid, d, info, res in direct_runs(suite, [results], ids):
        when = d.name[:15]
        if info["aim"].startswith("lie-") and (not lie_bench_ok(res["aim_lie"], info.get("pb")) or not paired_lie(res)):
            continue
        out.setdefault((key, rid), []).append({
            **info, "package": key if key != "stock" else "", "dir": str(d), "result": res,
            "set_id": set_ids.get(d.name) or when, "_when": when, "scenario_id": rid, "seed": int(info["seed"]),
        })


def index(suite: dict, results: Path = RESULTS) -> dict:
    if not suite.get('name'):
        return ordinary_index(suite, results)
    return published_index(suite,results)


def ordinary_index(suite: dict, results: Path) -> dict:
    """Core lag and weapons from sets, trust and network from validated disk records, oldest first."""
    by_id = {row["id"]: row for row in suite["rows"]}
    out, set_ids = {}, {}
    for f in sorted((results / "sets").glob("*/status.json")):
        try:
            st = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if review_status(st):
            continue
        for r in st.get("runs", []):
            if not (isinstance(r, dict) and r.get("state") == "done" and isinstance(r.get("result"), dict)):
                continue
            label = str(r.get("label", "")).split(" ")[0]
            rid = next((label[i + 1:] for i in range(len(label)) if label[i] == "-" and label[i + 1:] in by_id), None)
            # Match the raw records selected by the network and trust publishers.
            if rid and direct_row(by_id[rid]):
                set_ids[Path(r.get("dir") or "").name] = st.get("set_id")
                continue
            if rid and "seed" not in r:
                # Old status feeds omitted the game seed. Recover it from the actual run.
                try:
                    seed = int(parse_run_txt(Path(r["dir"]) / "run.txt")["seed"])
                except (KeyError, OSError, TypeError, ValueError):
                    continue
                r = {**r, "seed": seed}
            if rid and (r.get("map") or DEFAULT_MAP) == suite.get("map", DEFAULT_MAP) and matches(r, by_id[rid], suite["secs"]):
                out.setdefault((run_key(r), rid), []).append({**r, "scenario_id": rid, "set_id": st.get("set_id"), "_when": Path(r.get("dir") or "").name[:15]})
    _scan_direct(suite, results, out, set_ids)
    for runs in out.values():
        runs.sort(key=lambda r: r["_when"])
    return out


def pick(idx: dict, n: dict, rid: str, before: str = "") -> dict | None:
    """The newest run of row rid for netcode n that counts (not older than n["since"]); before: the newest older one."""
    for r in reversed(idx.get((n["key"], rid), [])):
        if (r["_when"] < before) if before else (r["_when"] >= n.get("since", "")):
            return r
    return None


NETWORK_STUDY = {"std1": HERE / "network-study.json"}   # suites whose Network was first measured by a study outside them


def is_network_row(rid: str) -> bool:
    return rid.startswith("net-")


def network_source(suite: dict, idx: dict) -> str:
    """Where a suite's page takes Network from: "suite" (its own net-* rows, network_rows.py), "study" or "" (neither).
    A suite with a study (std1: cal7) stays on it until every netcode the study covers (its key, or the package it
    replaced, "was") has one version with every run of the suite, Network rows included: the current one, or the
    previous one the page would show meanwhile (part_runs). So the page switches exactly when nothing it shows needs
    the study any more, and a later new version does not switch it back. The two sources come from different bench
    builds and never share a ranking. publish.sh decides once per page and hands the answer to every stage
    (NETBENCH_NETWORK_SOURCE), so a run that finishes mid-build cannot split them."""
    fixed = os.environ.get("NETBENCH_NETWORK_SOURCE", "")
    if fixed:
        return fixed
    rows = [row["id"] for row in suite["rows"]]
    if suite.get("name") not in NETWORK_STUDY:
        return "suite" if any(is_network_row(rid) for rid in rows) else ""
    if not any(is_network_row(rid) for rid in rows):
        return "study"
    studied = study_keys(suite["name"])
    for n in suite_lineup(suite, canonical_lineup()):
        if n["key"] not in studied and n.get("was") not in studied:
            continue
        if not (all(pick(idx, n, rid) for rid in rows)
                or (n.get("was") and all(pick(idx, {"key": n["was"]}, rid) for rid in rows))
                or (n.get("since") and all(pick(idx, n, rid, before=n["since"]) for rid in rows))):
            return "study"
    return "suite"


@functools.lru_cache(maxsize=None)
def study_keys(name: str) -> frozenset:
    return frozenset(json.loads(NETWORK_STUDY[name].read_text())["measured"])


def part_runs(suite: dict, idx: dict, n: dict, part: str) -> tuple[list[dict] | None, str]:
    """The runs the page shows for a part: the current ones when complete, else the previous version's complete set
    (n["since"]: older runs of the same key; n["was"]: the old package's runs), else None."""
    rows = [row["id"] for row in suite["rows"] if row["part"] == part]
    whole = [row["id"] for row in suite["rows"]]
    unstudied = False
    if network_source(suite, idx) == "study":
        # The page still takes Network from the study: the suite's Network rows are no reason to show a previous
        # version. A package the study never measured cannot be shown as current (it would have no Network and the
        # publication would stop): it waits as the previous one, or off the page, until the page switches.
        whole = [rid for rid in whole if not is_network_row(rid)]
        rows = [rid for rid in rows if not is_network_row(rid)]
        unstudied = n["key"] not in study_keys(suite["name"])
        if unstudied and not n.get("was"):
            return None, ""
    # A composite must never mix packages. Lag chooses once, the later
    # stages use its snapshot while coverage keeps tracking the new key.
    if n.get("display_key") or (n.get("was") and (unstudied or (part == "lag" and
                                                                 not all(pick(idx, n, rid) for rid in whole)))):
        prev = [pick(idx, {"key": n["was"]}, rid) for rid in rows]
        if all(prev):
            return prev, "previous"
    if unstudied:
        return None, ""
    # The same for a rebuilt package under its old key ("since" without "was").
    if n.get("display_before") or (part == "lag" and n.get("since") and not n.get("was") and
                                   not all(pick(idx, n, rid) for rid in whole)):
        prev = [pick(idx, n, rid, before=n["since"]) for rid in rows]
        if all(prev):
            return prev, "previous"
    cur = [pick(idx, n, rid) for rid in rows]
    if all(cur):
        return cur, "current"
    if n.get("since"):
        prev = [pick(idx, n, rid, before=n["since"]) for rid in rows]
        if all(prev):
            return prev, "previous"
    if n.get("was"):
        prev = [pick(idx, {"key": n["was"]}, rid) for rid in rows]
        if all(prev):
            return prev, "previous"
    return None, ""


def coverage(suite: dict, lineup: list[dict], idx: dict) -> dict:
    cov = {}
    for n in lineup:
        c = {}
        for part in PARTS:
            rows = [row["id"] for row in suite["rows"] if row["part"] == part]
            have = [r for r in (pick(idx, n, rid) for rid in rows) if r]
            c[part] = {"done": len(have), "total": len(rows), "missing": [rid for rid in rows if not pick(idx, n, rid)],
                       "first": min((h["_when"] for h in have), default=None), "last": max((h["_when"] for h in have), default=None)}
        cov[n["key"]] = c
    return cov


def complete(cov: dict, key: str, part: str) -> bool:
    c = cov.get(key, {}).get(part)
    return bool(c) and c["done"] == c["total"]


def scenario_rows(suite: dict, n: dict, only: str = "all", idx: dict | None = None) -> list[dict]:
    """The suite's rows for netcode n as scenario rows (the columns of a scenario file / ut-admin ScenarioRow)."""
    rows = suite["rows"]
    if only in PARTS:
        rows = [r for r in rows if r["part"] == only]
    elif only == "missing":
        rows = [r for r in rows if not pick(idx or {}, n, r["id"])]
    elif only != "all":
        raise SystemExit(f"--only: all, {', '.join(PARTS)} or missing, not {only!r}")
    return [{"label": f"{n['slug']}-{r['id']}", "mode": n["mode"], "aim": r["aim"], "netem": r["netem"], "seed": r["seed"],
             "package": n["package"] if n["mode"] != "stock" else "", "move": r["move"], "target": r["target"],
             "tick": r["tick"], "weapon": r["weapon"], "netem_in": r.get("netem_in", ""), "target_in": r.get("target_in", "")} for r in rows]


def split(rows: list, parts: int = 4) -> list[list]:
    """Round robin over the bench instances: every part gets the same mix of lag and weapon rows."""
    return [p for p in (rows[k::parts] for k in range(parts)) if p]


def interleave(suite: dict, lineup: list[dict], idx: dict, block: int = 10, parts: int = 4) -> list[list[list[dict]]]:
    """Blocks of matrix.sh parts with every missing run, row by row over all netcodes, so a half-finished re-test has
    the same rows for everyone. The instance moves on by one with every row: no netcode always runs on the same one."""
    out = []
    ids = [r["id"] for r in suite["rows"]]
    by_run = {(n["key"], rid): s for n in lineup for rid, s in zip(ids, scenario_rows(suite, n))}
    for start in range(0, len(ids), block):
        part = [[] for _ in range(parts)]
        for i, rid in enumerate(ids[start:start + block], start):
            for k, n in enumerate(lineup):
                if not pick(idx, n, rid):
                    part[(i + k) % parts].append(by_run[n["key"], rid])
        if any(part):
            out.append(part)
    return out


def scenario_file(rows: list[dict], title: str) -> str:
    q = lambda v: shlex.quote(str(v)) if str(v) else '""'  # noqa: E731
    cols = ("label", "mode", "aim", "netem", "seed", "package", "move", "target", "tick", "weapon", "netem_in", "target_in")
    return "\n".join([f"# {title}", "# " + "  ".join(cols)] + ["  ".join(q(r.get(c, "")) for c in cols) for r in rows]) + "\n"


def contribution(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def verified_runs(sd, results, reviews, *, selectable=False):
    rows = {r['id']:r for r in sd['rows']}
    lineup = {n['key']: n for n in suite_lineup(sd, canonical_lineup())}
    for root in [results, *sorted(reviews.glob('*/*'))]:
        private = root != results
        if private and not (root/'sets').is_dir():
            continue
        status = {}
        for f in sorted((root/'sets').glob('*/status.json')):
            try:
                st = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            # Study grants reuse the review archive. Only real reference reviews can be selected.
            scenario = st.get('scenario')
            if private and selectable and isinstance(scenario, dict) and str(scenario.get('rev')).startswith('study-'):
                continue
            if review_status(st) != private or st.get('no_feed'):
                continue
            if private and (st.get('job'),st.get('attempt')) != (root.parent.name,root.name):
                continue
            for r in st.get('runs',[]):
                if isinstance(r,dict) and r.get('dir'):
                    status[Path(r['dir']).name] = st,r
        for key,rid,d,info,res in direct_runs(sd,[root],rows,isolated=private):
            st,r = status.pop(d.name, ({},{}))
            if (private or not direct_row(rows[rid])) and not st:
                continue
            error = None
            n = lineup.get(key)
            if (not n or info['mode'] != n['mode'] or (key != 'stock' and info.get('pu') != n['package'])):
                error = 'package or mode mismatch'
            elif st and r.get('state') != 'done':
                error = 'run not completed'
            elif not bench_version(info.get('pb')):
                error = 'missing bench methodology'
            elif info['aim'].startswith('lie-') and (not lie_bench_ok(res['aim_lie'],info['pb']) or not paired_lie(res)):
                error = 'unverified trust trials'
            when = d.name[:15]
            if not re.fullmatch(r'\d{8}-\d{6}',when):
                continue
            set_id = st.get('set_id') or when
            record = dict(netcode=key,row=rid,stamp=when,directory=d.name,set_id=set_id,
                          bench=info.get('pb',''),result=res,job=st.get('job'),attempt=st.get('attempt'),
                          run=r.get('run'),review=private,error=error,raw=contribution(info),
                          profile={k:info.get(k,'') for k in ('fps','netspeed','nb_url','utc_extra')})
            yield record, dict(info,package=key if key != 'stock' else '',dir=str(d),result=res,set_id=set_id,
                               _when=when,scenario_id=rid,seed=int(info['seed']))

        # A finished feed row can explain a rejected slot, never prove a valid one.
        for directory,(st,r) in status.items():
            if r.get('state') not in ('done','failed') or not re.fullmatch(r'\d{8}-\d{6}',directory[:15]):
                continue
            if (r.get('map') or DEFAULT_MAP) != sd['map']:
                continue
            rid = next((rid for rid,row in rows.items() if matches(r,row,sd['secs'],check_bench=False)),None)
            if rid:
                yield dict(netcode=run_key(r),row=rid,stamp=directory[:15],directory=directory,
                           set_id=st.get('set_id') or directory[:15],bench=r.get('bench') or '',result={},
                           job=st.get('job'),attempt=st.get('attempt'),run=r.get('run'),review=private,
                           error='missing or invalid raw evidence',raw='',profile={}), None


def archive_evidence(sd, results, reviews):
    return [record for record,_ in verified_runs(sd,results,reviews)]


def selected_index(sd, results, reviews, selection):
    if not selection.get('revision') or not isinstance(selection.get('slots'),dict):
        raise ValueError('missing selection revision')
    base, accepted = {}, {}
    for record,run in verified_runs(sd,results,reviews,selectable=True):
        pair = record['netcode'],record['row']
        key = ':'.join(pair)
        if not record['error'] and selection['slots'].get(key) == contribution(record):
            selected = accepted if record['review'] else base
            selected[pair] = [run]
    chosen = reference_slots(base, accepted)
    if len(chosen) != len(selection['slots']):
        raise ValueError('missing or changed selected evidence')
    return chosen


def reference_index(sd, results, reviews=None):
    manifest = results/'references'/(sd['name']+'.json')
    if not manifest.exists():
        return ordinary_index(sd,results)
    return selected_index(sd,results,reviews or results.parent/'netbench-reviews',json.loads(manifest.read_text()))


def published_index(sd, results, reviews=None):
    manifest = results/'published'/(sd['name']+'.json')
    if not manifest.exists():
        # No frozen publication: the ordinary archive, but a slot of a current lineup netcode needs the same verified
        # evidence ut-admin counts (same netcode, row and run directory), so a run the admin calls invalid is not done
        # on the page. Runs of a retired package (lineup "was") stay: they are history, not coverage. Accepted review
        # runs still wait for a publication.
        reviews = reviews or results.parent/'netbench-reviews'
        current = {n['key'] for n in suite_lineup(sd, canonical_lineup())}
        valid = {(r['netcode'],r['row'],r['directory']) for r,_ in verified_runs(sd,results,reviews)
                 if not r['error'] and not r['review']}
        kept = {(key,rid): [run for run in runs
                            if key not in current or (key,rid,Path(run.get('dir') or '').name) in valid]
                for (key,rid),runs in ordinary_index(sd,results).items()}
        return {slot: runs for slot,runs in kept.items() if runs}
    return selected_index(sd,results,reviews or results.parent/'netbench-reviews',json.loads(manifest.read_text()))


def sync_coverage(results: Path = RESULTS) -> int:
    """Push authoritative runner coverage for all suite-*.txt to ut-admin (/api/runner/coverage)."""
    url = os.environ.get("UT_ADMIN_URL", "").rstrip("/")
    tok_f = Path(os.environ.get("RUNNER_TOKEN_FILE", Path.home() / ".config/ut-netbench/runner_token"))
    if not url or not tok_f.exists():
        print("suite sync: UT_ADMIN_URL or runner_token not configured, skipping", file=sys.stderr)
        return 0
    payload, evidence = {}, {}
    definitions = catalogs()
    for sd in definitions:
        name = sd['name']
        payload[name] = {}
        evidence[name] = archive_evidence(sd,results,results.parent/'netbench-reviews')
    data = json.dumps(dict(suites=payload,catalogs=definitions,evidence=evidence,excludes_reviews=True),
                      allow_nan=False).encode()
    req = urllib.request.Request(
        f"{url}/api/runner/coverage",
        data=data,
        method="POST",
        headers={"Authorization": f"Bearer {tok_f.read_text().strip()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.loads(r.read().decode())
    for name in payload:
        selection = res['references'][name]
        path = results/'references'/(name+'.json')
        path.parent.mkdir(exist_ok=True)
        pending = path.with_suffix('.pending')
        pending.write_text(json.dumps(selection))
        pending.replace(path)
    print(f"suite sync: pushed {', '.join(res.get('suites') or [])} to {url}")
    return 0


def main(argv: list[str]) -> int:
    opt, args, it = {"--suite": DEFAULT, "--only": "all", "--results": str(RESULTS), "--out": ".", "--block": "10"}, [], iter(argv[1:])
    for a in it:
        if a in opt:
            opt[a] = next(it)
        elif a.startswith("-"):
            print(__doc__)
            return 2
        else:
            args.append(a)
    if not args or args[0] not in ("status", "files", "sync", "studies", "open", "network-source") or (args[0] == "files" and len(args) != 2):
        print(__doc__)
        return 2
    if args[0] == "sync":
        return sync_coverage(Path(opt["--results"]))
    if args[0] in ("studies", "open"):   # "open": the name of 2026-12-13
        lineup = load_lineup()
        names = {n["key"]: n["name"] for n in lineup}
        for m in studies(lineup, Path(opt["--results"])):
            print(f"{m['name']}: {m['title']}: {m['done']}/{m['runs']} runs of {m['secs']} s")
            for k, c in m["netcodes"].items():
                print(f"  {names.get(k, k):<22} {c['done']:>3}/{c['total']:<3}" + (f" (last {c['last'][:8]})" if c["last"] else ""))
        return 0
    suite = load_suite(opt["--suite"])
    if args[0] == "network-source":   # publish.sh: decided once per page from what the page counts
        print(network_source(suite, published_index(suite, Path(opt["--results"]))))
        return 0
    lineup = suite_lineup(suite, load_lineup())
    idx = reference_index(suite, Path(opt["--results"]))
    if args[0] == "status":
        cov = coverage(suite, lineup, idx)
        print(f"suite {suite['name']}: {len(suite['rows'])} runs of {suite['secs']} s per netcode")
        for n in lineup:
            c = cov[n["key"]]
            cells = [f"{p} {c[p]['done']:>3}/{c[p]['total']:<3}" + (f" ({c[p]['first'][:8]}–{c[p]['last'][:8]})" if c[p]['last'] else "")
                     for p in PARTS]
            print(f"  {n['name']:<22} {'   '.join(cells)}")
        return 0
    if args[1] == "all":
        blocks = interleave(suite, lineup, idx, int(opt["--block"]))
        for b, parts in enumerate(blocks, 1):
            for k, part in enumerate(parts, 1):
                p = Path(opt["--out"]) / f"{suite['name']}-all-{b:02d}-{k}.txt"
                p.write_text(scenario_file(part, f"{suite['name']} all netcodes, block {b}/{len(blocks)} part {k}/{len(parts)}"))
        print(f"{len(blocks)} blocks, {sum(len(p) for b in blocks for p in b)} runs")
        return 0
    n = netcode(lineup, args[1])
    rows = scenario_rows(suite, n, opt["--only"], idx)
    if not rows:
        print(f"{n['name']}: nothing to run ({opt['--only']})", file=sys.stderr)
        return 0
    parts = split(rows)
    for k, part in enumerate(parts, 1):
        p = Path(opt["--out"]) / f"{suite['name']}-{n['slug']}-{k}.txt"
        p.write_text(scenario_file(part, f"{suite['name']} {n['name']} ({opt['--only']}) part {k}/{len(parts)}"))
        print(p)
    print(f"run: for k in 1..{len(parts)}: BENCH_INSTANCE=k NB_MAP={suite['map']} bash matrix.sh {suite['secs']} <part k>  (all at the same time)",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

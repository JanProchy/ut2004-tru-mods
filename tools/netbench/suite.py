#!/usr/bin/env python3
"""Standard benchmark suite: the fixed runs every published netcode gets (docs/netbench/universal-benchmark.md,
"Standard suite"). Rows: suite-<name>.txt, netcodes: lineup.json.

  suite.py status [--suite NAME] [--results DIR]             coverage of every lineup netcode
  suite.py files NETCODE [--only all|lag|weapons|missing] [--suite NAME] [--out DIR]
                                                             scenario files for matrix.sh (4 parts, run them at the same time)

NETCODE = lineup key or slug. Runs come from <results>/sets/*/status.json (default ~/netbench-results). A run counts for
a row when it is done with a result, its label ends with -<row id>, its netcode is the lineup key (package as status.py
stores it; mode stock = "stock") and aim, netem, target, tick, weapon and seconds equal the row's (seed too when the
feed has it). The newest such run of each row is the one the page uses; a netcode's part is complete when every row
of it has a run. A lineup entry's "since" (run dir stamp, e.g. 20261205-1200: a new version under the same key) leaves
older runs out; until the new runs are complete the page keeps the previous complete set (part_runs)."""
import json
import os
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = Path(os.environ.get("OUT", Path.home() / "netbench-results"))
DEFAULT = "std1"
PARTS = ("lag", "weapons", "trust", "inbound")


def row_part(rid: str) -> str:
    if rid.startswith("lag-"):
        return "lag"
    if rid.startswith("lie-"):
        return "trust"
    if rid.startswith("in-"):
        return "inbound"
    return "weapons"


def load_suite(name: str = DEFAULT) -> dict:
    path = HERE / f"suite-{name}.txt"
    head, rows = {}, []
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            k, _, v = line[1:].partition(":")
            if k.strip() in ("name", "secs") and v.strip():
                head[k.strip()] = v.strip()
            continue
        if not line.strip():
            continue
        f = shlex.split(line) + ["", ""]
        rows.append({"id": f[0], "aim": f[1], "netem": f[2], "seed": int(f[3]), "move": f[4], "target": f[5],
                     "tick": int(f[6]), "weapon": f[7], "netem_in": f[8], "target_in": f[9], "part": row_part(f[0])})
    if head.get("name") != name or not head.get("secs"):
        raise SystemExit(f"{path}: header needs '# name: {name}' and '# secs: N'")
    return {"name": name, "secs": int(head["secs"]), "rows": rows}


META_OVERRIDE_FIELDS = ("name", "short", "color", "author", "version", "principle", "desc")


def load_lineup() -> list[dict]:
    items = json.loads((HERE / "lineup.json").read_text())["netcodes"]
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
        except (OSError, ValueError):
            pass
    return items


def netcode(lineup: list[dict], which: str) -> dict:
    for n in lineup:
        if which in (n["key"], n["slug"]):
            return n
    raise SystemExit(f"unknown netcode {which!r} (lineup.json keys or slugs: {', '.join(n['slug'] for n in lineup)})")


def run_key(r: dict) -> str:
    return "stock" if r.get("mode") == "stock" else r.get("package", "")


def matches(r: dict, row: dict, secs: int) -> bool:
    label = str(r.get("label", "")).split(" ")[0]
    return (label.endswith("-" + row["id"]) and r.get("aim") == row["aim"] and (r.get("netem") or "") == row["netem"]
            and (r.get("target") or "bot") == row["target"] and int(r.get("tick") or 90) == row["tick"]
            and (r.get("weapon") or "lg") == row["weapon"] and str(r.get("move") or "") == row["move"]
            and (r.get("netem_in") or "") == (row.get("netem_in") or "")
            and (r.get("target_in") or "") == (row.get("target_in") or "")
            and int(r.get("secs") or 0) == secs and ("seed" not in r or int(r["seed"]) == row["seed"]))


def index(suite: dict, results: Path = RESULTS) -> dict:
    """{(netcode key, row id): done runs of that row, oldest first} over every stored set (run gets set_id, _when)."""
    by_id = {row["id"]: row for row in suite["rows"]}
    out = {}
    for f in sorted((results / "sets").glob("*/status.json")):
        try:
            st = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        for r in st.get("runs", []):
            if not (isinstance(r, dict) and r.get("state") == "done" and isinstance(r.get("result"), dict)):
                continue
            label = str(r.get("label", "")).split(" ")[0]
            rid = next((label[i + 1:] for i in range(len(label)) if label[i] == "-" and label[i + 1:] in by_id), None)
            if rid and matches(r, by_id[rid], suite["secs"]):
                out.setdefault((run_key(r), rid), []).append({**r, "set_id": st.get("set_id"), "_when": Path(r.get("dir") or "").name[:15]})
    for runs in out.values():
        runs.sort(key=lambda r: r["_when"])
    return out


def pick(idx: dict, n: dict, rid: str, before: str = "") -> dict | None:
    """The newest run of row rid for netcode n that counts (not older than n["since"]); before: the newest older one."""
    for r in reversed(idx.get((n["key"], rid), [])):
        if (r["_when"] < before) if before else (r["_when"] >= n.get("since", "")):
            return r
    return None


def part_runs(suite: dict, idx: dict, n: dict, part: str) -> tuple[list[dict] | None, str]:
    """The runs the page shows for a part: the current ones when complete, else the previous version's complete set
    (n["since"]: older runs of the same key; n["was"]: the old package's runs), else None."""
    rows = [row["id"] for row in suite["rows"] if row["part"] == part]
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
             "package": n["package"] if n["mode"] == "newnet" else "", "move": r["move"], "target": r["target"],
             "tick": r["tick"], "weapon": r["weapon"], "netem_in": r.get("netem_in", ""), "target_in": r.get("target_in", "")} for r in rows]


def split(rows: list, parts: int = 4) -> list[list]:
    """Round robin over the bench instances: every part gets the same mix of lag and weapon rows."""
    return [p for p in (rows[k::parts] for k in range(parts)) if p]


def scenario_file(rows: list[dict], title: str) -> str:
    q = lambda v: shlex.quote(str(v)) if str(v) else '""'  # noqa: E731
    cols = ("label", "mode", "aim", "netem", "seed", "package", "move", "target", "tick", "weapon", "netem_in", "target_in")
    return "\n".join([f"# {title}", "# " + "  ".join(cols)] + ["  ".join(q(r.get(c, "")) for c in cols) for r in rows]) + "\n"


def main(argv: list[str]) -> int:
    opt, args, it = {"--suite": DEFAULT, "--only": "all", "--results": str(RESULTS), "--out": "."}, [], iter(argv[1:])
    for a in it:
        if a in opt:
            opt[a] = next(it)
        elif a.startswith("-"):
            print(__doc__)
            return 2
        else:
            args.append(a)
    if not args or args[0] not in ("status", "files") or (args[0] == "files" and len(args) != 2):
        print(__doc__)
        return 2
    suite, lineup = load_suite(opt["--suite"]), load_lineup()
    idx = index(suite, Path(opt["--results"]))
    if args[0] == "status":
        cov = coverage(suite, lineup, idx)
        print(f"suite {suite['name']}: {len(suite['rows'])} runs of {suite['secs']} s per netcode")
        for n in lineup:
            c = cov[n["key"]]
            cells = [f"{p} {c[p]['done']:>3}/{c[p]['total']:<3}" + (f" ({c[p]['first'][:8]}–{c[p]['last'][:8]})" if c[p]['last'] else "")
                     for p in PARTS]
            print(f"  {n['name']:<22} {'   '.join(cells)}")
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
    print(f"run: for k in 1..{len(parts)}: BENCH_INSTANCE=k bash matrix.sh {suite['secs']} <part k>  (all at the same time)",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

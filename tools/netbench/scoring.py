#!/usr/bin/env python3
"""The NetBench composite score, from scoring.json (the single source of truth).

  scoring.py sync-html PAGE      write scoring.json into PAGE between the SCORING markers
  scoring.py sync-html --check PAGE   exit 1 if PAGE's copy differs from scoring.json

showcase-export.py imports this module; docs/netbench-showcase.html repeats the same functions in JavaScript (the
SCORE-LIB block: specPoints, trustOf, networkOf, scoreRows, assignTiers) on the embedded copy of scoring.json.
Change both together."""
import json
import re
import sys
from pathlib import Path

SPEC_PATH = Path(__file__).resolve().with_name("scoring.json")
METRICS = ("dmg", "net", "ghost", "snaps", "trust")
BLOCK_RE = re.compile(r"(/\* SCORING:BEGIN[^\n]*\*/)\nconst SCORING = (\{.*?\});\n(/\* SCORING:END \*/)", re.S)


def load(path: Path = SPEC_PATH) -> dict:
    return json.loads(Path(path).read_text())


def points(v, scale: dict, clamp: bool = True):
    """0-100 points of value v on a fixed scale (full_at = 100, zero_at = 0)."""
    if v is None:
        return None
    p = 100 * (scale["zero_at"] - v) / (scale["zero_at"] - scale["full_at"])
    return max(0.0, min(100.0, p)) if clamp else p


def points_range(ci, scale: dict):
    """Points of a value's 95% range: points fall as the value rises, so [points(hi), points(lo)]."""
    if not ci or ci[0] is None or ci[1] is None:
        return None
    return [points(ci[1], scale), points(ci[0], scale)]


def _mean(xs):
    return sum(xs) / len(xs)


def network(ing_row, hp_row, spec: dict) -> dict:
    """Network metric of one netcode from its INGRESS and HIGHPING rows. complete=False names what is missing."""
    m = spec["metrics"]["net"]
    min_n = m.get("min_n", 0)
    missing = []

    def entry(row, key, head):
        e = (row or {}).get(key)
        if not e or e.get("unreg") is None or (head and e.get("hl") is None) or (e.get("shots") or 0) < min_n:
            missing.append(key)
            return None
        ci = e.get("ci")
        if not head:
            return e["unreg"], ci
        hci = e.get("hl_ci")
        return 0.5 * (e["unreg"] + e["hl"]), ([0.5 * (ci[0] + hci[0]), 0.5 * (ci[1] + hci[1])] if ci and hci else None)

    def combine(parts):
        if any(p is None for p in parts):
            return None
        v = _mean([p[0] for p in parts])
        ci = None if any(p[1] is None for p in parts) else [_mean([p[1][0] for p in parts]), _mean([p[1][1] for p in parts])]
        return v, ci

    comps = {}
    c = m["components"]["inbound"]
    comps["inbound"] = combine([entry(ing_row, k, False) for k in c["body_entries"]] + [entry(ing_row, k, True) for k in c["head_entries"]])
    c = m["components"]["highping"]
    tiers = [combine([entry(hp_row, c["body_entry"].format(tier=t), False), entry(hp_row, c["head_entry"].format(tier=t), True)]) for t in c["tiers"]]
    comps["highping"] = combine(tiers)
    out = {"components": {}, "missing": missing}
    for name, vc in comps.items():
        if vc is None:
            continue
        sc = m["components"][name]["scale"]
        out["components"][name] = {"value": vc[0], "range95": vc[1], "points": points(vc[0], sc), "points_raw": points(vc[0], sc, False),
                                   "points_range": points_range(vc[1], sc)}
    out["complete"] = len(out["components"]) == len(m["components"]) and not missing
    if out["complete"]:
        cs = list(out["components"].values())
        out["value"] = _mean([x["value"] for x in cs])
        out["range95"] = None if any(x["range95"] is None for x in cs) else [_mean([x["range95"][0] for x in cs]), _mean([x["range95"][1] for x in cs])]
        out["points"] = _mean([x["points"] for x in cs])
        out["points_raw"] = _mean([x["points_raw"] for x in cs])
        out["points_range"] = None if any(x["points_range"] is None for x in cs) else [_mean([x["points_range"][0] for x in cs]), _mean([x["points_range"][1] for x in cs])]
    return out


def trust(lie_row, spec: dict) -> dict:
    """Client trust of one netcode from its LIE row: weighted excess over Stock of all four lying-client tests."""
    m = spec["metrics"]["trust"]
    min_n = m.get("min_n", 0)
    tests, missing = {}, []
    for t, d in m["tests"].items():
        e = (lie_row or {}).get(t)
        if not e or e.get("rate") is None or (e.get("shots") or 0) < min_n:
            missing.append(t)
            continue
        tests[t] = {"rate": e["rate"], "range95": e.get("ci"), "shots": e.get("shots"), "stock_rate": d["stock_rate"],
                    "excess": max(0.0, e["rate"] - d["stock_rate"]), "weight": d["weight"]}
    out = {"tests": tests, "missing": missing, "complete": not missing}
    if not out["complete"]:
        return out
    max_excess = sum(d["weight"] * (100 - d["stock_rate"]) for d in m["tests"].values())

    def at(rate_of):
        ex = sum(d["weight"] * max(0.0, rate_of(t) - d["stock_rate"]) for t, d in m["tests"].items())
        return 100 * (1 - ex / max_excess), ex

    out["points"], out["excess"] = at(lambda t: tests[t]["rate"])
    out["value"] = 100 - out["points"]          # % of the possible excess fake hits the netcode accepts
    out["points_raw"] = out["points"]
    if all(x["range95"] for x in tests.values()):
        out["points_range"] = [at(lambda t: tests[t]["range95"][1])[0], at(lambda t: tests[t]["range95"][0])[0]]
        out["range95"] = [100 - out["points_range"][1], 100 - out["points_range"][0]]
    else:
        out["points_range"] = out["range95"] = None
    return out


def lag_metric(stat: dict, m: str, spec: dict):
    """Points of a pooled lag test metric ({v, ci, n}); None when below min_n."""
    md = spec["metrics"][m]
    if not stat or stat.get("n", 0) < md.get("min_n", 0):
        return None
    return {"value": stat["v"], "range95": stat.get("ci"), "n": stat.get("n"), "points": points(stat["v"], md["scale"]),
            "points_raw": points(stat["v"], md["scale"], False), "points_range": points_range(stat.get("ci"), md["scale"])}


def score_rows(metrics_by_nk: dict, weights: dict) -> list[dict]:
    """metrics_by_nk: {nk: {metric: {"points", "points_range"} or None}}. Returns rows sorted (ranked first) with
    score, score_range95, complete, missing; tiers assigned (assign_tiers)."""
    used = [m for m in METRICS if weights.get(m, 0) > 0]
    tw = sum(weights[m] for m in used)
    rows = []
    for nk, ms in metrics_by_nk.items():
        missing = [m for m in used if not ms.get(m) or ms[m].get("points") is None]
        r = {"netcode": nk, "complete": bool(used) and not missing, "missing": missing, "score": None, "score_range95": None}
        if r["complete"]:
            r["score"] = sum(weights[m] * ms[m]["points"] for m in used) / tw
            lo = sum(weights[m] * (ms[m]["points_range"] or [ms[m]["points"]] * 2)[0] for m in used) / tw
            hi = sum(weights[m] * (ms[m]["points_range"] or [ms[m]["points"]] * 2)[1] for m in used) / tw
            r["score_range95"] = [lo, hi]
        rows.append(r)
    order = list(metrics_by_nk)
    rows.sort(key=lambda r: (not r["complete"], -(r["score"] if r["score"] is not None else 0), order.index(r["netcode"])))
    assign_tiers(rows)
    return rows


def assign_tiers(rows: list[dict]) -> None:
    """Tier = the leader's position; followers join while their range overlaps the leader's (scoring.json tiers)."""
    ranked = [r for r in rows if r["complete"]]
    i = 0
    while i < len(ranked):
        lead = ranked[i]
        j = i + 1
        while j < len(ranked) and ranked[j]["score_range95"][1] >= lead["score_range95"][0]:
            j += 1
        for r in ranked[i:j]:
            r["place"] = i + 1
            r["tier"] = (f"={i + 1}" if j - i > 1 else str(i + 1))
        i = j
    for r in rows:
        if not r["complete"]:
            r["place"] = None
            r["tier"] = "incomplete"


def sync_html(page: Path, check: bool = False) -> int:
    s = page.read_text()
    spec = load()
    m = BLOCK_RE.search(s)
    if not m:
        print(f"scoring: no SCORING block in {page}", file=sys.stderr)
        return 2
    if json.loads(m.group(2)) == spec:
        return 0
    if check:
        print(f"scoring: {page} SCORING differs from {SPEC_PATH} (run: scoring.py sync-html {page})", file=sys.stderr)
        return 1
    new = f"{m.group(1)}\nconst SCORING = {json.dumps(spec, ensure_ascii=False, separators=(',', ':'))};\n{m.group(3)}"
    page.write_text(s[:m.start()] + new + s[m.end():])
    print(f"scoring: wrote version {spec['version']} into {page}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "sync-html":
        check = "--check" in argv
        pages = [Path(a) for a in argv[1:] if a != "--check"]
        return max(sync_html(p, check) for p in pages)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

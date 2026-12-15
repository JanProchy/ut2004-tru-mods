#!/usr/bin/env python3
"""The NetBench composite score, from scoring.json (the single source of truth).

  scoring.py sync-html PAGE      write scoring.json into PAGE between the SCORING markers
  scoring.py sync-html --check PAGE   exit 1 if PAGE's copy differs from scoring.json

showcase-export.py imports this module; docs/netbench-showcase.html repeats the same functions in JavaScript (the
SCORE-LIB block: specPoints, trustOf, networkOf, scoreRows, assignTiers, wpCellOk) on the embedded copy of scoring.json.
Change both together."""
import json
import math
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
    if out["complete"] and ing_row.get("cal7") and out["points_range"] is not None:
        bounds = ing_row["cal7"]["bootstrap"]
        lo, hi = out["points_range"]
        out["points_range"] = [min(lo, bounds[0]), max(hi, bounds[1])]
    return out


def trust(lie_row, spec: dict) -> dict:
    """Client trust of one netcode from its LIE row: severity-capped survival product over the four lying-client tests."""
    m = spec["metrics"]["trust"]
    min_n = m.get("min_n", 0)
    pending_row = (lie_row or {}).get("pending") or {}
    tests, missing, pending = {}, [], {}
    for t, d in m["tests"].items():
        e = (lie_row or {}).get(t)
        if not e or e.get("rate") is None or (e.get("shots") or 0) < min_n:
            missing.append(t)
            if t in pending_row:
                pending[t] = pending_row[t]
            continue
        tests[t] = {"rate": e["rate"], "range95": e.get("ci"), "shots": e.get("shots"), "stock_rate": d["stock_rate"],
                    "excess": max(0.0, e["rate"] - d["stock_rate"]), "severity": d["severity"]}
    out = {"tests": tests, "missing": missing, "complete": not missing}
    if pending:
        out["pending"] = pending
    if not out["complete"]:
        return out

    def at(rate_of):
        p = 1.0
        for t, d in m["tests"].items():
            den = 100 - d["stock_rate"]
            share = max(0.0, rate_of(t) - d["stock_rate"]) / den if den > 0 else 0.0
            p *= max(0.0, 1 - d["severity"] * share)
        return 100 * p

    out["points"] = at(lambda t: tests[t]["rate"])
    out["value"] = 100 - out["points"]
    out["points_raw"] = out["points"]
    if all(x["range95"] for x in tests.values()):
        out["points_range"] = [at(lambda t: tests[t]["range95"][1]), at(lambda t: tests[t]["range95"][0])]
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


def per_minute_exposure(c):
    """Minutes behind a /min cell [v, lo, hi, k(, mins)]: its 5th element, else inverted from wmetrics.m_count's Poisson
    upper bound hi = (k + z²/2 + z·sqrt(k + z²/4)) / mins. None when neither is available."""
    if len(c) > 4 and c[4]:
        return c[4]
    if c[2] is None or c[3] is None or c[2] <= 0:
        return None
    z = 1.96
    k = c[3]
    return (k + z * z / 2 + z * math.sqrt(k + z * z / 4)) / c[2]


def weapon_cell_class(c, better, unit: str, spec: dict):
    """Gate class of a Weapons cell [value, lo, hi, n(, mins)] (scoring.json min_n.weapons): None = descriptive metric
    (never gated), "ok" (may carry a mark), "small" (insufficient data), "norange" (no 95% range), "empty" (no value)."""
    if not better:
        return None
    g = spec["min_n"]["weapons"]
    if not c or c[0] is None:
        return "empty"
    has_ci = c[1] is not None and c[2] is not None
    if unit in g.get("per_minute_units", []):
        if not has_ci:
            return "norange"
        mins = per_minute_exposure(c)
        return "small" if mins is None or mins < g["min_minutes"] else "ok"
    n = c[3] if len(c) > 3 else None
    if n == 0:
        return "empty"
    if n is not None and n < g["min_n"]:
        return "small"
    if g.get("require_ci") and not has_ci:
        return "norange"
    return "ok"


def score_rows(metrics_by_nk: dict, weights: dict) -> list[dict]:
    """metrics_by_nk: {nk: {metric: {"points", "points_range"} or None, or an incomplete dict (no "points", maybe "pending")}}. Returns rows sorted (ranked first) with
    score, score_range95, complete, missing; tiers assigned (assign_tiers)."""
    used = [m for m in METRICS if weights.get(m, 0) > 0]
    tw = sum(weights[m] for m in used)
    rows = []
    for nk, ms in metrics_by_nk.items():
        missing = [m for m in used if not ms.get(m) or ms[m].get("points") is None or ms[m].get("complete") is False]
        r = {"netcode": nk, "complete": bool(used) and not missing, "missing": missing, "score": None, "score_range95": None}
        if r["complete"]:
            r["score"] = sum(weights[m] * ms[m]["points"] for m in used) / tw
            # asymmetric root-sum-square of the weighted point spreads (scoring.json ci.composite)
            lo = sum((weights[m] / tw * (ms[m]["points"] - ms[m]["points_range"][0])) ** 2 for m in used if ms[m].get("points_range")) ** 0.5
            hi = sum((weights[m] / tw * (ms[m]["points_range"][1] - ms[m]["points"])) ** 2 for m in used if ms[m].get("points_range")) ** 0.5
            r["score_range95"] = [r["score"] - lo, r["score"] + hi]
        pend = {m: ms[m]["pending"] for m in missing if ms.get(m) and ms[m].get("pending")}
        if pend:
            r["pending"] = pend
        rows.append(r)
    order = list(metrics_by_nk)
    # ranked: by score (ties: input order); unranked: by key, so page and export list them the same way
    rows.sort(key=lambda r: (not r["complete"], -(r["score"] if r["score"] is not None else 0), order.index(r["netcode"]) if r["complete"] else 0, r["netcode"]))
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


def anchor_drift(stock: dict, spec: dict) -> list[str]:
    """Warnings where Stock's measured values ({"dmg", "ghost", "inbound", "highping", "trust.<test>": value}) differ from
    the scoring.json anchors by more than anchor_drift_warn_pp percentage points."""
    lim = spec.get("anchor_drift_warn_pp", 2.0)
    M = spec["metrics"]
    anchors = {"dmg": M["dmg"]["scale"]["zero_at"], "ghost": M["ghost"]["scale"]["zero_at"],
               **{k: c["scale"]["zero_at"] for k, c in M["net"]["components"].items()},
               **{f"trust.{t}": d["stock_rate"] for t, d in M["trust"]["tests"].items()}}
    return [f"Stock {k} measures {stock[k]:.2f}, scoring.json anchor {a:.2f} (drift {stock[k] - a:+.2f} pp > {lim} pp): re-anchor in a new scoring version"
            for k, a in anchors.items() if stock.get(k) is not None and abs(stock[k] - a) > lim]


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

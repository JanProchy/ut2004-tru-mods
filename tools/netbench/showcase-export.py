#!/usr/bin/env python3
"""Export the /netcode/ results as text for people and AI assistants (public-web/build.py of ut2004-server runs it).

  showcase-export.py --html PAGE --out DIR

PAGE: docs/netbench-showcase.html or a published copy (its RAW and WEAPONS data). Writes DIR/netbench.md (every number
of the page as Markdown tables, with the method and the metric definitions) and DIR/netbench.json (the same, structured).
The lag test ranking and the best / behind marks follow the page's rules: computeOverview, metricPts and wpMarks in
docs/netbench-showcase.html. Change both together."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PAGE_URL = "https://therealunreal.net/netcode/"
RUN_COLS = ["netcode", "aim", "netem", "move", "target", "tick", "set_id", "shots", "unreg_pct", "head_shots",
            "head_lost_pct", "ghost_pct", "snaps", "secs"]
MOVES_LIKE = {"TRUUTComp_t30": "WSUTComp_V30", "TRUUTComp_t32": "WSUTComp_V30", "TRUUTComp_t91": "WSUTComp_V30", "TRUUTComp_t92": "WSUTComp_V30"}
WEIGHTS = {"dmg": 4, "ghost": 1, "snaps": 1}
LAG_METRICS = {
    "dmg": ("Damage lost", "%", "share of the damage the shooter's client showed (hits, headshots) that the server didn't deal: "
            "unregistered hits plus headshots the server scored as body hits; body and head scenarios"),
    "ghost": ("Ghost hits", "%", "shots beside the target (a miss on the shooter's screen) that the server counted as hits; near-miss scenarios"),
    "snaps": ("Snaps per minute", "/min", "position corrections of the dodging target in the shooter's view (smoothness); move scenarios"),
}
WP_NETS = {"clean": "Clean link", "d25j8l0.5": "25±8 ms · 0.5% loss", "d30j15l1": "30±15 ms pareto · 1% loss"}
WPN_GROUPS = [
    ("Shield Gun", ["shield"]), ("Assault Rifle", ["ar", "ar-alt"]), ("Bio Rifle", ["bio", "bio-alt"]),
    ("Shock Rifle", ["shock", "shock-alt", "combo"]), ("Link Gun", ["link-alt", "link"]), ("Minigun", ["mini", "mini-alt"]),
    ("Flak Cannon", ["flak", "flak-alt"]), ("Rocket Launcher", ["rocket", "rocket-alt"]), ("Lightning Gun", ["lg"]),
    ("Sniper Rifle", ["sniper"]), ("Translocator", ["trans"]), ("Mine Layer", ["mine"]), ("Grenade Launcher", ["gl"]),
    ("AVRiL", ["avril"]), ("Redeemer", ["redeemer"]),
]
WPN_FIRE = {"shock": "beam", "shock-alt": "core", "mini": "primary", "mini-alt": "alt fire", "ar": "bullets", "ar-alt": "grenade",
            "link": "plasma", "link-alt": "beam", "flak": "chunks", "flak-alt": "shell", "rocket": "rocket", "rocket-alt": "spread",
            "bio": "glob", "bio-alt": "charged glob"}
WPN_AIM = {"body": "body shots", "head": "headshots", "feet": "splash at the feet", "miss": "near misses", "block": "into a shield",
           "self": "own knockback", "knock": "knockback on target"}
BETTER = {"low": "lower is better", "high": "higher is better", "one": "closer to 1 is better (1 = matches the shooter)"}
MARK = {"win": "clearly best", "tie": "tied for best", "behind": "behind the best", "worst": "clearly worst",
        "lean-best": "best value, within noise", "lean-worst": "worst value, within noise"}
METRIC_ORDER = ["hit", "base", "proj", "ack", "kb", "block", "combo", "tele", "det", "shot", "net", "srv", "cli"]


def js_round(x: float) -> float:
    return math.floor(x + 0.5)


def r2(x: float) -> float:
    return js_round(x * 100) / 100


def wilson(k, n, z=1.96):
    if not n:
        return [0, 0]
    p, d = k / n, 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [r2(100 * max(0, c - h)), r2(100 * min(1, c + h))]


def poisson_rate(k, mins, z=1.96):
    h = z * math.sqrt(k + z * z / 4)
    return [r2(max(0, k + z * z / 2 - h) / mins), r2((k + z * z / 2 + h) / mins)]


def load(html: str) -> tuple[dict, dict]:
    raw = json.loads(re.search(r"^const RAW = (\{.*\});$", html, re.M).group(1))
    m = re.search(r"/\* WEAPONS:BEGIN[^\n]*\*/\nconst WEAPONS = (\{.*?\});\n/\* WEAPONS:END \*/", html, re.S)
    return raw, json.loads(m.group(1)) if m else {}


# ---------- lag test (page: countsOf, byScenario, computeOverview, metricPts) ----------
def lag_runs(raw: dict) -> list[dict]:
    runs = [dict(zip(RUN_COLS, r)) for r in raw["runs"]]
    for r in runs:
        r["netem"], r["target"] = raw["netems"][r["netem"]], raw["targets"][r["target"]]
    return runs


def counts_of(r: dict, m: str):
    if m == "snaps":
        return (r["snaps"], r["secs"] / 60) if r["aim"] == "move" and r["secs"] else None
    if m == "ghost":
        return (r["ghost_pct"] * r["shots"] / 100, r["shots"]) if r["aim"] == "miss" and r["ghost_pct"] is not None and r["shots"] else None
    if m == "dmg":
        if r["aim"] not in ("body", "head") or r["unreg_pct"] is None or not r["shots"]:
            return None
        h = (r["head_shots"] or 0) if r["aim"] == "head" else 0
        lost = (r["head_lost_pct"] or 0) * h / 100 if h else 0
        return r["unreg_pct"] * r["shots"] / 100 + lost, r["shots"] + h
    return None


def scen_key(r: dict) -> tuple:
    return r["aim"], r["netem"], r["move"], r["target"], r["tick"]


def by_scenario(runs: list[dict], m: str) -> dict:
    out = {}
    for r in runs:
        c = counts_of(r, m)
        if not c:
            continue
        a = out.setdefault(scen_key(r), {}).setdefault(r["netcode"], {"k": 0, "n": 0, "runs": []})
        a["k"] += c[0]
        a["n"] += c[1]
        a["runs"].append(c)
    return out


def metric_pts(m: str, v: float, have: list[dict]) -> float:
    if len(have) < 2:
        return 100
    vals = [r["stats"][m]["v"] for r in have]
    if m == "snaps":
        return 100 * min(vals) / v if v > 0 else 100
    ref = next((r["stats"][m]["v"] for r in have if r["nk"] == "stock"), 0) or max(vals)
    return max(0, 100 * (1 - v / ref)) if ref > 0 else 100


def is_high_ping_run(r: dict) -> bool:
    netem = r.get("netem") or ""
    return "40ms" in netem or "65ms" in netem


def lag_overview(runs: list[dict], lineup: dict) -> tuple[list[dict], dict]:
    runs = [r for r in runs if not is_high_ping_run(r)]
    pooled = {}
    for m in WEIGHTS:
        scen = by_scenario(runs, m)
        nks = list(dict.fromkeys(nk for o in scen.values() for nk in o))
        use = [o for o in scen.values() if all(nk in o for nk in nks)]
        stats = {}
        for nk in nks if use else []:
            mean = t = obs = exp = 0
            for o in use:
                a = o[nk]
                p = a["k"] / a["n"]
                mean += p / len(use)
                t += a["n"]
                if len(a["runs"]) < 2:
                    continue
                obs += sum((k - p * n) ** 2 for k, n in a["runs"]) / (len(a["runs"]) - 1)
                exp += sum(p * n * (1 if m == "snaps" else 1 - p) for _, n in a["runs"]) / len(a["runs"])
            if not t:
                continue
            phi = max(1, obs / exp) if exp > 0 else 1
            stats[nk] = {"v": mean if m == "snaps" else 100 * mean,
                         "ci": poisson_rate(mean * t / phi, t / phi) if m == "snaps" else wilson(mean * t / phi, t / phi), "n": t}
        pooled[m] = {"stats": stats, "common": len(use)}

    rows = []
    for nk in dict.fromkeys(r["netcode"] for r in runs):
        stats = {}
        for m in WEIGHTS:
            if nk in pooled[m]["stats"]:
                stats[m] = dict(pooled[m]["stats"][nk])
            elif m == "snaps" and MOVES_LIKE.get(nk) in pooled["snaps"]["stats"]:
                stats[m] = dict(pooled["snaps"]["stats"][MOVES_LIKE[nk]], borrowed_from=lineup.get(MOVES_LIKE[nk], {}).get("name", MOVES_LIKE[nk]))
        if stats:
            rows.append({"nk": nk, "stats": stats})
    for m in WEIGHTS:
        have = [r for r in rows if m in r["stats"]]
        val = lambda r: js_round(r["stats"][m]["v"] * 1000)  # noqa: E731
        for r in have:
            r["stats"][m]["place"] = 1 + sum(val(o) < val(r) for o in have)
        best_hi = min((r["stats"][m]["ci"][1] for r in have if r["stats"][m]["place"] == 1), default=0)
        for r in have:
            s = r["stats"][m]
            s["win"] = s["place"] == 1
            s["tie"] = not s["win"] and s["ci"][0] <= best_hi
            s["pts"] = metric_pts(m, s["v"], have)
    measured = [m for m in WEIGHTS if any(m in r["stats"] for r in rows)]
    total = sum(WEIGHTS[m] for m in measured)
    for r in rows:
        r["complete"] = all(m in r["stats"] for m in measured)
        r["score"] = sum(WEIGHTS[m] * r["stats"][m]["pts"] for m in measured) / total if r["complete"] and total else None
    rows.sort(key=lambda r: (not r["complete"], -(r["score"] if r["score"] is not None else -1), r["stats"].get("dmg", {}).get("v", 999)))
    for r in rows:
        r["place"] = 1 + sum(o["complete"] and (o["score"] or -1) > (r["score"] or -1) + 1e-9 for o in rows) if r["complete"] else None
    return rows, pooled


# ---------- weapons (page: wpScore, wpMarks, wpVerdict, wpnWhat, wpGroups, wpTests) ----------
def wp_score(c, better):
    if not c or c[0] is None:
        return None
    v, lo, hi = c[0], c[1], c[2]
    if better == "low":
        return [v, lo, hi]
    if better == "high":
        return [-v, None if hi is None else -hi, None if lo is None else -lo]
    d = abs(v - 1)
    if lo is None or hi is None:
        return [d, None, None]
    a, b = abs(lo - 1), abs(hi - 1)
    return [d, 0, max(a, b)] if lo <= 1 <= hi else [d, min(a, b), max(a, b)]


def wp_marks(pts: list) -> dict:
    out = {}
    if len(pts) < 2:
        return out
    pts = sorted(pts, key=lambda x: x[1][0])
    lo, hi = pts[0][1][0], pts[-1][1][0]
    if hi - lo < 1e-9:
        return out
    top = pts[0][1][2]
    behind = [] if any(x[1][1] is None for x in pts) else [x for x in pts[1:] if x[1][1] > top]
    if behind:
        tied = [x for x in pts if x not in behind]
        for x in tied:
            out[x[0]] = "win" if len(tied) == 1 else "tie"
        for x in behind:
            out[x[0]] = "worst" if x[1][0] == hi else "behind"
    else:
        for x in pts:
            if x[1][0] == lo:
                out[x[0]] = "lean-best"
            elif x[1][0] == hi:
                out[x[0]] = "lean-worst"
    return out


def wp_fmt(v, unit: str, bare: bool = False) -> str:
    """The page's wpFmt; bare: the number without its unit (for ranges)."""
    if v is None:
        return "–"
    a = abs(v)
    if unit == "ratio":
        n = f"{v:.3f}"
    elif unit == "%":
        n = f"{v:.1f}" if a >= 10 else f"{v:.2f}"
    elif float(v).is_integer() or a >= 100:
        n = f"{v:.0f}"
    else:
        n = f"{v:.1f}" if a >= 10 or unit in ("ms", "deg", "uu") else f"{v:.2f}"
    if bare:
        return n
    if unit == "%":
        return n + "%"
    if unit == "deg":
        return n + "°"
    return n if not unit or unit == "ratio" else f"{n} {unit}"


class Weapons:
    def __init__(self, w: dict, lineup: dict):
        self.w = w
        self.nc = [k for k in lineup if k in w["netcodes"]] + [k for k in w["netcodes"] if k not in lineup]
        self.name = {k: lineup.get(k, {}).get("name") or w["netcodes"][k] for k in self.nc}

    def meta(self, m: str) -> dict:
        x = self.w["meta"].get(m) or [m, None, "", ""]
        return {"label": x[0], "better": x[1], "desc": x[2], "unit": x[3]}

    def marks(self, s: dict, m: str) -> dict:
        better = self.meta(m)["better"]
        if not better:
            return {}
        return wp_marks([x for x in ((nk, wp_score(s["cells"].get(nk, {}).get(m), better)) for nk in self.nc) if x[1]])

    def what(self, s: dict) -> str:
        if s["weapon"] == "combo":
            t = "combo"
        elif s["weapon"] == "trans":
            t = "teleport"
        else:
            t = (WPN_FIRE[s["weapon"]] + " · " if s["weapon"] in WPN_FIRE else "") + (WPN_AIM.get(s["aim"]) or self.w["aims"].get(s["aim"]) or s["aim"])
        if s["shooter"] != "still":
            t += f" · shooter {s['shooter']}"
        if s["net"] != "clean":
            t += f" · {WP_NETS.get(s['net'], s['net'])}"
        return t[:1].upper() + t[1:]

    def nets(self) -> list[str]:
        return sorted({s["net"] for s in self.w["scen"]}, key=lambda n: (n != "clean", n))

    def groups(self) -> list[tuple[str, list[str]]]:
        used = {k for _, keys in WPN_GROUPS for k in keys}
        extra = [(self.w["weapons"].get(k, k), [k]) for k in dict.fromkeys(s["weapon"] for s in self.w["scen"]) if k not in used]
        return [(n, keys) for n, keys in WPN_GROUPS + extra
                if "lg" in keys or any(s["weapon"] in keys and s["head"] for s in self.w["scen"])]

    def tests(self, keys: list[str]) -> list[dict]:
        nets = self.nets()
        idx = [(s, i) for i, s in enumerate(self.w["scen"]) if s["weapon"] in keys and s["head"]]
        idx.sort(key=lambda x: (nets.index(x[0]["net"]), keys.index(x[0]["weapon"]), x[1]))
        return [s for s, _ in idx]

    def metrics(self, s: dict) -> list[str]:
        allm = {m for nk in self.nc for m in s["cells"].get(nk, {})}
        rest = sorted((m for m in allm if m not in s["head"]), key=lambda m: (METRIC_ORDER.index(m.split(".")[0]) if m.split(".")[0] in METRIC_ORDER else -1, m))
        return list(s["head"]) + rest


def lag_test_marks(rows: list[dict], nc: list[str]) -> dict:
    """The lag test as the Lightning Gun's main test (page: wpLagTest): damage lost of the Weapons tab's netcodes."""
    have = [r for r in rows if r["complete"] and r["stats"].get("dmg", {}).get("ci") and r["nk"] in nc]
    if len(have) < 2:
        return {}
    return wp_marks([(r["nk"], [r["stats"]["dmg"]["v"], *r["stats"]["dmg"]["ci"]]) for r in have])


# ---------- output ----------
def cell(c, unit: str) -> str:
    if not c or c[0] is None:
        return "–"
    txt = wp_fmt(c[0], unit)
    lo, hi = (wp_fmt(x, unit, True) for x in c[1:3]) if c[1] is not None else (None, None)
    if lo is not None and not lo == hi == wp_fmt(c[0], unit, True):
        txt += f" [{lo}, {hi}]"
    if c[3] is not None:
        txt += f" n={c[3]:g}"
    return txt


def verdict_text(marks: dict, name: dict, better) -> str:
    if not better:
        return "not ranked"
    if not marks:
        return "same"
    by = lambda *ks: [name[nk] for nk, k in marks.items() if k in ks]  # noqa: E731
    if any(k in ("win", "tie") for k in marks.values()):
        best, behind = by("win", "tie"), by("behind", "worst")
        return f"best: {', '.join(best)}" + (" (tied)" if len(best) > 1 else "") + f"; behind: {', '.join(behind)}"
    return f"within noise (best value {', '.join(by('lean-best'))}, worst value {', '.join(by('lean-worst'))})"


def md_table(head: list[str], rows: list[list[str]]) -> str:
    esc = lambda t: str(t).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    return "\n".join(["| " + " | ".join(map(esc, head)) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(esc, r)) + " |" for r in rows])


def short_netem(s: str) -> str:
    if not s or s == "none":
        return "clean (~17 ms)"
    return "25±8 ms · 0.5% loss" if "25ms" in s else "30±15 ms pareto · 1% loss" if "30ms" in s else s


def target_text(t: str) -> str:
    return "scripted bot" if t == "bot" else f"live client, {short_netem(t)}"


def build(raw: dict, w: dict) -> tuple[str, dict]:
    lineup = {n["key"]: n for n in raw.get("lineup", [])}
    nm = lambda nk: lineup.get(nk, {}).get("name") or (w.get("netcodes") or {}).get(nk) or nk  # noqa: E731
    runs = lag_runs(raw)
    rows, pooled = lag_overview(runs, lineup)
    src, suite = raw.get("src", {}), raw.get("suite") or {}
    W = Weapons(w, lineup) if w.get("scen") else None
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def src_text(nk):
        x = src.get(nk)
        if not x:
            return ""
        span = f"{x['from'][:4]}-{x['from'][4:6]}-{x['from'][6:8]}" + (f" – {x['to'][:4]}-{x['to'][4:6]}-{x['to'][6:8]}" if x.get("to") and x["to"] != x["from"] else "")
        return f"older runs, {span}" if x["suite"] == "older" else f"suite {x['suite']}{', previous version' if x.get('previous') else ''}, {span}"

    # every test with its main metric's marks, the lag test first in the Lightning Gun group
    tests = []
    if W:
        lagm = lag_test_marks(rows, W.nc)
        for gname, keys in W.groups():
            if "lg" in keys and lagm:
                tests.append({"group": gname, "id": "lag-test", "name": "Lag test (body + head, all networks)", "metric": "Damage lost", "marks": lagm})
            for s in W.tests(keys):
                tests.append({"group": gname, "id": s["id"], "name": W.what(s), "metric": W.meta(s["head"][0])["label"], "marks": W.marks(s, s["head"][0]), "s": s})

    md = [f"# UT2004 Netcode Benchmark: results",
          "",
          f"Source: {PAGE_URL} · this file: {PAGE_URL}netbench.md · structured data: {PAGE_URL}netbench.json · exported {now}",
          "",
          "Every number of the page as text, for people and AI assistants. Values are pooled over the runs; `[lo, hi]` is the 95 % range "
          "(in the value's unit); `n` = sample size (mostly shots; lag test snaps: minutes). Two netcodes differ measurably only when their 95 % ranges don't overlap; "
          "\"within noise\" = they overlap, so the data can't tell them apart.",
          "",
          "## How the benchmark works",
          "",
          "- Scripted players shoot scripted targets on a real UT2004 server (dedicated server + real game clients, bots move the pawns), the same way on every netcode.",
          "- The shooter's client logs what it saw (hits, damage, headshots), the server logs what it dealt. The difference: unregs, dropped headshots, ghost hits.",
          "- Network conditions are emulated with Linux netem on the shooter's (and sometimes the target's) link: clean (~17 ms), 25±8 ms with 0.5 % loss, 30±15 ms pareto with 1 % loss.",
          f"- Same test for everyone: every netcode gets the same runs with the same random seeds (standard suite `{suite.get('name', '?')}`, {suite.get('secs', '?')} s per run). A new netcode version is measured again and replaces the old numbers.",
          "- Lag test: Lightning Gun with ping, jitter, packet loss and dodging. Ranked by a score (below).",
          "- Weapons: every weapon and fire mode, plus knockback, shield angle, combos and translocator. Per test: best / behind by the 95 % ranges, no score.",
          "- Clients are unmodified and honest. What a cheating client could gain on netcodes that trust the shooter's client (F51 HitReg, partly TRUnet) isn't tested.",
          f"- Weapons data: {w.get('suite') and 'suite ' + w['suite'] or 'preliminary (the standard suite is still being measured)'}, {w.get('runs', 0)} runs, updated {w.get('generated', '?')}.",
          "",
          "## Netcodes",
          "",
          md_table(["Netcode", "Key", "Lag test data", "Description"],
                   [[nm(nk), nk, src_text(nk), lineup[nk].get("desc") or lineup[nk].get("tag", "")] for nk in lineup if any(r["nk"] == nk for r in rows)]),
          ""]

    if tests:
        md += ["## Where each netcode leads and lags (Weapons tab, main metric of every test)", "",
               "Clearly best / tied for best / behind = measurable (95 % ranges apart from the best one's). "
               "Best / worst value within noise = the netcode has the best / worst value, but the ranges overlap.", ""]
        tally = []
        for nk in W.nc:
            ks = {k: [f"{t['group']}: {t['name']} ({t['metric']})" for t in tests if t["marks"].get(nk) in kinds]
                  for k, kinds in (("best", ("win",)), ("tie", ("tie",)), ("behind", ("behind", "worst")), ("lw", ("lean-worst",)), ("lb", ("lean-best",)))}
            tally.append([W.name[nk], str(len(ks["best"]) + len(ks["tie"])), str(len(ks["behind"]))])
            md += [f"### {W.name[nk]}", ""]
            for k, label in (("best", "Clearly best"), ("tie", "Tied for best"), ("behind", "Measurably behind the best"),
                             ("lw", "Worst value, within noise"), ("lb", "Best value, within noise")):
                md.append(f"- {label} ({len(ks[k])}): " + ("; ".join(ks[k]) if ks[k] else "none"))
            md.append("")
        md += [md_table(["Netcode", "Best or tied (measurable)", "Behind (measurable)"], tally), ""]

    md += ["## Lag test (Lightning Gun)", "",
           "Scenarios: aim (body, head, near miss, move = the target dodges and the shooter tracks it) × network × shooter still/moving × target (scripted bot or live client with its own network) × server tickrate. "
           "Each metric is pooled over the scenarios every netcode has; each scenario weighs the same. The 95 % range is Wilson (rates) or Poisson (snaps per minute), "
           "widened by the overdispersion φ = max(1, between-run variance / variance of the count model).", ""]
    md += [f"- **{lbl}** ({unit}, lower is better, {pooled[m]['common']} scenarios): {desc}." for m, (lbl, unit, desc) in LAG_METRICS.items()]
    md += ["- **Score** 0–100 = (4·damage lost + 1·ghost hits + 1·smoothness) / 6 in points: damage lost and ghost hits 100·(1 − v / v_Stock) (0 at or below Stock); "
           "smoothness 100·v_smoothest / v. Points come from the values, not the places.",
           "- Tied = the 95 % range overlaps the best one's.", "",
           "### Ranking", ""]
    lag_cell = lambda s, unit: "–" if not s else (f"{s['v']:.2f} [{s['ci'][0]:.2f}, {s['ci'][1]:.2f}]" + (" best" if s["win"] else " tied" if s["tie"] else "")  # noqa: E731
                                                     + (f" (from {s['borrowed_from']})" if s.get("borrowed_from") else ""))
    md += [md_table(["Place", "Netcode", "Score", "Damage lost %", "Ghost hits %", "Snaps/min", "Data"],
                    [[str(r["place"] or "–"), nm(r["nk"]), "–" if r["score"] is None else str(int(js_round(r["score"]))),
                      lag_cell(r["stats"].get("dmg"), "%"), lag_cell(r["stats"].get("ghost"), "%"), lag_cell(r["stats"].get("snaps"), "/min"), src_text(r["nk"])] for r in rows]), ""]
    md += ["### Per scenario", "", "Pooled k/n of each netcode in each scenario (no range); `runs` = repeats.", ""]
    order = [r["nk"] for r in rows]
    for m, (lbl, unit, _) in LAG_METRICS.items():
        scen = by_scenario(runs, m)
        body = []
        for (aim, netem, move, target, tick), per in scen.items():
            vals = []
            for nk in order:
                a = per.get(nk)
                if not a:
                    vals.append("–")
                elif m == "snaps":
                    vals.append(f"{a['k'] / a['n']:.1f} ({a['n']:.0f} min, {len(a['runs'])} runs)")
                else:
                    vals.append(f"{100 * a['k'] / a['n']:.2f}% (n={a['n']:.0f}, {len(a['runs'])} runs)")
            body.append([aim, short_netem(netem), "moving" if move else "still", target_text(target), str(tick), *vals])
        md += [f"#### {lbl} ({unit})", "", md_table(["Aim", "Shooter network", "Shooter", "Target", "Tick", *map(nm, order)], body), ""]

    if W:
        md += ["## Weapons", "",
               "One section per weapon, one table per test with every metric. **Bold** = the test's main metric. Verdict per metric: "
               "best / behind when measurable, else within noise. \"Registration\" = how F51's release notes say that weapon registers hits "
               "(client = the shooter's client reports hits, the server checks them; server = the server decides; hybrid = both).", ""]
        lagm = lag_test_marks(rows, W.nc)
        for gname, keys in W.groups():
            ts = W.tests(keys)
            if not ts and not ("lg" in keys and lagm):
                continue
            md += [f"### {gname}", ""]
            if "lg" in keys and lagm:
                md += [f"#### Lag test (see above): damage lost — {verdict_text(lagm, W.name, 'low')}", ""]
            for s in ts:
                info = [f"id `{s['id']}`", f"weapon {w['weapons'].get(s['weapon'], s['weapon'])}", f"aim {w['aims'].get(s['aim'], s['aim'])}",
                        f"network {WP_NETS.get(s['net'], s['net'])}", f"shooter {s['shooter']}", f"target {s['target']}", f"tick {s['tick']}"]
                if s.get("claim"):
                    info.append(f"registration (F51 release notes): {s['claim']}")
                info.append("runs: " + ", ".join(f"{W.name[nk]} {s['runs'].get(nk, 0)}" for nk in W.nc))
                md += [f"#### {W.what(s)}", "", " · ".join(info)]
                if s.get("approx"):
                    md.append(f"Approximate: {s['approx']}")
                for nk in W.nc:
                    if s["warn"].get(nk):
                        md.append(f"Warning, {W.name[nk]}: {'; '.join(s['warn'][nk])}")
                body = []
                for m in W.metrics(s):
                    mm = W.meta(m)
                    label = f"**{mm['label']}**" if m in s["head"] else mm["label"]
                    body.append([f"{label} (`{m}`)", *(cell(s["cells"].get(nk, {}).get(m), mm["unit"]) for nk in W.nc),
                                 verdict_text(W.marks(s, m), W.name, mm["better"])])
                md += ["", md_table(["Metric", *(W.name[nk] for nk in W.nc), "Verdict"], body), ""]
        md += ["## Metric definitions (Weapons)", "",
               md_table(["Metric", "Name", "Better", "Unit", "Definition"],
                        [[f"`{m}`", x[0], BETTER.get(x[1], "not ranked"), x[3], x[2]] for m, x in sorted(w["meta"].items())]), ""]

    data = {
        "about": "UT2004 Netcode Benchmark results, the data of " + PAGE_URL + " (netbench.md: the same as text). "
                 "Ranges are 95 %; marks: win = clearly best, tie = tied for best, behind / worst = measurably behind the best, "
                 "lean-best / lean-worst = best / worst value within noise.",
        "exported": now,
        "netcodes": [{"key": k, **{f: v for f, v in x.items() if f != "key"}} for k, x in lineup.items()],
        "lag_test": {
            "suite": suite, "sources": src, "weights": WEIGHTS,
            "metrics": {m: {"label": a, "unit": u, "definition": d, "common_scenarios": pooled[m]["common"]} for m, (a, u, d) in LAG_METRICS.items()},
            "ranking": [{"place": r["place"], "netcode": r["nk"], "name": nm(r["nk"]), "score": r["score"], "complete": r["complete"],
                         "metrics": {m: {"value": s["v"], "range95": s["ci"], "n": s["n"], "points": s["pts"], "best": s["win"], "tied": s["tie"],
                                         **({"borrowed_from": s["borrowed_from"]} if s.get("borrowed_from") else {})} for m, s in r["stats"].items()}} for r in rows],
            "runs_fields": "one lag test run (Lightning Gun, suite run length) each: aim body / head / miss (shots beside the target) / move (smoothness); "
                           "netem = the shooter's emulated network ('' = clean, ~17 ms); move 1 = the shooter moves; target 'bot' = scripted bot, "
                           "else a live client with that network ('none' = clean); tick = server Hz; shots; unreg_pct = % of the shooter's hits the server didn't register; "
                           "head_shots, head_lost_pct = headshots on the shooter's screen and the % the server didn't score as headshots; "
                           "ghost_pct = % of the miss shots the server counted as hits; snaps = target position corrections in the shooter's view over secs (move runs)",
            "runs": runs,
        },
    }
    if W:
        data["weapons"] = {
            "generated": w.get("generated"), "suite": w.get("suite"), "runs": w.get("runs"), "netcodes": {nk: W.name[nk] for nk in W.nc},
            "metrics": {m: W.meta(m) for m in sorted(w["meta"])},
            "cell_format": "values[netcode][metric] = [value, range95_lo, range95_hi, n] (null = not available)",
            "tests": [{"id": s["id"], "group": g, "name": W.what(s), "weapon": s["weapon"], "weapon_name": w["weapons"].get(s["weapon"], s["weapon"]),
                       "aim": s["aim"], "net": s["net"], "shooter": s["shooter"], "target": s["target"], "tick": s["tick"],
                       "main_metrics": s["head"], "registration": s.get("claim") or None, "approx": s.get("approx") or None,
                       "runs": s["runs"], "warnings": {nk: v for nk, v in s["warn"].items() if v},
                       "marks": {m: W.marks(s, m) for m in W.metrics(s) if W.marks(s, m)},
                       "values": {nk: s["cells"].get(nk, {}) for nk in W.nc}}
                      for g, keys in W.groups() for s in W.tests(keys)],
            "lag_test_marks": lag_test_marks(rows, W.nc),
        }
    return "\n".join(md).rstrip() + "\n", data


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--html", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    raw, w = load(a.html.read_text())
    md, data = build(raw, w)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "netbench.md").write_text(md)
    (a.out / "netbench.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"export: {a.out}/netbench.md ({len(md) // 1024} KB), netbench.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

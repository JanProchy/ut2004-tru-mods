#!/usr/bin/env python3
"""Export the /netcode/ results as text for people and AI assistants (public-web/build.py of ut2004-server runs it).

  showcase-export.py --html PAGE --out DIR

PAGE: docs/netbench-showcase.html or a published copy (its RAW, WEAPONS, LIE, INGRESS and HIGHPING data). Writes
DIR/netbench.md (every number of the page as Markdown tables, with the method and the metric definitions) and
DIR/netbench.json (the same, structured). The score, its tiers and its weights come from scoring.json (scoring.py), the
same spec the page embeds; the lag test pooling and the best / behind marks follow the page's computeOverview and wpMarks
in docs/netbench-showcase.html. Change both together."""
import argparse
import json
import math
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scoring  # noqa: E402
from lag_metrics import counts_of  # noqa: E402

PAGE_URL = "https://therealunreal.net/netcode/"
RUN_COLS = ["netcode", "aim", "netem", "move", "target", "tick", "set_id", "shots", "unreg_pct", "head_shots",
            "head_lost_pct", "ghost_pct", "snaps", "secs", "scenario_id", "seed", "netem_in", "target_in", "ping_ms", "client_fps"]
MOVES_LIKE = {"TRUUTComp_t30": "WSUTComp_V30", "TRUUTComp_t32": "WSUTComp_V30", "TRUUTComp_t91": "WSUTComp_V30", "TRUUTComp_t92": "WSUTComp_V30"}
SCHEMA_VERSION = 2
LAG_KEYS = ("dmg", "ghost", "snaps")
TRUST_FIELDS = ("rate", "ci", "shots", "count", "runs", "ver", "bins", "attempts", "sources", "warning")
LAG_METRICS = {
    "dmg": ("Damage lost", "%", "share of the damage the shooter's client showed (hits, headshots) that the server didn't deal: "
            "unregistered hits plus headshots the server scored as body hits; body and head scenarios"),
    "ghost": ("Ghost hits", "%", "synthetic misses 2–30 UU past the target counted as hits; the rate depends on this gap distribution"),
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


def block(html: str, name: str) -> dict:
    m = re.search(rf"/\* {name}:BEGIN[^\n]*\*/\nconst {name} = (\{{.*?\}});\n/\* {name}:END \*/", html, re.S)
    return json.loads(m.group(1)) if m else {}


def load(html: str) -> tuple[dict, dict, dict]:
    raw = json.loads(re.search(r"^const RAW = (\{.*\});$", html, re.M).group(1))
    return raw, block(html, "WEAPONS"), {k: block(html, k) for k in ("LIE", "INGRESS", "HIGHPING", "SCORING", "VERSIONS")}


# ---------- lag test (page: countsOf, byScenario, computeOverview, metricPts) ----------
def lag_runs(raw: dict) -> list[dict]:
    runs = [dict(zip(RUN_COLS, r)) for r in raw["runs"]]
    for r in runs:
        r["netem"], r["target"] = raw["netems"][r["netem"]], raw["targets"][r["target"]]
    return runs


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




def is_high_ping_run(r: dict) -> bool:
    netem = r.get("netem") or ""
    return "40ms" in netem or "65ms" in netem


def lag_overview(runs: list[dict], lineup: dict, spec: dict, manifest=None) -> tuple[list[dict], dict]:
    required = {tuple(row[:-1]): row[-1] for row in manifest or []}
    if required:
        runs = [r for r in runs if scen_key(r) in required]
    else:  # Archived pages predate ranked_lag.
        runs = [r for r in runs if r["tick"] == 90 and not is_high_ping_run(r)]
    pooled = {}
    for m in LAG_KEYS:
        scen = by_scenario(runs, m)
        nks = list(dict.fromkeys(nk for o in scen.values() for nk in o))
        if required:
            aims = {"dmg": ("body", "head"), "ghost": ("miss",), "snaps": ("move",)}[m]
            keys = [k for k in required if k[0] in aims]
            use = [scen.get(k, {}) for k in keys]
            nks = [nk for nk in nks if all(len(scen.get(k, {}).get(nk, {}).get("runs", [])) == required[k] for k in keys)]
        else:
            use = [o for o in scen.values() if all(nk in o for nk in nks)]
        stats = {}
        for nk in nks if use else []:
            mean = t = obs = exp = inv_n = 0
            for o in use:
                a = o[nk]
                p = a["k"] / a["n"]
                mean += p / len(use)
                t += a["n"]
                inv_n += 1 / a["n"]
                if len(a["runs"]) < 2:
                    continue
                obs += sum((k - p * n) ** 2 for k, n in a["runs"]) / (len(a["runs"]) - 1)
                exp += sum(p * n * (1 if m == "snaps" else 1 - p) for _, n in a["runs"]) / len(a["runs"])
            if not t:
                continue
            phi = max(1, obs / exp) if exp > 0 else 1
            effective = len(use) ** 2 / inv_n / phi
            stats[nk] = {"v": mean if m == "snaps" else 100 * mean,
                         "ci": poisson_rate(mean * effective, effective) if m == "snaps" else wilson(mean * effective, effective), "n": t}
        pooled[m] = {"stats": stats, "common": len(use)}

    rows = []
    for nk in dict.fromkeys(r["netcode"] for r in runs):
        stats = {}
        for m in LAG_KEYS:
            if nk in pooled[m]["stats"]:
                stats[m] = dict(pooled[m]["stats"][nk])
            elif not required and m == "snaps" and MOVES_LIKE.get(nk) in pooled["snaps"]["stats"]:
                stats[m] = dict(pooled["snaps"]["stats"][MOVES_LIKE[nk]], borrowed_from=lineup.get(MOVES_LIKE[nk], {}).get("name", MOVES_LIKE[nk]))
        if stats or required:
            rows.append({"nk": nk, "stats": stats})
    for m in LAG_KEYS:
        have = [r for r in rows if m in r["stats"]]
        val = lambda r: js_round(r["stats"][m]["v"] * 1000)  # noqa: E731
        for r in have:
            r["stats"][m]["place"] = 1 + sum(val(o) < val(r) for o in have)
        best_hi = min((r["stats"][m]["ci"][1] for r in have if r["stats"][m]["place"] == 1), default=0)
        for r in have:
            s = r["stats"][m]
            s["win"] = s["place"] == 1
            s["tie"] = not s["win"] and s["ci"][0] <= best_hi
            s["pts"] = scoring.points(s["v"], spec["metrics"][m]["scale"])
    measured = LAG_KEYS if required else [m for m in LAG_KEYS if any(m in r["stats"] for r in rows)]
    for r in rows:
        r["complete"] = all(m in r["stats"] for m in measured)   # all lag test metrics (the Lightning Gun weapon test)
    rows.sort(key=lambda r: (not r["complete"], r["stats"].get("dmg", {}).get("v", 999)))
    return rows, pooled


def rankings(rows: list[dict], extra: dict, spec: dict) -> tuple[dict, dict]:
    """Per netcode: every scored metric (lag test, network, trust) on the spec's fixed scales; per preset: the ranking
    with tiers (scoring.score_rows). Incomplete netcodes come last, never with a silently smaller denominator."""
    lie, ing, hp = ((extra.get(k) or {}).get("netcodes") or {} for k in ("LIE", "INGRESS", "HIGHPING"))
    per = {}
    for r in rows:
        nk = r["nk"]
        ms = {m: scoring.lag_metric(r["stats"].get(m), m, spec) for m in LAG_KEYS}
        if ms["snaps"] and r["stats"]["snaps"].get("borrowed_from"):
            ms["snaps"]["borrowed_from"] = r["stats"]["snaps"]["borrowed_from"]
        ms["net"] = scoring.network(ing.get(nk), hp.get(nk), spec)
        ms["trust"] = scoring.trust(lie.get(nk), spec)
        per[nk] = ms
    ranks = {name: scoring.score_rows(per, p["weights"]) for name, p in spec["presets"].items()}
    stock = {}
    for r in rows:
        if r["nk"] == "stock":
            stock.update({m: r["stats"][m]["v"] for m in ("dmg", "ghost") if m in r["stats"]})
    if "stock" in per:
        stock.update({k: c["value"] for k, c in per["stock"]["net"]["components"].items()})
    stock.update({f"trust.{t}": e["rate"] for t, e in ((lie.get("stock") or {}).items()) if t in spec["metrics"]["trust"]["tests"] and isinstance(e, dict) and e.get("rate") is not None})
    for w in scoring.anchor_drift(stock, spec):
        print(f"export: warning: {w}", file=sys.stderr)
    return per, ranks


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
    def __init__(self, w: dict, lineup: dict, spec: dict):
        self.w = w
        self.spec = spec
        self.nc = [k for k in lineup if k in w["netcodes"]] + [k for k in w["netcodes"] if k not in lineup]
        self.name = {k: lineup.get(k, {}).get("name") or w["netcodes"][k] for k in self.nc}

    def meta(self, m: str) -> dict:
        x = self.w["meta"].get(m) or [m, None, "", ""]
        return {"label": x[0], "better": x[1], "desc": x[2], "unit": x[3]}

    def cls(self, c, m: str):
        """Gate class of a cell (scoring.weapon_cell_class): None for descriptive metrics."""
        mm = self.meta(m)
        return scoring.weapon_cell_class(c, mm["better"], mm["unit"], self.spec)

    def marks(self, s: dict, m: str) -> dict:
        better = self.meta(m)["better"]
        if not better:
            return {}
        # min-n gate (scoring.json min_n.weapons): only "ok" cells (enough data or exposure, and a 95 % range) take part
        cells = [(nk, s["cells"].get(nk, {}).get(m)) for nk in self.nc]
        return wp_marks([x for x in ((nk, wp_score(c, better)) for nk, c in cells if self.cls(c, m) == "ok") if x[1]])

    def gate_json(self, s: dict) -> dict:
        """A test's gate lists for netbench.json (only the non-empty ones)."""
        out = {}
        for key, cl in (("insufficient", "small"), ("no_range95", "norange")):
            d = {nk: ms for nk in self.nc if (ms := sorted(m for m, c in s["cells"].get(nk, {}).items() if self.cls(c, m) == cl))}
            if d:
                out[key] = d
        few = {m: x for m in self.metrics(s) if self.meta(m)["better"] and (x := self.few(s, m))}
        if few:
            out["few"] = few
        return out

    def few(self, s: dict, m: str):
        """Why a ranked metric has no verdict: fewer than 2 cells pass the gate. None when >= 2 pass."""
        cs = [self.cls(s["cells"].get(nk, {}).get(m), m) for nk in self.nc]
        if cs.count("ok") >= 2:
            return None
        return "insufficient data" if "small" in cs else "no 95% range" if "norange" in cs else "fewer than 2 values"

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


def lag_test_ok(rows: list[dict], nc: list[str], spec: dict) -> list[dict]:
    return [r for r in rows if r["complete"] and r["stats"].get("dmg", {}).get("ci") and (r["stats"]["dmg"].get("n") or 0) >= spec["min_n"]["weapons"]["min_n"]
            and r["nk"] in nc]


def lag_test_marks(rows: list[dict], nc: list[str], spec: dict) -> dict:
    """The lag test as the Lightning Gun's main test (page: wpLagTest): damage lost of the Weapons tab's netcodes (min-n gated)."""
    have = lag_test_ok(rows, nc, spec)
    if len(have) < 2:
        return {}
    return wp_marks([(r["nk"], [r["stats"]["dmg"]["v"], *r["stats"]["dmg"]["ci"]]) for r in have])


# ---------- output ----------
def cell(c, unit: str, cls=None) -> str:
    """A Weapons cell as text. cls (scoring.weapon_cell_class): "empty" = no value; "small" = value and n only, marked
    insufficient (no range: it takes no part anyway); "norange"/"ok"/None (descriptive) = as measured."""
    if not c or c[0] is None:
        return "–"
    if cls == "empty":
        return "– (n=0)"
    txt = wp_fmt(c[0], unit)
    if cls == "small":
        if unit in scoring.load()["min_n"]["weapons"].get("per_minute_units", []):
            mins = scoring.per_minute_exposure(c)
            return txt + (f" {mins:.2f} min" if mins is not None else "") + " (insufficient)"
        return txt + (f" n={c[3]:g}" if c[3] is not None else "") + " (insufficient)"
    lo, hi = (wp_fmt(x, unit, True) for x in c[1:3]) if c[1] is not None else (None, None)
    if lo is not None and not lo == hi == wp_fmt(c[0], unit, True):
        txt += f" [{lo}, {hi}]"
    if c[3] is not None:
        txt += f" n={c[3]:g}"
    return txt


def verdict_text(marks: dict, name: dict, better, few=None) -> str:
    if not better:
        return "not ranked"
    if few:
        return few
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


def git(*args: str):
    try:
        out = subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def provenance(suite: str = "std1") -> dict:
    """Git revision of this checkout and the last commit of every file that produces the published data."""
    files = {"page": "../../docs/netbench-showcase.html", "scoring": "scoring.json", "exporter": "showcase-export.py",
             "lineup": "lineup.json", "suite": f"suite-{suite}.txt", "lag_test": "showcase-lag.py", "weapons": "showcase-weapons.py",
             "weapon_metrics": "wmetrics.py", "client_trust": "showcase-lie.py", "inbound": "showcase-ingress.py",
             "lag_metrics": "lag_metrics.py", "tick_study": "tick_study.py", "suite_120": "suite-std1-120.txt",
             "high_ping": "showcase-highping.py", "run": "run.sh", "server": "server-bench.sh"}
    return {"repo": "JanProchy/ut2004-tru-mods", "git_rev": git("rev-parse", "HEAD"),
            "dirty": None if git("rev-parse", "HEAD") is None else bool(git("status", "--porcelain", "--", ".", "../../docs/netbench-showcase.html")),
            "files": {k: {"path": f"tools/netbench/{f}".replace("tools/netbench/../../", ""), "last_commit": git("log", "-1", "--format=%H", "--", f)}
                      for k, f in files.items()}}


def bench_conditions(raw: dict, lineup: dict) -> dict:
    """What the published numbers were measured under: from run.sh / server-bench.sh defaults, the runs and the
    netcode ini variants (tools/netbench/netcodes). The standard suite uses the defaults (suite-std1.txt sets only
    aim, network, seeds, movement, target, tick and weapon)."""
    def grab(path: str, pat: str):
        try:
            m = re.search(pat, (HERE / path).read_text())
        except OSError:
            return None
        return m.group(1) if m else None
    run_sh = HERE / "run.sh"
    pkgs = {}
    try:
        txt = run_sh.read_text()
        for aim, pat in (("lie-body", r"== lie-body \]\]; then PBDEF=(\w+)"),
                         ("lie", r"lie-eye\)\$ \]\]; then PBDEF=(\w+)"), ("weapons", r"knock\)\$ \]\]; then PBDEF=(\w+)"),
                         ("move", r"== move \]\]; then PBDEF=(\w+)"), ("lg", r"else PBDEF=(\w+)")):
            m = re.search(pat, txt)
            pkgs[aim] = m.group(1) if m else None
    except OSError:
        pass
    fps = [r[19] for r in raw.get("runs", []) if len(r) > 19 and r[19] is not None]
    ticks = Counter((r[1], r[5]) for r in raw.get("runs", []))
    rewind = {}
    for nk in lineup:
        v = grab(f"netcodes/{nk}.ini", r"(?im)^MaxHitscanRewind\s*=\s*([0-9.]+)")
        rewind[nk] = float(v) if v else None
    return {
        "game": "UT2004 OldUnreal 3374 Preview 23 (server and clients)",
        "map": (raw.get("suite") or {}).get("map") or grab("run.sh", r'MAP="\$\{8:-([^}]+)\}"'),
        "mode": grab("server-bench.sh", r"game=([\w.]+)"),
        "players": "1 shooter client vs 1 target (scripted bot or a second live client); smoothness runs: an observing client and a moving client; no other players, no bots",
        "client_fps_cap_doc": "Requested setting only. See lag_test.runs[].client_fps for measured rates.",
        "lag_client_fps_observed": {"min": min(fps), "max": max(fps), "runs": len(fps)} if fps else None,
        "client_fps_cap": int(grab("run.sh", r'FPS="\$\{FPS:-(\d+)\}"') or 0) or None,
        "client_netspeed": int(grab("run.sh", r'NETSPEED="\$\{NETSPEED:-(\d+)\}"') or 0) or None,
        "server_tick_hz": sorted({r[5] for r in raw.get("runs", [])}),
        "lag_runs_per_aim_and_tick": {f"{a}@{t}": n for (a, t), n in sorted(ticks.items())},
        "suite": raw.get("suite"),
        "max_hitscan_rewind": rewind,
        "max_hitscan_rewind_doc": "seconds, from the netcode's bench ini variant (tools/netbench/netcodes/<key>.ini); null = not set by the bench, the package's own default applies",
        "bench_packages": pkgs,
        "bench_packages_doc": "run.sh defaults: TRUNetBench package per test kind (lg = Lightning Gun lag test, move = smoothness, weapons = other weapons and aims, lie-body = lateral trials, lie = other lying-client tests)",
        "network": "Linux tc netem in the client container on top of a real ~17 ms route: outbound (eth0) for the lag test and weapons; outbound plus inbound (eth0 + ifb0) for the inbound/asymmetric and high-ping tests",
    }


def f1(x) -> str:
    return "–" if x is None else f"{x:.1f}"


def rng(r) -> str:
    return "" if not r else f" [{r[0]:.1f}, {r[1]:.1f}]"


def score_md(spec: dict, per: dict, ranks: dict, nm, lie: dict) -> list[str]:
    """netbench.md: the score (scoring.json), both preset rankings with tiers, client trust and network."""
    M = spec["metrics"]
    ed = spec["presets"][spec["default_preset"]]
    wtxt = lambda p: " + ".join(f"{w}·{M[m]['label'].lower()}" for m, w in p["weights"].items() if w > 0)  # noqa: E731
    out = [f"## Score (scoring spec `{spec['id']}` {spec['version']}, tools/netbench/scoring.json)", "",
           f"- Damage, ghost and network use fixed historical Stock references for zero points. Smoothness uses an absolute scale (anchors: {spec['anchors_from']}) "
           "The anchors are fixed numbers, so adding or hiding a netcode never moves another one's points. Worse than Stock = 0 points.",
           "- Scales: " + "; ".join(f"{M[m]['label']} {M[m]['scale']['full_at']}–{M[m]['scale']['zero_at']} {M[m]['unit']}" for m in ("dmg", "ghost", "snaps"))
           + "; Network = mean of " + ", ".join(f"{k} 0–{c['scale']['zero_at']} %" for k, c in M["net"]["components"].items()) + ".",
           f"- **Client trust**: {M['trust']['formula']} Severities (editorial): " + "; ".join(f"{d['label']} {d['severity']} (Stock {d['stock_rate']} %): {d['why']}" for d in M["trust"]["tests"].values()) + ".",
           f"- **{ed['label']}** (the page's default; the weights are an editorial judgement, not a measurement): ({wtxt(ed)}) / {sum(ed['weights'].values())}. "
           f"Smoothness weighs 0: {ed['why']['snaps']}.",
           *(f"- **{p['label']}**: ({wtxt(p)}) / {sum(p['weights'].values())}." for k, p in spec["presets"].items() if k != spec["default_preset"]),
           f"- **Incomplete**: {spec['composite']['incomplete']}",
           f"- **Range**: {spec['ci']['composite']}",
           f"- **Tiers**: {spec['tiers']['method']}", ""]

    def mcell(m, x):
        if m == "trust":
            return "–" if not x.get("complete") else f"{x['points']:.1f}{rng(x['points_range'])}"
        unit = "/min" if m == "snaps" else "%"
        if not x or x.get("points") is None:
            return "–" if not x or not x.get("missing") else "missing: " + ", ".join(x["missing"])
        return f"{x['value']:.2f}{unit} ({x['points']:.0f} pts)"

    for key, p in spec["presets"].items():
        out += [f"### Ranking: {p['label']}", ""]
        body = []
        active = [m for m, weight in p["weights"].items() if weight > 0]
        for r in ranks[key]:
            ms = per[r["netcode"]]
            body.append([r["tier"], nm(r["netcode"]), "–" if r["score"] is None else f"{r['score']:.1f}{rng(r['score_range95'])}",
                         *(mcell(m, ms[m]) for m in active),
                         ", ".join(M[m]["label"] + (" (" + "; ".join(f"{t}: {x.get('label', 'pending')}" for t, x in r["pending"][m].items()) + ")" if m in r.get("pending", {}) else "") for m in r["missing"]) or ""])
        out += [md_table(["Tier", "Netcode", "Score [sensitivity range]", *("Client trust pts" if m == "trust" else M[m]["label"] for m in active), "Missing (unranked)"], body), ""]

    T = M["trust"]["tests"]
    out += ["### Client trust (lying client)", "",
            "Rates count server registrations during spoof attempts (n = paired shots). The local trace cannot confirm claim transmission or establish causality. "
            "Trust uses fixed historical Stock references. Lateral trials balance both sides and hold aim until server confirmation. Gaps describe client aim.", ""]
    body = []
    for nk in per:
        row = lie.get(nk) or {}
        cells = []
        for t in T:
            e = row.get(t)
            cells.append("–" if not e else f"{e['rate']:.1f}{rng(e.get('ci'))} n={e.get('shots')}")
        if row.get("body", {}).get("warning"):
            cells[list(T).index("body")] += " (check gap curve)"
        tr = per[nk]["trust"]
        body.append([nm(nk), *cells, f"{tr['points']:.1f}{rng(tr['points_range'])}" if tr.get("complete") else "incomplete (" + ", ".join(
            f"{t}: {tr['pending'][t].get('label', 'pending')}" if t in tr.get("pending", {}) else t for t in tr["missing"]) + ")"])
    out += [md_table(["Netcode", *(f"{d['label']} %" for d in T.values()), "Trust pts"], body), ""]

    out += ["### Network (inbound jitter and high ping)", "", f"Damage lost %; {M['net']['entry_value']}", ""]
    body = []
    for nk in per:
        n = per[nk]["net"]
        c = n["components"]
        body.append([nm(nk), *(f"{c[k]['value']:.2f}{rng(c[k]['range95'])} ({c[k]['points']:.0f} pts)" if k in c else "–" for k in M["net"]["components"]),
                     f"{n['points']:.0f}" if n.get("complete") else "incomplete (" + ", ".join(n["missing"]) + ")"])
    out += [md_table(["Netcode", *M["net"]["components"], "Network pts"], body), ""]
    return out


def build(raw: dict, w: dict, extra: dict | None = None, spec: dict | None = None) -> tuple[str, dict]:
    extra = extra or {}
    spec = spec or scoring.load()
    lineup = {n["key"]: n for n in raw.get("lineup", [])}
    nm = lambda nk: lineup.get(nk, {}).get("name") or (w.get("netcodes") or {}).get(nk) or nk  # noqa: E731
    runs = lag_runs(raw)
    rows, pooled = lag_overview(runs, lineup, spec, raw.get("ranked_lag"))
    per, ranks = rankings(rows, extra, spec)
    lie = (extra.get("LIE") or {}).get("netcodes") or {}
    src, suite = raw.get("src", {}), raw.get("suite") or {}
    # a suite other than the default has its own page, manifest and export: /netcode/<suite>/
    suite_name = suite.get("name") or "std1"
    page_url = PAGE_URL if suite_name == "std1" else f"{PAGE_URL}{suite_name}/"
    W = Weapons(w, lineup, spec) if w.get("scen") else None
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
        lagm = lag_test_marks(rows, W.nc, spec)
        for gname, keys in W.groups():
            if "lg" in keys and lagm:
                tests.append({"group": gname, "id": "lag-test", "name": "Lag test (body + head, all networks)", "metric": "Damage lost", "marks": lagm,
                              "ok": {r["nk"] for r in lag_test_ok(rows, W.nc, spec)}})
            for s in W.tests(keys):
                m0 = s["head"][0]
                tests.append({"group": gname, "id": s["id"], "name": W.what(s), "metric": W.meta(m0)["label"], "marks": W.marks(s, m0), "s": s,
                              "ok": {nk for nk in W.nc if W.cls(s["cells"].get(nk, {}).get(m0), m0) == "ok"}})

    cal7 = (extra.get("INGRESS") or {}).get("cal7")
    network_note = (
        "Network uses four matched connections per scored cell on DM-Rankin at 90 Hz: the cal7 study, and for TUS's own "
        "package the TUS study paired with it on the same network draws, run in TUS's game type. "
        "Only Network varies in the 20,000 resamples. The other components are the published ones, so the "
        "resampled scores and places are recomputed whenever they change. Other components retain historical inputs "
        "including the WSUTComp attribution failure. The other failure was an unscored F51 control. "
        "The archive screen flagged motion in 57 of 715 runs. See "
        "https://github.com/JanProchy/ut2004-server/blob/ca7756a/docs/netbench-archive-2026-12-15.md . "
        "Head loss counts all head attempts without a registered headshot, including misses. "
        "The central 95% of resamples have uncertain coverage with four draws. "
        "Pairwise differences are exploratory with no multiplicity adjustment. "
        "The score sensitivity range also includes finite-count uncertainty."
        if cal7 else "Each scored Network profile uses one connection per netcode. Shot ranges omit variation between connections."
    )
    if cal7 and cal7.get("source") == "suite":
        network_note = (
            f"Network uses four matched connections per scored cell on {cal7.get('map') or 'the suite map'} at 90 Hz: rows of "
            f"the suite {cal7['suite']} itself (net-*), with the same four shaping seeds for every netcode and a fixed bench "
            "instance per draw. A netcode without all 32 of these runs has no Network score and is not ranked by a preset "
            "that weights Network. "
            "Only Network varies in the 20,000 resamples. The other components are the published ones. "
            "Head loss counts all head attempts without a registered headshot, including misses. "
            "The central 95% of resamples have uncertain coverage with four draws. "
            "Pairwise differences are exploratory with no multiplicity adjustment. "
            "The score sensitivity range also includes finite-count uncertainty. "
            "The score scales are anchored to Stock on DM-Rankin."
        )
    if (extra.get("INGRESS") or {}).get("pending"):
        network_note = ("Network has no inputs on this page: the matched-connection study on this suite's map is not "
                        "measured yet, so no netcode is ranked.")
    md = [f"# UT2004 Netcode Benchmark: results",
          "",
          f"Source: {page_url} · this file: {page_url}netbench.md · structured data: {page_url}netbench.json · exported {now}",
          "",
          "Values are pooled over runs. Brackets indicate approximate 95 % ranges for individual rates and sensitivity ranges for scores and trust "
          "(in the value's unit); `n` = sample size (mostly shots; lag test snaps: minutes). Compare the two intervals directly. "
          "\"within noise\" = the ranges overlap. This does not establish equivalence.",
          "",
          "## How the benchmark works",
          "",
          "- Scripted players shoot scripted targets on a real UT2004 server (dedicated server + real game clients, bots move the pawns), the same way on every netcode.",
          "- Ghost hits use scripted misses 2–30 UU past the target. Their frequency depends on this synthetic distribution.",
          "- " + network_note,
          "- The shooter's client logs what it saw (hits, damage, headshots), the server logs what it dealt. The difference: unregs, dropped headshots, ghost hits.",
          "- Network conditions are emulated with Linux netem on the shooter's (and sometimes the target's) link: clean (~17 ms), 25±8 ms with 0.5 % loss, 30±15 ms pareto with 1 % loss.",
          f"- Same test for everyone: game scenarios and game seeds match across netcodes. Actual target movement can differ, including long stationary stretches. The historical runs use independent jitter and loss draws (standard suite `{suite.get('name', '?')}`, {suite.get('secs', '?')} s per run). A new netcode version is measured again and replaces the old numbers.",
          "- Lag test: Lightning Gun with ping, jitter, packet loss and dodging. Ranked by a score (below).",
          "- Weapons: every weapon and fire mode, plus knockback, shield angle, combos and translocator. Per test: best / behind by the 95 % ranges, no score.",
          "- The lag test and the weapons use unmodified, honest clients. A lying client is tested separately (Client trust: fake headshot, fake hit beside / above the target, wallbang through a wall; see \"Client trust\" below) and is part of the score.",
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
               "Best / worst value within noise = the netcode has the best / worst value, but the ranges overlap. "
               f"Only cells with n ≥ {spec['min_n']['weapons']['min_n']} (/min: ≥ {spec['min_n']['weapons']['min_minutes']:g} min observed) and a 95 % range get a mark or count here "
               "(scoring.json min_n.weapons); \"Tests qualified\" = the tests where the netcode's cell passes.", ""]
        tally = []
        for nk in W.nc:
            ks = {k: [f"{t['group']}: {t['name']} ({t['metric']})" for t in tests if t["marks"].get(nk) in kinds]
                  for k, kinds in (("best", ("win",)), ("tie", ("tie",)), ("behind", ("behind", "worst")), ("lw", ("lean-worst",)), ("lb", ("lean-best",)))}
            tally.append([W.name[nk], str(len(ks["best"]) + len(ks["tie"])), str(len(ks["behind"])), str(sum(nk in t["ok"] for t in tests))])
            md += [f"### {W.name[nk]}", ""]
            for k, label in (("best", "Clearly best"), ("tie", "Tied for best"), ("behind", "Measurably behind the best"),
                             ("lw", "Worst value, within noise"), ("lb", "Best value, within noise")):
                md.append(f"- {label} ({len(ks[k])}): " + ("; ".join(ks[k]) if ks[k] else "none"))
            md.append("")
        md += [md_table(["Netcode", "Best or tied (measurable)", "Behind (measurable)", "Tests qualified"], tally), ""]

    md += score_md(spec, per, ranks, nm, lie)
    if cal7:
        in_suite = cal7.get("source") == "suite"
        md += ["### Network draws" if in_suite else "### Network draws and supplemental damage", "",
               "Rates follow draw order." if in_suite else
               "Rates follow draw order. Records below 50 never score. Distinct damage times include all qualifying damage.", ""]
        observations = []
        for block in ("INGRESS", "HIGHPING"):
            for key, row in extra[block]["netcodes"].items():
                for label, entry in row.items():
                    if "connections" not in entry:
                        continue
                    def rates(field):
                        return ", ".join(f"{100 * (1 - c[field] / c['shots']):.1f}" for c in entry["connections"])
                    observations.append([nm(key), label, rates("hits"), rates("head_hits") if "hl" in entry else "–"]
                                        + ([] if in_suite else [str(entry["below_cutoff_records"]), str(entry["any_damage_events"])]))
        md += [md_table(["Package", "Cell", "Missed %", "Head loss %"]
                        + ([] if in_suite else ["Records below 50", "Distinct damage times"]), observations), ""]
        for preset, pairs in cal7["differences"].items():
            md += [f"### {spec['presets'][preset]['label']} paired score differences", "",
                   md_table(["A", "B", "A − B", "Network-only resample range"],
                            [[nm(p["a"]), nm(p["b"]), f"{p['difference']:.2f}",
                              " to ".join(f"{v:.2f}" for v in p["network_only_range"])] for p in pairs]), ""]
    md += ["## Lag test (Lightning Gun)", "",
           "Scenarios: aim (body, head, near miss, move = the target dodges and the shooter tracks it) × network × shooter still/moving × target (scripted bot or live client with its own network) × server tickrate. "
           "The standard ranking weights core scenarios equally. Damage n counts attempts. Approximate ranges use Wilson (rates) or Poisson (snaps per minute) with effective exposure for equal scenario weights, "
           "widened by the overdispersion φ = max(1, between-run variance / variance of the count model).", ""]
    md += [f"- **{lbl}** ({unit}, lower is better, {pooled[m]['common']} scenarios): {desc}." for m, (lbl, unit, desc) in LAG_METRICS.items()]
    md += ["- Best / tied = the 95 % range overlaps the best one's (per metric; the score's tiers are above).", "",
           "### Values", ""]
    lag_cell = lambda s, unit: "–" if not s else (f"{s['v']:.2f} [{s['ci'][0]:.2f}, {s['ci'][1]:.2f}]" + (" best" if s["win"] else " tied" if s["tie"] else "")  # noqa: E731
                                                     + (f" (from {s['borrowed_from']})" if s.get("borrowed_from") else ""))
    md += [md_table(["Netcode", "Damage lost %", "Ghost hits %", "Snaps/min", "Data"],
                    [[nm(r["nk"]), lag_cell(r["stats"].get("dmg"), "%"), lag_cell(r["stats"].get("ghost"), "%"), lag_cell(r["stats"].get("snaps"), "/min"), src_text(r["nk"])] for r in rows]), ""]
    md += ["### Per scenario", "", "Damage lost is the mean fraction lost per attempt. Values by scenario (no range), `runs` = repeats.", ""]
    order = [r["nk"] for r in rows]
    for m, (lbl, unit, _) in LAG_METRICS.items():
        scen = by_scenario(runs, m)
        body = []
        for (aim, netem, move, target, tick), by_nc in scen.items():
            vals = []
            for nk in order:
                a = by_nc.get(nk)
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
               "best / behind when measurable, else within noise. "
               f"Ranked metrics only: \"(insufficient)\" = 0 < n < {spec['min_n']['weapons']['min_n']} (/min: under {spec['min_n']['weapons']['min_minutes']:g} min observed), "
               "no mark and not in any verdict; a value without a range has no 95 % range, so no mark either; \"– (n=0)\" = no value. "
               "Verdict \"insufficient data\" / \"no 95% range\" = fewer than 2 netcodes pass. "
               "\"Registration\" = how F51's release notes say that weapon registers hits "
               "(client = the shooter's client reports hits, the server checks them; server = the server decides; hybrid = both).", ""]
        lagm = lag_test_marks(rows, W.nc, spec)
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
                    body.append([f"{label} (`{m}`)", *(cell(c, mm["unit"], W.cls(c, m)) for c in (s["cells"].get(nk, {}).get(m) for nk in W.nc)),
                                 verdict_text(W.marks(s, m), W.name, mm["better"], mm["better"] and W.few(s, m))])
                md += ["", md_table(["Metric", *(W.name[nk] for nk in W.nc), "Verdict"], body), ""]
        md += ["## Metric definitions (Weapons)", "",
               md_table(["Metric", "Name", "Better", "Unit", "Definition"],
                        [[f"`{m}`", x[0], BETTER.get(x[1], "not ranked"), x[3], x[2]] for m, x in sorted(w["meta"].items())]), ""]

    def ranking_json(key: str) -> list[dict]:
        return [{"tier": r["tier"], "place": r["place"], "netcode": r["netcode"], "name": nm(r["netcode"]), "score": r["score"],
                 "score_range95": r["score_range95"], "complete": r["complete"], "missing": r["missing"], **({"pending": r["pending"]} if r.get("pending") else {}),
                 **({"network_resampling": extra["INGRESS"]["netcodes"][r["netcode"]]["cal7"]["presets"][key]}
                    if cal7 and key in extra["INGRESS"]["netcodes"].get(r["netcode"], {}).get("cal7", {}).get("presets", {}) else {}),
                 "points": {m: (per[r["netcode"]][m] or {}).get("points") for m in scoring.METRICS}} for r in ranks[key]]

    # what the version before the current one measured on this suite ("Compare with previous version" on the page)
    versions = extra.get("VERSIONS") or {}
    previous = {k: v for k, v in (versions.get("netcodes") or {}).items()
                if versions.get("suite") == suite_name and k in per and not src.get(k, {}).get("previous")}
    if previous:
        def pv(x, unit="", key="value", rk="range95"):
            if not x or x.get(key) is None:
                return "not measured"
            r = x.get(rk)
            return f"{x[key]:.2f}{unit}" + (f" [{r[0]:.2f}, {r[1]:.2f}]" if r else "")
        def pairs(k, v):
            for m, unit, key, rk in (("dmg", "%", "value", "range95"), ("net", "%", "value", "range95"), ("ghost", "%", "value", "range95"),
                                     ("snaps", "/min", "value", "range95"), ("trust", " pts", "points", "points_range")):
                yield [nm(k), v["version"] or v["was"], spec["metrics"][m]["label"], pv(v["metrics"].get(m), unit, key, rk), pv(per[k][m], unit, key, rk)]
        md += ["", "## Compared with the previous version", "",
               "The version before the current one, same suite and scoring. Ranges that overlap mean no clear difference.", "",
               md_table(["Netcode", "Previous version", "Metric", "Previous", "Current"], [row for k, v in previous.items() for row in pairs(k, v)]), ""]

    ed_key = spec["default_preset"]
    ed_by = {r["netcode"]: r for r in ranks[ed_key]}
    data = {
        "schema_version": SCHEMA_VERSION,
        "about": "UT2004 Netcode Benchmark results, the data of " + page_url + " (netbench.md: the same as text). "
                 + network_note + " Metric ranges are approximate. Composite and trust ranges are sensitivity estimates. Marks: win = clearly best, tie = tied for best, behind / worst = measurably behind the best, "
                 "lean-best / lean-worst = best / worst value within noise. The score is editorial (scoring.weights_editorial): "
                 "rankings.<preset> lists it per weight preset with tiers ('=2' = tied with the tier leader at place 2, sensitivity ranges overlap); "
                 "'incomplete' = a weighted metric is missing, so the netcode is not ranked in that preset: its score, score_range95 and place are null, "
                 "missing names the metrics and pending the lying-client tests awaiting a re-run (with the reason).",
        "schema_changelog": {"1": "lag_test.ranking with score/place from (4·dmg+ghost+snaps)/6, lag_test.weights",
                             "2": "adds scoring, rankings, metrics_by_netcode, client_trust, bench, provenance; lag_test.ranking place/score/tier = the default preset's composite; "
                                  "lag_test.weights kept = the default preset's weights; score may be null (incomplete)",
                             "2.7": "Adds previous_versions: per netcode the version before the current one on the same suite (showcase-versions.py).",
                             "2.6": "Adds network_study with matched differences and provenance, network_resampling per preset, "
                                    "and per-connection counts in scored network_inputs. Historical exports omit these fields.",
                             "2.5": "std1-120 netcodes[key].paired.pilot and .core include matched/required counts. Complete samples have 90 and 120 metrics. n is shots or observed minutes for snaps.",
                             "2.4": "Adds network_inputs, measured lag FPS, scenario IDs, game seeds, ingress, ping and lateral bench version.",
                             "2.3": "Scoring 1.5.0 adds client_trust.tests[t].stock_reference with stamp, seed, count and shots for the fixed Stock rate.",
                             "2.2": "Scoring 1.4.0: lag_test.ranked_lag rows [aim, netem, move, target, tick, repeats]. Damage n counts attempts. "
                                    "Trust cells include attempts, paired shots, sources and bins[gap] = [shots, count, rate, lo, hi]. "
                                    "ver is local trace success over attempts, null if unavailable. score_range95 retains its legacy name for sensitivity ranges.",
                             "2.1": "adds studies (additive, schema_version stays 2; called open_measurements in exports of "
                                    "2026-12-13 only): suites outside the standard one, {name, title, why, secs, netcodes: {key: "
                                    "{done, total, last}}}; not part of any ranking. client_trust.other_weapons: the lies with shock "
                                    "and the classic sniper, not part of the trust score"},
        "exported": now,
        "scoring": {"id": spec["id"], "version": spec["version"], "default_preset": ed_key, "weights_editorial": True,
                    "presets": {k: {"label": p["label"], "weights": p["weights"], "weights_editorial": p.get("weights_editorial", False)} for k, p in spec["presets"].items()},
                    "spec": spec},
        "rankings": {k: ranking_json(k) for k in spec["presets"]},
        **({"network_study": {**cal7, "points_by_netcode": {
            k: {field: row["cal7"][field] for field in ("bootstrap", "finite_count")}
            for k, row in extra["INGRESS"]["netcodes"].items() if k in lineup and "cal7" in row
        }}} if cal7 else {}),
        "metrics_by_netcode": per,
        **({"previous_versions": previous} if previous else {}),
        "network_inputs": {name: {k: {p: v for p, v in row.items() if p != "cal7"} for k, row in ((extra.get(block) or {}).get("netcodes") or {}).items() if k in lineup}
                           for name, block in (("inbound", "INGRESS"), ("highping", "HIGHPING"))},
        "client_trust": {"tests": spec["metrics"]["trust"]["tests"], "formula": spec["metrics"]["trust"]["formula"],
                         "total_shots": (extra.get("LIE") or {}).get("total_shots"), "total_runs": (extra.get("LIE") or {}).get("total_runs"),
                         "netcodes": {nk: {**{t: {f: row[t].get(f) for f in TRUST_FIELDS}
                                              for t in spec["metrics"]["trust"]["tests"] if isinstance(row.get(t), dict)},
                                           **({"pending": row["pending"]} if row.get("pending") else {})}
                                      for nk, row in lie.items()},
                         "other_weapons_doc": "above and beside on Shock primary and Classic Sniper, plus head on Classic Sniper (std1 rows lie-*-shock-s*, "
                                              "lie-*-sniper-s*): {key: {weapon: {test: cell}}}; not part of the trust score",
                         "other_weapons": {nk: {w: {t: {f: c.get(f) for f in TRUST_FIELDS}
                                                    for t, c in tests.items() if isinstance(c, dict)}
                                                for w, tests in ws.items() if isinstance(tests, dict)}
                                           for nk, ws in ((extra.get("LIE") or {}).get("weapons") or {}).items()
                                           if nk in lineup and isinstance(ws, dict)}},
        "bench": bench_conditions(raw, lineup),
        "studies": [st for st in ({**{f: m.get(f) for f in ("name", "title", "why", "secs")},
                                   "netcodes": {k: c for k, c in (m.get("netcodes") or {}).items() if k in lineup}}
                                  for m in (raw.get("studies") or raw.get("open") or [])) if st["netcodes"]],
        "provenance": provenance(suite_name),
        "netcodes": [{"key": k, **{f: v for f, v in x.items() if f != "key"}} for k, x in lineup.items()],
        "lag_test": {
            "suite": suite, "ranked_lag": raw.get("ranked_lag"), "sources": src, "weights": spec["presets"][ed_key]["weights"],
            "weights_doc": "the default preset's weights (scoring.json); kept from schema 1, where it was the lag-only {dmg, ghost, snaps}",
            "metrics": {m: {"label": a, "unit": u, "definition": d, "common_scenarios": pooled[m]["common"]} for m, (a, u, d) in LAG_METRICS.items()},
            "ranking_doc": "the lag test values per netcode; place / tier / score = the default preset's composite (rankings), "
                           "points = the fixed-scale points of scoring.json",
            "ranking": [{"place": ed_by[r["nk"]]["place"], "tier": ed_by[r["nk"]]["tier"], "netcode": r["nk"], "name": nm(r["nk"]),
                         "score": ed_by[r["nk"]]["score"], "complete": ed_by[r["nk"]]["complete"], "lag_complete": r["complete"],
                         "metrics": {m: {"value": s["v"], "range95": s["ci"], "n": s["n"], "points": (per[r["nk"]].get(m) or {}).get("points"), "best": s["win"], "tied": s["tie"],
                                         **({"borrowed_from": s["borrowed_from"]} if s.get("borrowed_from") else {})} for m, s in r["stats"].items()}}
                        for r in sorted(rows, key=lambda r: [x["netcode"] for x in ranks[ed_key]].index(r["nk"]))],
            "runs_fields": "one lag test run (Lightning Gun, suite run length) each: aim body / head / miss (shots beside the target) / move (smoothness); "
                           "netem = the shooter's emulated network ('' = clean, ~17 ms); move 1 = the shooter moves; target 'bot' = scripted bot, "
                           "else a live client with that network ('none' = clean); seed = game seed; netem_in / target_in = shooter / target ingress; "
                           "ping_ms and client_fps are measured in game; tick = server Hz; shots; unreg_pct = % of the shooter's hits the server didn't register; "
                           "head_shots, head_lost_pct = headshots on the shooter's screen and the % the server didn't score as headshots; "
                           "ghost_pct = % of the miss shots the server counted as hits; snaps = target position corrections in the shooter's view over secs (move runs)",
            "runs": runs,
        },
    }
    if W:
        data["weapons"] = {
            "generated": w.get("generated"), "suite": w.get("suite"), "runs": w.get("runs"), "netcodes": {nk: W.name[nk] for nk in W.nc},
            "metrics": {m: W.meta(m) for m in sorted(w["meta"])},
            "cell_format": "values[netcode][metric] = [value, range95_lo, range95_hi, n(, minutes)] (null = not available). n = events for /min metrics "
                           "(5th element: exposure minutes), else samples; n = 0 on a non-/min metric: value null. Ranked metrics only (better != null): "
                           "marks and verdicts use cells that pass gate (n >= gate.min_n, /min: minutes >= gate.min_minutes, and a 95 % range); "
                           "insufficient[netcode] lists 0 < n < min_n cells (or /min cells under min_minutes observed), no_range95[netcode] cells with enough data but no range; "
                           "few[metric] = why a test's metric has no verdict (fewer than 2 netcodes pass).",
            "gate": spec["min_n"]["weapons"],
            "tests": [{"id": s["id"], "group": g, "name": W.what(s), "weapon": s["weapon"], "weapon_name": w["weapons"].get(s["weapon"], s["weapon"]),
                       "aim": s["aim"], "net": s["net"], "shooter": s["shooter"], "target": s["target"], "tick": s["tick"],
                       "main_metrics": s["head"], "registration": s.get("claim") or None, "approx": s.get("approx") or None,
                       "runs": s["runs"], "warnings": {nk: v for nk, v in s["warn"].items() if v},
                       "marks": {m: W.marks(s, m) for m in W.metrics(s) if W.marks(s, m)},
                       "values": {nk: {m: ([None, None, None, 0] if W.cls(c, m) == "empty" and c and c[0] is not None else c) for m, c in s["cells"].get(nk, {}).items()} for nk in W.nc},
                       **W.gate_json(s)}
                      for g, keys in W.groups() for s in W.tests(keys)],
            "lag_test_marks": lag_test_marks(rows, W.nc, spec),
        }
    for study in data["studies"]:
        if study["name"] != "std1-120":
            continue
        md += ["## Matched 90 Hz and 120 Hz observations", "",
               "Same package, scenarios and game seeds. Network draws and timing can differ. The pilot has one seed per scenario. "
               "The core has four shot seeds and eight movement seeds. Each scenario weighs equally. "
               "The 62 weapon tests are outside this comparison. These descriptive results do not affect the ranking.", ""]
        for scope in ("pilot", "core"):
            table = []
            for key, study_row in study["netcodes"].items():
                pair = study_row.get("paired", {}).get(scope)
                if not pair:
                    continue
                count = f"{pair['matched']}/{pair['required']}"
                for hz in ("90", "120"):
                    if hz not in pair:
                        table.append([nm(key), count, "pending", "-", "-", "-"])
                        break
                    obs = pair[hz]
                    table.append([nm(key), count, obs["tick"], *[f"{obs[m]['value']:.2f} (n={obs[m]['n']})"
                                  for m in ("dmg", "ghost", "snaps")]])
            if table:
                md += [f"### {scope.title()}", "", md_table(["Netcode", "Pairs", "Measured Hz", "Damage lost %", "Ghost %", "Snaps/min (n in minutes)"], table), ""]
    return "\n".join(md).rstrip() + "\n", data


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--html", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    raw, w, extra = load(a.html.read_text())
    spec = scoring.load()
    if extra.get("SCORING") and extra["SCORING"] != spec:
        print(f"export: the page's SCORING block ({extra['SCORING'].get('version')}) differs from scoring.json ({spec['version']}); "
              "netbench.json follows scoring.json. Run: python3 -I tools/netbench/scoring.py sync-html docs/netbench-showcase.html", file=sys.stderr)
    md, data = build(raw, w, extra, spec)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "netbench.md").write_text(md)
    (a.out / "netbench.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"export: {a.out}/netbench.md ({len(md) // 1024} KB), netbench.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

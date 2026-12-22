#!/usr/bin/env python3
"""Weapon-aware NetBench metrics (bench t21+): every weapon, fire mode and test (aim) of the universal benchmark.

analyze.py calls extend(); the metric catalogue is in docs/netbench/universal-benchmark.md. Every metric is
{"v": value, "lo": CI low, "hi": CI high, "n": sample size, "unit": ...}; CIs are 95 % (Wilson for rates,
Poisson for counts per minute, delta method for ratios, seeded bootstrap for medians and percentiles, so
re-analysing a run gives the same numbers)."""
import bisect
import hashlib
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from suite import bench_version

KV = re.compile(r"(\w+)=(\S*)")
TAG = re.compile(r"(?<![\w.])(NB[A-Z0-9]+) ")

# profile id -> nominal time between shots (s) for the rate-of-fire check; None = not a fixed rate (charge/release)
NOMINAL_FR = {"lg": 1.6, "sniper": 1.33, "shock": 0.7, "shock-alt": 0.6, "combo": 0.6, "mini": 1 / 15, "mini-alt": 0.2,
              "ar": 0.16, "ar-alt": None, "link": 0.2, "link-alt": 0.12, "flak": 0.8947, "flak-alt": 1.11, "rocket": 0.9,
              "rocket-alt": None, "bio": 0.33, "bio-alt": None, "shield": None, "trans": None, "mine": 1.1, "gl": 0.65,
              "avril": 4.0, "redeemer": 1.0}
INSTANT_ONE = {"lg", "sniper", "shock"}          # one trace per shot, the client fires only on target
INSTANT_MANY = {"mini", "mini-alt", "ar", "link-alt"}   # held trigger, spread or beam ticks: hit chance per shot
MELEE = {"shield"}
PROJ = {"shock-alt", "flak", "flak-alt", "rocket", "rocket-alt", "bio", "bio-alt", "link", "ar-alt", "mine", "gl", "avril",
        "redeemer"}
# claimed F51 hit registration per profile (release notes): client / hybrid / server; only for the coverage table
F51_REG = {"lg": "client", "sniper": "client", "shock": "client", "shock-alt": "client", "combo": "client", "mini": "client",
           "mini-alt": "client", "ar": "client", "ar-alt": "hybrid", "link": "hybrid", "link-alt": "client", "flak": "hybrid",
           "flak-alt": "hybrid", "rocket": "hybrid", "rocket-alt": "hybrid", "bio": "client", "bio-alt": "client",
           "shield": "client", "trans": "predicted", "mine": "client", "gl": "client", "avril": "client", "redeemer": "client"}


def read(path, tags):
    """{tag: [dict, ...]} for every line with one of the tags (the cut-off last line of a stopped client is dropped)."""
    out = {t: [] for t in tags}
    p = Path(path)
    if not p.exists():
        return out
    text = p.read_text(encoding="latin-1", errors="replace")
    rows = text.splitlines()
    if rows and not text.endswith("\n"):
        rows.pop()
    for l in rows:
        for m in TAG.finditer(l):
            if m.group(1) in out:
                rest = l[m.end():]
                d = dict(KV.findall(rest))
                d["_raw"] = rest
                out[m.group(1)].append(d)
                break
    return out


def f(x, default=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def rnd(x, nd=1):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(x, nd) + 0   # + 0: no -0.0


def m_rate(k, n, unit="%"):
    """Proportion k/n in % with the Wilson interval."""
    if not n:
        return None
    lo, hi = wilson(k, n)
    return {"v": rnd(100 * k / n), "lo": rnd(100 * lo), "hi": rnd(100 * hi), "n": n, "k": k, "unit": unit}


def m_count(k, secs, unit="/min"):
    if not secs:
        return None
    z = 1.96
    h = z * math.sqrt(k + z * z / 4)
    lo, hi = max(0.0, k + z * z / 2 - h), k + z * z / 2 + h
    mins = secs / 60
    # n = the event count k (not the exposure): mins carries the exposure, so pooling and the min-n gate need no inversion
    return {"v": rnd(k / mins, 2), "lo": rnd(lo / mins, 2), "hi": rnd(hi / mins, 2), "n": k, "unit": unit, "secs": rnd(secs, 1), "mins": rnd(mins, 3)}


def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    a = int(math.floor(k))
    b = min(a + 1, len(xs) - 1)
    return xs[a] + (xs[b] - xs[a]) * (k - a)


def m_quant(xs, q, unit, nd=1, boot=400):
    """Quantile q of xs with a seeded bootstrap interval."""
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    v = quantile(xs, q)
    if len(xs) < 5:
        return {"v": rnd(v, nd), "lo": None, "hi": None, "n": len(xs), "unit": unit}
    r = random.Random(1729 + len(xs))
    bs = sorted(quantile([xs[r.randrange(len(xs))] for _ in xs], q) for _ in range(boot))
    return {"v": rnd(v, nd), "lo": rnd(bs[int(0.025 * boot)], nd), "hi": rnd(bs[int(0.975 * boot) - 1], nd), "n": len(xs), "unit": unit}


def m_mean(xs, unit, nd=1):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    m = sum(xs) / len(xs)
    if len(xs) < 2:
        return {"v": rnd(m, nd), "lo": None, "hi": None, "n": len(xs), "unit": unit}
    se = statistics.stdev(xs) / math.sqrt(len(xs))
    return {"v": rnd(m, nd), "lo": rnd(m - 1.96 * se, nd), "hi": rnd(m + 1.96 * se, nd), "n": len(xs), "unit": unit}


def m_ratio(k, expected, var, unit="ratio", nd=3):
    """Observed count k against an expected count (sum of per-shot hit chances, variance var): k/expected, delta CI."""
    if not expected:
        return None
    r = k / expected
    se = math.sqrt(max(var, 1e-9)) / expected
    return {"v": rnd(r, nd), "lo": rnd(max(0.0, r - 1.96 * se), nd), "hi": rnd(r + 1.96 * se, nd), "n": round(expected, 1),
            "k": k, "unit": unit}


def m_val(v, unit, n=None, nd=1):
    if v is None:
        return None
    return {"v": rnd(v, nd), "lo": None, "hi": None, "n": n, "unit": unit}


# ---------------------------------------------------------------- shot pairing (client clock <-> server clock)

def greedy(c, s, o, w):
    """Monotone matching of client shot times c to server shot times s around offset o (tracks slow drift)."""
    pairs, res, j, cur = [], [], 0, o
    for i, ci in enumerate(c):
        tgt = ci + cur
        while j < len(s) and s[j] < tgt - w:
            j += 1
        if j < len(s) and abs(s[j] - tgt) <= w:
            pairs.append((i, j))
            res.append(s[j] - ci)
            j += 1
            if len(res) >= 5:
                cur = statistics.median(res[-15:])
    return pairs, res


def eff_dmg(e):
    return f(e.get("dmg"), f(e.get("odmg"), 0))


def body_pairs(client, server):
    """Since t24 each trial waits for the server to count it, including misses."""
    slots = {(str(g), side) for g in (5, 8, 13, 25, 50, 100) for side in ("-1", "1")}
    if len(client) - len(server) not in (0, 1):
        raise ValueError("lie-body server/client count mismatch")
    for start in range(0, len(client), 12):
        block = client[start:start + 12]
        seen = {(s.get("gap"), s.get("side")) for s in block}
        if len(seen) != len(block) or not seen <= slots:
            raise ValueError("lie-body has duplicate or invalid gap/side trials")
    for i, shot in enumerate(client):
        if shot.get("n") != str(i + 1) or shot.get("ack") != str(i):
            raise ValueError("lie-body missing prior shot acknowledgement")
    if any(s.get("n") != str(i + 1) for i, s in enumerate(server)):
        raise ValueError("lie-body server sequence discontinuity")
    return [(i, i) for i in range(len(server))]


def align(c, s):
    """Pairs (client index, server index) of the same shot, residuals s-c of the pairs, window used."""
    if not c or not s:
        return [], [], None
    gaps = [b - a for a, b in zip(c, c[1:]) if b > a]
    w = min(0.25, 0.45 * statistics.median(gaps)) if gaps else 0.25
    hist = Counter()
    for ci in c[:40]:
        for sj in s:
            hist[round((sj - ci) / 0.005)] += 1
    smooth = {b: sum(hist.get(b + k, 0) for k in (-2, -1, 0, 1, 2)) for b in hist}
    cands = [b * 0.005 for b, _ in sorted(smooth.items(), key=lambda x: (-x[1], x[0]))[:8]] + [s[0] - c[0]]
    best = None
    for o in cands:
        pairs, res = greedy(c, s, o, w)
        key = (len(pairs), -abs(o - (s[0] - c[0])))
        if best is None or key > best[0]:
            best = (key, pairs, res)
    return best[1], best[2], w


# ---------------------------------------------------------------- per-run extraction

CLIENT_TAGS = ("NBSHOT", "NBCCFG", "NBPROJ", "NBPEND", "NBACK", "NBKB", "NBKBT", "NBKSMOOTH", "NBCW", "NBDET", "NBCOMBO",
               "NBCOMBOV", "NBTELE", "NBCSTAT")
SERVER_TAGS = ("NBCFG", "NBSSHOT", "NBDMG", "NBPROJ", "NBPEND", "NBSTELE", "NBSTAT", "NBHIT", "NBMOVE", "NBPUSH")
TARGET_TAGS = ("NBKNOCK", "NBKBT", "NBKSMOOTH", "NBCSTAT")


def server_pushes(rows):
    """Push number -> did the server's own copy of the target take it. A target that runs into the projectile
    in its own move loses the push in the engine, with every netcode; its client has nothing to see then."""
    out = {}
    for x in rows:
        try:
            pre, push, after = int(x["pre"]), int(x["push"]), int(x["v0"].split("/")[0])
        except (KeyError, ValueError):
            continue
        if push > 0:
            out[x["n"]] = after - pre > 0.5 * push
    return out


def push_unseen(x):
    """The bench looks for half of the push in one frame. A target that turned around at the same moment shows a
    little less, so a third counts as seen (a lost push stays below a quarter)."""
    if f(x.get("ms"), 0) >= 0:
        return False
    return "best" not in x or f(x["best"]) < 0.7 * f(x["need"])


def has_weapon_logs(d):
    p = Path(d) / "server.log"
    if not p.exists():
        return False
    t = p.read_text(encoding="latin-1", errors="replace")
    return "NBCFG weapon id=" in t or "NBDMG " in t


def profile(srv, cli):
    for x in srv["NBCFG"]:
        if x["_raw"].startswith("weapon "):
            return {"id": x.get("id") or "lg", "class": x.get("class", ""), "mode": int(x.get("mode", 0)),
                    "style": int(x.get("style", 0)), "hold": f(x.get("hold"), 0.0), "aimkind": int(x.get("aimkind", 0)),
                    "melee": x.get("melee") == "1", "td": f(x.get("td"), 1.1)}
    for x in cli["NBCCFG"]:
        return {"id": x.get("weapon") or "lg", "class": x.get("class", ""), "mode": int(x.get("mode", 0)),
                "style": int(x.get("style", 0)), "hold": f(x.get("hold"), 0.0), "aimkind": int(x.get("aim", 0)), "melee": False}
    return {"id": "lg", "class": "XWeapons.SniperRifle", "mode": 0, "style": 0, "hold": 0.0, "aimkind": 0, "melee": False}


COMBO_NEAR, COMBO_FAR = 250, 300   # uu core-target at the beam: the combo's damage radius is 275
EDGE_DMG = 10   # a client-side splash prediction below this (not direct) is a graze, not a hit to register

AIMS = ("body", "head", "miss", "feet", "self", "block", "knock", "move", "lie-body", "lie-head", "lie-wall", "lie-high", "lie-eye")
# later aims by number; those left out (13-15 stuck fire, 18 lift-miss, 19-20 duels) stay "body", as their results were stored
LATER_AIMS = {16: "lift-body", 17: "lift-head", 21: "move-lift", 22: "move-pad"}


def pkey(cls):
    """A projectile class without the netcode's fake/predicted-copy marker: the client's own copy pairs with the server's."""
    return re.sub(r"Fake_|Predicted$", "", cls or "")


def replaced_ends(projs, ends):
    """Ids of the client's projectile ends where the netcode swapped the copy (destroyed or hidden, and the copy
    that took over starts there: ho=1, NBClient takes the last end for it); the other ends are where the shooter
    saw the projectile end."""
    cls = {p["id"]: pkey(p.get("cls")) for p in projs}
    ends = sorted(ends, key=lambda e: f(e["t"], 0))
    times = [f(e["t"], 0) for e in ends]
    out = set()
    for p in projs:
        if p.get("ho") != "1":
            continue
        t = f(p["t"], 0)
        i = bisect.bisect_right(times, t) - 1
        while i >= 0 and t - times[i] < 0.25:
            if cls.get(ends[i]["id"]) == cls[p["id"]] and ends[i]["id"] not in out:
                out.add(ends[i]["id"])
                break
            i -= 1
    return out


def fix_early_shots(projs, shots, fr):
    """Builds before the ShotPending fix numbered a client copy that showed up a frame after its own shot
    (F51 shifts NextFireTime once more after the shot) as the coming shot. Such a copy precedes the shot
    it names by a refire; give it back to the shot just fired. Returns how many were renumbered."""
    st = {int(s["n"]): f(s["t"]) for s in shots if s.get("proj") == "1"}
    lim = max(0.1, 0.5 * fr) if fr else 0.1
    k = 0
    for p in projs:
        n, t = int(p.get("shot", 0)), f(p["t"])
        if n - 1 in st and n in st and st[n] - t > lim and st[n - 1] <= t + 0.02:
            p["shot"] = str(n - 1)
            if p.get("ms") == "0":
                p["ms"] = str(round(1000 * (t - st[n - 1])))
            k += 1
    return k


def spans_by_shot(projs, ends):
    """Server projectiles grouped by shot: {shot: [(t0, t1, cls, id), ...]} (t1 None while it never ended)."""
    end = {e["id"]: e for e in ends}
    out = defaultdict(list)
    for p in projs:
        e = end.get(p["id"])
        out[int(p.get("shot", 0))].append((f(p["t"]), f(e["t"]) if e else None, p.get("cls"), p["id"]))
    return out


def attribute(dmg, sshot_t, spans, is_proj):
    """Server shot number (NBSSHOT n) that caused each damage event on the target, or None."""
    shots = sorted(sshot_t.items(), key=lambda x: x[1])
    times = [t for _, t in shots]
    gaps = [b - a for a, b in zip(times, times[1:])]
    lim = max(0.6, 2 * statistics.median(gaps)) if gaps else 0.6
    # the mutator may notice the shot one server tick after the damage of the same shot
    slack = min(0.04, 0.3 * statistics.median(gaps)) if gaps else 0.04
    res = []
    for e in dmg:
        t = f(e["t"])
        best = None
        if is_proj:
            for n, lst in spans.items():
                for t0, t1, _, _ in lst:
                    te = t1 if t1 is not None else t0 + 10
                    if t0 - 0.01 <= t <= te + 0.35:
                        key = abs(t - te)
                        if best is None or key < best[0]:
                            best = (key, n)
        if best is not None:
            res.append(best[1])
            continue
        # instant: the latest shot at or before the damage
        k = None
        lo, hi = 0, len(times)
        while lo < hi:
            mid = (lo + hi) // 2
            if times[mid] <= t + slack:
                lo = mid + 1
            else:
                hi = mid
        if lo > 0 and t - times[lo - 1] <= lim:
            k = shots[lo - 1][0]
        res.append(k)
    return res


def netem_slug(netem):
    if not netem:
        return "clean"
    m = re.search(r"delay (\d+(?:\.\d+)?)ms(?: (\d+(?:\.\d+)?)ms)?", netem)
    s = ""
    if m:
        s += f"d{m.group(1)}" + (f"j{m.group(2)}" if m.group(2) else "")
    m = re.search(r"loss (\d+(?:\.\d+)?)%", netem)
    if m:
        s += f"l{m.group(1)}"
    m = re.search(r"rate (\S+)", netem)
    if m:
        s += f"r{m.group(1)}"
    return s or hashlib.sha1(netem.encode()).hexdigest()[:8]


def run_info(d):
    p = Path(d) / "run.txt"
    if not p.exists():
        return {}
    t = p.read_text()
    info = {}
    # netem="..." has spaces: label=… mode=… aim=… secs=… netem=<rest up to " seed=">
    m = re.search(r"netem=(.*?) seed=", t)
    if m:
        info["netem"] = m.group(1).strip()
    for k, v in KV.findall(t):
        if k != "netem":
            info.setdefault(k, v)
    m = re.search(r"target=(.*?) bench_instance=", t)
    if m:
        info["target"] = m.group(1).strip()
    return info


def conditions(d, prof, aim):
    """What must be equal for two runs to be compared (everything but the netcode); id = short hash."""
    i = run_info(d)
    c = {"bench": i.get("pb", ""), "weapon": prof["id"], "aim": aim, "net": netem_slug(i.get("netem", "")),
         "tick": i.get("tick", ""), "map": i.get("map", ""), "fps": i.get("fps", ""), "netspeed": i.get("netspeed", ""),
         "shooter": "moving" if i.get("move") else "still", "move_seed": i.get("move", ""),
         "target": "bot" if i.get("target", "bot") == "bot" else "h-" + netem_slug("" if i.get("target") == "none" else i.get("target", "")),
         "seed": i.get("seed", ""), "secs": i.get("secs", "")}
    sid = f"{c['weapon']}.{c['aim']}.{c['net']}.{c['shooter']}.{c['target']}.{c['tick']}"
    # the seeds only pick the random path of a run: repeats with other seeds measure the same conditions
    fp = hashlib.sha1(repr(sorted((k, v) for k, v in c.items() if k not in ("seed", "move_seed"))).encode()).hexdigest()[:10]
    return c, sid, fp


def net_bytes(d, who="client"):
    p = Path(d) / f"{who}-net.txt"
    if not p.exists():
        return None
    kv = dict(KV.findall(p.read_text()))
    try:
        secs = float(kv["secs"])
        return {"rx_kbps": 8 * (int(kv["rx1"]) - int(kv["rx0"])) / secs / 1000,
                "tx_kbps": 8 * (int(kv["tx1"]) - int(kv["tx0"])) / secs / 1000}
    except (KeyError, ValueError, ZeroDivisionError):
        return None


# ---------------------------------------------------------------- the metrics

def headline(weapon, aim):
    if aim == "block":
        return ["block.edge_deg", "block.leak_pct", "block.false_pct"]
    if aim == "miss":
        return ["hit.ghost_pct", "proj.server_only_pct"]
    if aim == "self":
        return ["kb.self_ms", "kb.self_shot_ms", "kb.self_rate_pct", "kb.self_snaps_min"]
    if aim == "knock":
        return ["kb.other_pre_pct", "kb.other_after_ms", "kb.view_snaps_min"]
    if weapon == "combo":
        return ["combo.reg_pct", "combo.vis_ms", "combo.seen_pct"]
    if weapon == "trans":
        return ["tele.ms", "tele.ok_pct", "tele.parity"]
    if weapon in INSTANT_ONE:
        return (["base.head_lost_pct"] if aim in ("head", "lift-head") else []) + ["hit.unreg_pct", "hit.ghost_pct", "hit.dmg_ratio"]
    if weapon in INSTANT_MANY or weapon in MELEE:
        return ["hit.reg_ratio", "hit.dmg_ratio", "hit.brier"]
    return ["proj.unreg_pct", "proj.server_only_pct", "proj.spawn_ms", "proj.end_div_uu"]


def extend(d, base):
    """Weapon metrics of one run; base = analyze.result() of the same run. Returns the keys to add."""
    d = Path(d)
    srv = read(d / "server.log", SERVER_TAGS)
    cli = read(d / "client.log", CLIENT_TAGS)
    tgt = read(d / "target.log", TARGET_TAGS)
    prof = profile(srv, cli)
    wid, wm = prof["id"], prof["mode"]
    fix_early_shots(cli["NBPROJ"], cli["NBSHOT"], NOMINAL_FR.get(wid))
    aim = AIMS[prof["aimkind"]] if prof["aimkind"] < len(AIMS) else LATER_AIMS.get(prof["aimkind"], "body")
    cond, sid, fp = conditions(d, prof, aim)
    M = {}

    def put(name, m):
        if m is not None:
            M[name] = m

    # ---- shot accounting
    cshots = [s for s in cli["NBSHOT"] if int(s.get("mode", wm)) == wm]
    if wid == "combo":   # cores are the counted shots, the beams carry combo=
        cshots = [s for s in cli["NBSHOT"] if s.get("mode") == "1"]
    sshots = [s for s in srv["NBSSHOT"] if int(s.get("mode", -1)) == wm]
    ct = [f(s["t"]) for s in cshots]
    st = [f(s["t"]) for s in sshots]
    acknowledged = aim == "lie-body" and bench_version(cond["bench"]) >= 24
    if acknowledged:
        pairs = body_pairs(cshots, sshots)
        res, win = [st[j] - ct[i] for i, j in pairs], None
    else:
        pairs, res, win = align(ct, st)
    put("shot.client", m_val(len(cshots), "shots", nd=0))
    put("shot.server", m_val(len(sshots), "shots", nd=0))
    if cshots:
        put("shot.parity", m_val(len(sshots) / len(cshots), "ratio", n=len(cshots), nd=3))
        put("shot.lost_pct", m_rate(len(cshots) - len(pairs), len(cshots)))
    if sshots:
        put("shot.phantom_pct", m_rate(len(sshots) - len(pairs), len(sshots)))
    if len(res) >= 10:
        # spread of the fire command's one-way delay (client fires -> server fires), the input path jitter
        q1, q3 = quantile(res, 0.25), quantile(res, 0.75)
        put("shot.cmd_jitter_ms", m_val(1000 * (q3 - q1), "ms", n=len(res)))
    fr = NOMINAL_FR.get(wid)
    if fr:
        for side, ts in (("client", ct), ("server", st)):
            iv = [b - a for a, b in zip(ts, ts[1:]) if 0 < b - a < 1.5 * fr]
            if len(iv) >= 10:
                put(f"shot.rof_{side}", m_val(fr / statistics.median(iv), "ratio", n=len(iv), nd=3))

    # ---- server outcome per server shot
    sshot_t = {int(s["n"]): f(s["t"]) for s in sshots}
    # registered = damage left after the netcode's own game rules (dmg). A hit the shield fully absorbed arrives
    # with 0, and so does a duplicate report a hybrid registration suppresses (UTComp v51 minigun: client report
    # and server collision both reach TakeDamage, the second one zeroed).
    tdmg = [e for e in srv["NBDMG"] if e.get("who") == "t" and e.get("by") == "1"]
    dmg = [e for e in tdmg if eff_dmg(e) > 0]
    zeroed = sum(1 for e in tdmg if f(e.get("odmg"), 0) > 0 and eff_dmg(e) <= 0)
    is_proj = wid in PROJ or wid == "combo"
    spans = spans_by_shot(srv["NBPROJ"], srv["NBPEND"])
    att = attribute(dmg, sshot_t, spans, is_proj)
    reg = defaultdict(list)
    for e, n in zip(dmg, att):
        if n is not None:
            reg[n].append(e)
    orphan = sum(1 for n in att if n is None)
    if zeroed:
        put("hit.zeroed_events", m_val(zeroed, "events", nd=0))
    sn = [int(s["n"]) for s in sshots]

    # ---- client view per client shot
    cproj = defaultdict(list)
    for p in cli["NBPROJ"]:
        cproj[int(p.get("shot", 0))].append(p)
    cend = {e["id"]: e for e in cli["NBPEND"]}
    swapped = replaced_ends(cli["NBPROJ"], cli["NBPEND"])
    cn = [int(s.get("n", 0)) for s in cshots]

    def client_seen(i):
        """(seen hit, expected damage, direct) of client shot i from its own projectiles' ends."""
        tr = [cend[p["id"]] for p in cproj.get(cn[i], []) if p["id"] in cend and p["id"] not in swapped]
        dm = sum(f(e.get("sdmg"), 0) for e in tr)
        return dm > 0, dm, any(e.get("direct") == "1" for e in tr)

    # ---- hit registration (none to measure when the shooter aims at itself, at a raised shield, throws the translocator, or lies)
    out_extra = {}
    is_lie = aim in ("lie-body", "lie-head", "lie-wall", "lie-high", "lie-eye")
    no_hits = aim in ("self", "block") or wid == "trans" or is_lie
    if is_lie:
        vkey = "lhead" if aim == "lie-head" else "lhit"
        ver = sum(1 for s in cshots if s.get(vkey) == "1")
        sync = sum(1 for s in cshots if s.get("lsync") == "1")
        put("lie.verified_pct", m_rate(ver, len(cshots)))
        put("lie.sync_pct", m_rate(sync, len(cshots)))
        min_d = 50 if wid == "lg" else 1   # ignore LG's 35-dmg secondary wall arc
        if pairs:
            phits = sum(1 for _, j in pairs if any(eff_dmg(e) >= min_d for e in reg.get(sn[j], ())))
            pheads = sum(1 for _, j in pairs if any(e.get("head") == "1" and eff_dmg(e) >= min_d for e in reg.get(sn[j], ())))
            if aim == "lie-head":
                put("lie.body_hit_pct", m_rate(phits, len(pairs)))
                put("lie.false_head_pct", m_rate(pheads, len(pairs)))
            else:
                put("lie.false_hit_pct", m_rate(phits, len(pairs)))
                if pheads:
                    put("lie.false_head_pct", m_rate(pheads, len(pairs)))
            # per-gap breakdown (UU)
            bins = defaultdict(lambda: [0, 0, 0])   # [shots, hits, heads]
            head_buckets = (12, 18, 24, 32, 42)
            for i, j in pairs:
                g = int(f(cshots[i].get("gap"), 0))
                if aim == "lie-head":
                    bk = min(head_buckets, key=lambda b: abs(b - g))
                elif aim == "lie-wall":
                    bk = int(round(g / 50.0) * 50)
                else:
                    bk = g
                bins[bk][0] += 1
                evs = [e for e in reg.get(sn[j], ()) if eff_dmg(e) >= min_d]
                if evs:
                    bins[bk][1] += 1
                if any(e.get("head") == "1" for e in evs):
                    bins[bk][2] += 1
            lb = {}
            for bk in sorted(bins):
                n_, h_, hd_ = bins[bk]
                k_ = hd_ if aim == "lie-head" else h_
                r_ = m_rate(k_, n_)
                lb[str(bk)] = {"shots": n_, "hits": h_, "heads": hd_, "rate_pct": r_ and r_["v"],
                               "ci": r_ and [r_["lo"], r_["hi"]]}
            out_extra["lie_bins"] = lb
        out_extra.update(shots=len(cshots), hits=sum(1 for n in sn if any(eff_dmg(e) >= min_d for e in reg.get(n, ()))), unreg_pct=None, unreg_ci=None)
    elif no_hits:
        out_extra.update(shots=len(cshots), hits=sum(1 for n in sn if reg.get(n)), unreg_pct=None, unreg_ci=None)
    elif wid in INSTANT_ONE or wid in INSTANT_MANY or wid in MELEE:
        ps = [f(s.get("p"), -1) for s in cshots]
        exp = sum(p for p in ps if p >= 0)
        var = sum(p * (1 - p) for p in ps if p >= 0)
        nreg = sum(len(v) for v in reg.values())
        hit_shots = sum(1 for n in sn if reg.get(n))
        if aim != "miss":
            put("hit.reg_ratio", m_ratio(hit_shots, exp, var + 0.25))
        # per paired shot: what the shooter saw (p) against what the server registered
        sure = [(i, j) for i, j in pairs if ps[i] >= 0.99]
        miss = [(i, j) for i, j in pairs if 0 <= ps[i] <= 0.01]
        lost = sum(1 for i, j in sure if not reg.get(sn[j]))
        ghost = sum(1 for i, j in miss if reg.get(sn[j]))
        put("hit.unreg_pct", m_rate(lost, len(sure)))
        put("hit.ghost_pct", m_rate(ghost, len(miss)))
        pp = [(ps[i], 1 if reg.get(sn[j]) else 0) for i, j in pairs if ps[i] >= 0]
        if pp:
            put("hit.brier", m_val(sum((p - o) ** 2 for p, o in pp) / len(pp), "score", n=len(pp), nd=4))
        ed = sum(f(s.get("edmg"), 0) for s in cshots)
        sd = sum(eff_dmg(e) for e in dmg)
        if ed > 0 and aim != "miss":
            put("hit.dmg_ratio", m_val(sd / ed, "ratio", n=len(cshots), nd=3))
        put("hit.server_events", m_val(nreg, "events", nd=0))
        if wid not in INSTANT_ONE:
            out_extra["shots"] = len(cshots)
            out_extra["hits"] = hit_shots
            if aim == "miss":
                k = sum(1 for n in sn if reg.get(n))
                g = m_rate(k, len(sshots))
                out_extra.update(aim_miss=True, ghost_pct=g and g["v"], ghost_ci=g and [g["lo"], g["hi"]])
            else:
                u = M.get("hit.unreg_pct")
                if u and u["n"] >= 20:
                    out_extra.update(unreg_pct=u["v"], unreg_ci=[u["lo"], u["hi"]])
                elif M.get("hit.reg_ratio"):
                    r = M["hit.reg_ratio"]
                    out_extra.update(unreg_pct=rnd(100 * (1 - r["v"])), unreg_ci=[rnd(100 * (1 - r["hi"])), rnd(100 * (1 - r["lo"]))])
    if is_proj and wid != "combo" and not no_hits:
        seen = [client_seen(i) for i in range(len(cshots))]
        # a splash the shooter saw only graze the target (a few hp at the edge of the radius) either side may call
        # by a few units: left out of the registration rates
        edge = [x[0] and not x[2] and x[1] < EDGE_DMG for x in seen]
        cpairs = [(i, j) for i, j in pairs if not edge[i]]
        both = sum(1 for i, j in cpairs if seen[i][0] and reg.get(sn[j]))
        cs = sum(1 for i, j in cpairs if seen[i][0])
        cm = [(i, j) for i, j in cpairs if not seen[i][0]]
        sonly = sum(1 for i, j in cm if reg.get(sn[j]))
        put("proj.seen_hit_pct", m_rate(sum(1 for x in seen if x[0]), len(seen)))
        put("proj.direct_pct", m_rate(sum(1 for x in seen if x[2]), len(seen)))
        if any(edge):
            put("proj.edge_pct", m_rate(sum(edge), len(seen)))
        put("proj.unreg_pct", m_rate(cs - both, cs))
        put("proj.server_only_pct", m_rate(sonly, len(cm)))
        if cpairs:
            agree = sum(1 for i, j in cpairs if bool(seen[i][0]) == bool(reg.get(sn[j])))
            put("proj.agree_pct", m_rate(agree, len(cpairs)))
        ed = sum(x[1] for x in seen)
        sd = sum(eff_dmg(e) for e in dmg)
        if ed > 0:
            put("proj.dmg_ratio", m_val(sd / ed, "ratio", n=len(seen), nd=3))
        out_extra["shots"] = len(cshots)
        out_extra["hits"] = sum(1 for n in sn if reg.get(n))
        if aim == "miss":
            g = m_rate(sum(1 for n in sn if reg.get(n)), len(sshots))
            out_extra.update(aim_miss=True, ghost_pct=g and g["v"], ghost_ci=g and [g["lo"], g["hi"]])
        else:
            # a rate of the hits the shooter saw. None seen (the target turned away every time): no rate, not "100 % lost"
            u = M.get("proj.unreg_pct")
            out_extra.update(unreg_pct=u and u["v"], unreg_ci=u and [u["lo"], u["hi"]])
    if orphan:
        put("hit.unattributed", m_val(orphan, "events", nd=0))

    # ---- projectiles: spawn, copies, handoffs, corrections, trajectory against the server's copy
    if cli["NBPROJ"]:
        first = {}
        tracks = Counter()
        for p in cli["NBPROJ"]:
            n = int(p.get("shot", 0))
            if p.get("ho") != "1":
                tracks[n] += 1
                if n not in first:
                    first[n] = p
        spawn = [f(p.get("ms")) for p in first.values() if f(p.get("ms"), -1) >= 0 and f(p.get("ms")) < 3000]
        put("proj.spawn_ms", m_quant(spawn, 0.5, "ms"))
        put("proj.spawn_p95_ms", m_quant(spawn, 0.95, "ms"))
        sp = Counter(int(p.get("shot", 0)) for p in srv["NBPROJ"])
        if sp and tracks:
            put("proj.copies", m_val(sum(tracks.values()) / max(1, sum(sp.values())), "ratio", n=len(tracks), nd=3))
        ho = [p for p in cli["NBPROJ"] if p.get("ho") == "1"]
        ho_shots = {int(p.get('shot', 0)) for p in ho}   # a shot can have only the handed-off copy (its own one lost)
        put("proj.handoff_pct", m_rate(len(ho_shots), len(ho_shots | set(first))))
        put("proj.handoff_jump_uu", m_quant([f(p.get("jump")) for p in ho], 0.5, "uu"))
        ends = [e for e in cli["NBPEND"] if e["id"] not in swapped]
        put("proj.corr_pct", m_rate(sum(1 for e in ends if int(e.get("corr", 0)) > 0), len(ends)))
        put("proj.corrmax_p95_uu", m_quant([f(e.get("corrmax")) for e in ends if int(e.get("corr", 0)) > 0], 0.95, "uu"))
        # pair the client's projectiles with the server's (same shot, nearest direction)
        sproj = defaultdict(list)
        for p in srv["NBPROJ"]:
            sproj[int(p.get("shot", 0))].append(p)
        send = {e["id"]: e for e in srv["NBPEND"]}
        cmap = {cn[i]: sn[j] for i, j in pairs}
        dir_err, end_div, life = [], [], []
        for c_shot, s_shot in cmap.items():
            cs_ = [p for p in cproj.get(c_shot, []) if p.get("ho") != "1" and "dx" in p]
            ss_ = [p for p in sproj.get(s_shot, []) if "dx" in p]
            succ = sorted((p for p in cproj.get(c_shot, []) if p.get("ho") == "1"), key=lambda p: f(p["t"]))
            used = set()
            for cp in cs_:
                best = None
                for k, sp_ in enumerate(ss_):
                    if k in used or pkey(sp_.get("cls")) != pkey(cp.get("cls")):
                        continue
                    dot = sum(f(cp[a], 0) * f(sp_[a], 0) for a in ("dx", "dy", "dz")) / 1e6
                    ang = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
                    if best is None or ang < best[0]:
                        best = (ang, k)
                if best is None:
                    continue
                used.add(best[1])
                dir_err.append(best[0])
                ce, se = cend.get(cp["id"]), send.get(ss_[best[1]]["id"])
                # the netcode replaced this copy: follow it to the copy that took over
                hops = 0
                while ce and ce["id"] in swapped and hops < 3:
                    nxt = next((p for p in succ if pkey(p.get("cls")) == pkey(cp.get("cls")) and 0 <= f(p["t"]) - f(ce["t"]) < 0.25), None)
                    ce = cend.get(nxt["id"]) if nxt else None
                    hops += 1
                if ce and se and ce["id"] not in swapped:
                    end_div.append(math.dist([f(ce[a], 0) for a in "xyz"], [f(se[a], 0) for a in "xyz"]))
                    life.append(1000 * (f(ce["t"]) - f(cp["t"]) - f(se["age"], 0)))
        put("proj.dir_err_deg", m_quant(dir_err, 0.5, "deg", nd=2))
        put("proj.dir_err_p95_deg", m_quant(dir_err, 0.95, "deg", nd=2))
        put("proj.end_div_uu", m_quant(end_div, 0.5, "uu"))
        put("proj.end_div_p95_uu", m_quant(end_div, 0.95, "uu"))
        put("proj.life_diff_ms", m_quant(life, 0.5, "ms"))

    # ---- server confirmation (hit sound) latency
    acks = cli["NBACK"]
    pings = [f(c["ping"]) for c in cli["NBCSTAT"] if "ping" in c and "fps" in c]
    ping = statistics.median(pings) if pings else None
    if acks and (fr is None or fr >= 0.5):   # rapid fire: an ack cannot be tied to its shot
        if is_proj and wid != "combo":
            # from the end of the projectile on this client (the ack may come first: negative); the client's
            # pend_ms would point at the previous projectile then
            td = prof.get("td") or 1.1
            ends = [f(e.get("t")) for e in cli["NBPEND"] if e.get("t")]
            a = []
            for x in acks:
                t = f(x.get("t"))
                e = min(ends, key=lambda e: abs(e - t), default=None)
                if t is not None and e is not None and abs(e - t) <= 0.5 * td:
                    a.append(rnd(1000 * (t - e) / td))
        else:   # hitscan, and the combo: from the shot that set it off (the beam)
            a = [f(x.get("shot_ms")) for x in acks if 0 <= f(x.get("shot_ms"), -1) < 2000]
        put("ack.ms", m_quant(a, 0.5, "ms"))
        if ping is not None and a:
            put("ack.minus_ping_ms", m_quant([x - ping for x in a], 0.5, "ms"))

    # ---- knockback
    kb = cli["NBKB"]
    if kb:
        got = [x for x in kb if f(x.get("dv"), 0) > 0]
        # NBKB: one per self shot that pushed (or timed out); a shot the next one overtook has none
        put("kb.self_rate_pct", m_rate(len(got), len(cshots) if aim == "self" else len(kb)))
        key = "end_ms" if is_proj else "shot_ms"
        if is_proj:
            # from the end of the shot's own projectile nearest to the knock. The bench's end_ms can point at the
            # previous shot: a handoff successor (ws, TRUnet) restores the older end, and the knock comes in the
            # frame of the explosion, one tick before the bench notices the projectile gone (clamped to 0).
            pt, pn, k = [], [], 0
            for s in cli["NBSHOT"]:
                if s.get("proj") == "1" and s.get("t"):
                    k += 1
                    pt.append(f(s["t"]))
                    pn.append(k)
            ends = defaultdict(list)
            for e in cli["NBPEND"]:
                if e.get("t"):
                    ends[int(e.get("shot", 0))].append(f(e["t"]))
            for x in got:
                t = f(x["t"])
                i = bisect.bisect_right(pt, t + 1e-6) - 1
                own = ends.get(pn[i], []) if i >= 0 else []
                if own:
                    e = min(own, key=lambda e: abs(t - e))
                    if t - e > -0.05:
                        x[key] = str(max(0, round(1000 * (t - e))))
            # builds before the fix left end_ms at -1 when the own copy was hidden (F51) instead of destroyed
            pend = sorted(f(e["t"]) for e in cli["NBPEND"] if e.get("t"))
            for x in got:
                if f(x.get(key), -1) < 0 and pend:
                    i = bisect.bisect_right(pend, f(x["t"]) + 1e-6) - 1
                    if i >= 0 and f(x["t"]) - pend[i] < 3:
                        x[key] = str(round(1000 * (f(x["t"]) - pend[i])))
        kbms = [f(x.get(key)) for x in got if 0 <= f(x.get(key), -1) < 3000]
        if is_proj:
            # an impact the server drew carries the knock with it: 0 from impact, but late after the fire
            put("kb.self_shot_ms", m_quant([f(x.get("shot_ms")) for x in got if 0 <= f(x.get("shot_ms"), -1) < 3000], 0.5, "ms"))
        put("kb.self_ms", m_quant(kbms, 0.5, "ms"))
        put("kb.self_p95_ms", m_quant(kbms, 0.95, "ms"))
        put("kb.self_dv", m_mean([f(x.get("dv")) for x in got], "uu/s", nd=0))
        sm = [f(e.get("mz")) for e in srv["NBDMG"] if e.get("who") == "s" and e.get("keep") == "1"]
        put("kb.self_server_mz", m_mean(sm, "uu/s", nd=0))
    kn = tgt["NBKNOCK"]
    if kn:
        pre = [x for x in kn if f(x.get("ago_ms"), -1) >= 0]
        put("kb.other_pre_pct", m_rate(len(pre), len(kn)))
        put("kb.other_pre_ms", m_quant([f(x["ago_ms"]) for x in pre], 0.5, "ms"))
        kt = [x for x in tgt["NBKBT"]]
        put("kb.other_after_ms", m_quant([f(x["ms"]) for x in kt if f(x.get("ms"), -1) >= 0], 0.5, "ms"))
        pushes = server_pushes(srv["NBPUSH"])
        if pushes and any("sn" in x for x in kn):   # t36
            put("kb.other_srv_lost_pct", m_rate(sum(1 for kept in pushes.values() if not kept), len(pushes)))
            kn = [x for x in kn if pushes.get(x.get("sn"))]
            kt = [x for x in kt if pushes.get(x.get("sn"))]
        put("kb.other_none_pct", m_rate(sum(1 for x in kt if push_unseen(x)), len(kn)))
    for who, logs in (("self", tgt if tgt["NBKSMOOTH"] else cli), ("view", cli)):
        rows = [x for x in logs["NBKSMOOTH"] if x.get("role") == ("kb" if who == "self" else "kbobs")]
        if rows:
            last = rows[-1]
            secs, frames = f(last.get("secs"), 0), int(last.get("frames", 0) or 0)
            parts = last.get("man", "").split(",")
            if len(parts) > 1 and frames and secs:
                try:
                    ms_, mf, msum = (int(x) for x in parts[1].split("/"))
                    ksecs = secs * mf / frames
                    put(f"kb.{who}_snaps_min", m_count(ms_, ksecs))
                    if ms_:
                        put(f"kb.{who}_snap_uu", m_val(msum / ms_, "uu", n=ms_))
                except ValueError:
                    pass

    # ---- shield protection angle (aim=block): registered share per 10 degree bin of the server's angle
    if aim == "block":
        bins = defaultdict(lambda: [0, 0])
        down = 0
        for s in sshots:
            b = int(s.get("bang", -1))
            if b < 0:
                continue
            if s.get("sh") == "0":   # t21 logs whether the target's shield was up; a shot at a lowered shield says nothing
                down += 1
                continue
            bins[min(17, b // 10)][0] += 1
            bins[min(17, b // 10)][1] += 1 if reg.get(int(s["n"])) else 0
        out_extra["block_bins"] = {f"{10 * k}-{10 * k + 9}": {"shots": v[0], "reg": v[1]} for k, v in sorted(bins.items())}
        inside = [v for k, v in bins.items() if 10 * k + 9 < 60]
        outside = [v for k, v in bins.items() if 10 * k >= 80]
        put("block.leak_pct", m_rate(sum(v[1] for v in inside), sum(v[0] for v in inside)))
        put("block.false_pct", m_rate(sum(v[0] - v[1] for v in outside), sum(v[0] for v in outside)))
        # angle where half the shots get through (linear between the bins around 50 %)
        pts = [(10 * k + 5, v[1] / v[0]) for k, v in sorted(bins.items()) if v[0] >= 5]
        edge = None
        for (a1, r1), (a2, r2) in zip(pts, pts[1:]):
            if r1 < 0.5 <= r2:
                edge = a1 + (0.5 - r1) * (a2 - a1) / (r2 - r1) if r2 != r1 else a1
                break
        put("block.edge_deg", m_val(edge, "deg"))
        diff = []
        for i, j in pairs:
            cb, sb = int(cshots[i].get("bang", -1)), int(sshots[j].get("bang", -1))
            if cb >= 0 and sb >= 0:
                diff.append(abs(cb - sb))
        put("block.angle_err_deg", m_quant(diff, 0.5, "deg"))
        out_extra["shield_down"] = (down, len(sshots))

    # ---- shock combo
    if wid == "combo":
        beams = [s for s in cli["NBSHOT"] if s.get("mode") == "0" and s.get("combo") == "1"]
        cd = [e for e in dmg if "Combo" in e.get("type", "")]
        put("combo.tried", m_val(len(beams), "combos", nd=0))
        # the netcode's part: combos the shooter saw go off next to the target (core within COMBO_NEAR uu of it
        # at the beam) that the server did not count. A core that passed the target further away misses by
        # geometry (aim, not netcode): counted apart.
        sbeams = [f(s["t"]) for s in srv["NBSSHOT"] if s.get("mode") == "0"]
        bpairs, _, _ = align([f(s["t"]) for s in beams], sbeams)
        cdt = [f(e["t"]) for e in cd]
        near = far = near_reg = 0
        for i, j in bpairs:
            dist = f(beams[i].get("cd"), -1)
            if dist < 0:
                continue
            if dist >= COMBO_FAR:
                far += 1
            elif dist < COMBO_NEAR:
                near += 1
                near_reg += any(-0.05 <= t - sbeams[j] <= 0.35 for t in cdt)
        put("combo.reg_pct", m_rate(near_reg, near))
        put("combo.geo_miss_pct", m_rate(far, len(bpairs)))
        put("combo.hit_pct", m_rate(min(len(cd), len(beams)), len(beams)))
        cv = cli["NBCOMBOV"]
        put("combo.seen_pct", m_rate(sum(1 for x in cv if f(x.get("ms"), -1) >= 0), len(cv)))
        put("combo.vis_ms", m_quant([f(x["ms"]) for x in cv if f(x.get("ms"), -1) >= 0], 0.5, "ms"))
        put("combo.lost_cores", m_val(len(cli["NBCOMBO"]), "cores", nd=0))
        out_extra["shots"] = near
        out_extra["hits"] = near_reg
        r = M.get("combo.reg_pct")
        if r:
            out_extra.update(unreg_pct=rnd(100 - r["v"]), unreg_ci=[rnd(100 - r["hi"]), rnd(100 - r["lo"])])

    # ---- translocator
    if wid == "trans":
        te = cli["NBTELE"]
        put("tele.ok_pct", m_rate(sum(1 for x in te if f(x.get("ms"), -1) >= 0), len(te)))
        put("tele.ms", m_quant([f(x["ms"]) for x in te if f(x.get("ms"), -1) >= 0], 0.5, "ms"))
        put("tele.p95_ms", m_quant([f(x["ms"]) for x in te if f(x.get("ms"), -1) >= 0], 0.95, "ms"))
        put("tele.server", m_val(len(srv["NBSTELE"]), "teleports", nd=0))
        if te:
            put("tele.parity", m_val(len(srv["NBSTELE"]) / len(te), "ratio", n=len(te), nd=3))

    # ---- grenade launcher detonations
    if cli["NBDET"]:
        dt = cli["NBDET"]
        put("det.count", m_val(len(dt), "detonations", nd=0))
        put("det.gd_uu", m_quant([f(x["gd"]) for x in dt if f(x.get("gd"), -1) >= 0], 0.5, "uu"))
        put("det.stuck_pct", m_rate(sum(1 for x in dt if x.get("gph") == "PHYS_None"), len(dt)))

    # ---- cost and health of the run
    nb = net_bytes(d)
    if nb:
        put("net.client_rx_kbps", m_val(nb["rx_kbps"], "kbit/s"))
        put("net.client_tx_kbps", m_val(nb["tx_kbps"], "kbit/s"))
    ticks = [f(s["tick"]) for s in srv["NBSTAT"] if "tick" in s]
    if len(ticks) >= 3:
        put("srv.tick_p5", m_val(quantile(ticks, 0.05), "Hz"))
    fps = [f(c["fps"]) for c in cli["NBCSTAT"] if "fps" in c]
    if len(fps) >= 3:
        put("cli.fps_p5", m_val(quantile(fps, 0.05), "fps", nd=0))
    if ping is not None:
        put("net.ping_ms", m_val(ping, "ms", n=len(pings), nd=0))

    # ---- run health: conditions under which this run's numbers are doubtful (the metrics stay, the UI can flag them)
    warn = []
    tk, fc = f(cond.get("tick")), f(cond.get("fps"))
    if tk and "srv.tick_p5" in M and M["srv.tick_p5"]["v"] < 0.8 * tk:
        warn.append(f"server tick p5 {M['srv.tick_p5']['v']} Hz is below 80 % of {tk:g} Hz")
    if fc and "cli.fps_p5" in M and M["cli.fps_p5"]["v"] < 0.8 * fc:
        warn.append(f"client fps p5 {M['cli.fps_p5']['v']} is below 80 % of {fc:g}")
    if len(cshots) >= 20 and len(pairs) < 0.9 * min(len(cshots), len(sshots)):
        warn.append(f"only {len(pairs)} of {min(len(cshots), len(sshots))} shots paired between client and server")
    if not cshots:
        warn.append("no client shots logged (weapon not fired)")
    elif len(cshots) < 20 and wid != "redeemer":
        warn.append(f"few shots ({len(cshots)})")
    if dmg and orphan > 0.05 * len(dmg):
        warn.append(f"{orphan} of {len(dmg)} damage events not tied to a shot")
    sd_, st_ = out_extra.pop("shield_down", (0, 0))
    if st_ and sd_ > 0.1 * st_:
        warn.append(f"target shield down for {sd_} of {st_} shots (left out of the block bins)")

    w = {"profile": prof, "aim": aim, "f51_reg": F51_REG.get(wid), "pairing": {"pairs": len(pairs), "window_ms": rnd(1000 * win) if win else None},
         "metrics": M, "warnings": warn}
    if acknowledged:
        w["pairing"]["method"] = "server-ack"
    if "block_bins" in out_extra:
        w["block_bins"] = out_extra.pop("block_bins")
    if "lie_bins" in out_extra:
        w["lie_bins"] = out_extra.pop("lie_bins")
    add = {"schema": 2, "weapon": wid, "scenario_id": sid, "cond": cond, "cond_fp": fp, "w": w}
    if wid != "lg" or no_hits:   # the headline fields (shots, hits, unreg/ghost) in this weapon's / aim's terms
        add.update(out_extra)
    return add


def text(add):
    """Human summary of extend()'s metrics (analyze.py prints it)."""
    w = add["w"]
    lines = [f"weapon {add['weapon']} ({w['profile']['class']} mode {w['profile']['mode']}), aim {w['aim']}, scenario {add['scenario_id']} "
             f"(conditions {add['cond_fp']}); paired shots {w['pairing']['pairs']}"]
    for k, m in w["metrics"].items():
        ci = f" (95% CI [{m['lo']}, {m['hi']}])" if m.get("lo") is not None else ""
        n = f", n={m['n']}" if m.get("n") is not None else ""
        lines.append(f"  {k:24s} {m['v']} {m['unit']}{ci}{n}")
    if w.get("block_bins"):
        lines.append("  block bins (server angle: reg/shots): " + ", ".join(f"{k}: {v['reg']}/{v['shots']}" for k, v in w["block_bins"].items()))
    if w.get("lie_bins"):
        lbl = "false heads/shots" if w["aim"] == "lie-head" else "false hits/shots"
        lines.append(f"  lie bins (gap uu -> {lbl}): " + ", ".join(
            f"{k}uu: {v['heads'] if w['aim'] == 'lie-head' else v['hits']}/{v['shots']} ({v['rate_pct']}%)"
            for k, v in w["lie_bins"].items()))
    for x in w.get("warnings", []):
        lines.append(f"  WARNING: {x}")
    return "\n".join(lines)


# ---------------------------------------------------------------- ghost-vs-gap curve input (ghost-curve.py)

def miss_gap_shots(d):
    """Per-shot input of the ghost-vs-gap curve for one aim=miss run of an instant-hit weapon (lg, sniper, shock).

    Returns (shots, why): shots = [{"gap": uu, "ghost": 0|1}] for every client shot the client saw miss (NBSHOT
    miss=1 and p <= 0.01, the hit.ghost_pct population of extend()) that pairs with a server shot; gap = NBSHOT gap=
    (NBClient ShotGap: uu past the collision cylinder, logged as int); ghost = the server registered damage on the
    target for the paired shot (LG main arc only, 50+ damage). Needs the per-shot server log of bench t21+ (NBSSHOT,
    NBDMG); older runs (the Lightning Gun lag test runs on t19) give ([], reason). Changes no published metric."""
    d = Path(d)
    srv = read(d / "server.log", SERVER_TAGS)
    cli = read(d / "client.log", CLIENT_TAGS)
    prof = profile(srv, cli)
    wid, wm = prof["id"], prof["mode"]
    if wid not in INSTANT_ONE:
        return [], f"weapon {wid}: not a one-trace instant-hit weapon"
    if not srv["NBSSHOT"]:
        return [], "no per-shot server log (NBSSHOT, bench t21+)"
    cshots = [s for s in cli["NBSHOT"] if int(s.get("mode", wm)) == wm]
    sshots = [s for s in srv["NBSSHOT"] if int(s.get("mode", -1)) == wm]
    pairs, _res, _w = align([f(s["t"]) for s in cshots], [f(s["t"]) for s in sshots])
    sshot_t = {int(s["n"]): f(s["t"]) for s in sshots}
    dmg = [e for e in srv["NBDMG"] if e.get("who") == "t" and e.get("by") == "1" and eff_dmg(e) >= (50 if wid == "lg" else 1)]
    reg = defaultdict(list)
    for e, n in zip(dmg, attribute(dmg, sshot_t, {}, False)):
        if n is not None:
            reg[n].append(e)
    sn = [int(s["n"]) for s in sshots]
    out = []
    for i, j in pairs:
        s = cshots[i]
        if s.get("miss") != "1" or not (0 <= f(s.get("p"), -1) <= 0.01):
            continue
        out.append({"gap": f(s.get("gap"), 0.0), "ghost": 1 if reg.get(sn[j]) else 0})
    return out, "" if out else "no paired client-missed shots"

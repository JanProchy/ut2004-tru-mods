#!/usr/bin/env python3
"""Summarises one TRUNetBench run: client shots (NBSHOT) against server hits (NBHIT), the NewNet shot
telemetry (TRUNET), server tick rate and ping. Prints a text summary and writes result.json (the "result"
object of the status feed, see README). Bench t21+ runs (any weapon) get the weapon metrics of wmetrics.py
on top. Usage: python3 -I analyze.py <run directory>"""
import json
import math
import statistics
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wmetrics  # noqa: E402

KV = re.compile(r"(\w+)=(\S*)")


def lines(path, tag):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    text = p.read_text(encoding="latin-1", errors="replace")
    rows = text.splitlines()
    if rows and not text.endswith("\n"):
        rows.pop()   # the client is stopped mid-write at the end of a run: the last line is cut off
    for l in rows:
        i = l.find(tag + " ")
        if i >= 0:
            out.append(dict(KV.findall(l[i + len(tag) + 1:])))
    return out


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(k, n):
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.1f} % ({k}/{n}, 95% CI {100 * lo:.1f}-{100 * hi:.1f} %)"


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


MANEUVERS = ("run", "strafe", "jump", "double jump", "dodge", "dodge jump", "wall dodge", "wall dodge jump")


def poisson_ci(k, z=1.96):
    """Approximate 95 % interval of a count (Wilson-like for Poisson)."""
    h = z * math.sqrt(k + z * z / 4)
    return (max(0.0, k + z * z / 2 - h), k + z * z / 2 + h)


def smooth_stats(line):
    """One NBSMOOTH line (cumulative counters of NBSmooth) -> snaps per minute, sizes, per maneuver."""
    if not line:
        return None
    secs = float(line.get("secs", 0)) or 0.0
    frames, snaps = int(line.get("frames", 0)), int(line.get("snaps", 0))
    if not secs or not frames:
        return None
    mins = secs / 60
    lo, hi = poisson_ci(snaps)
    bins = [int(x) for x in line.get("bins", "0,0,0,0,0,0,0").split(",")]
    edges = (1, 2, 5, 10, 20, 50, 999)
    acc, p95 = 0, None
    for b, e in zip(bins, edges):
        acc += b
        if p95 is None and acc >= 0.95 * frames:
            p95 = e
    man = {}
    for name, part in zip(MANEUVERS, line.get("man", "").split(",")):
        try:
            ms, mf, msum = (int(x) for x in part.split("/"))
        except ValueError:
            continue
        if mf:
            msec = secs * mf / frames
            man[name] = {"snaps": ms, "secs": round(msec), "snaps_min": round(60 * ms / msec, 2) if msec else None,
                         "mean_uu": round(msum / ms) if ms else None}
    return {"secs": round(secs), "frames": frames, "snaps": snaps, "snaps_min": round(snaps / mins, 2),
            "snaps_ci": [round(lo / mins, 2), round(hi / mins, 2)], "mean_uu": round(int(line.get("snapsum", 0)) / snaps) if snaps else None,
            "max_uu": int(line.get("max", 0)), "p95_uu": p95, "teleports": int(line.get("tele", 0)), "fps": round(frames / secs),
            "by_maneuver": man}


def pooled_line(rows):
    """Several NBSMOOTH lines as one: the counters are sums, so two directions of one duel simply add up."""
    out = {k: str(sum(int(r.get(k, 0)) for r in rows)) for k in ("secs", "frames", "snaps", "snapsum", "tele")}
    out["max"] = str(max(int(r.get("max", 0)) for r in rows))
    out["bins"] = ",".join(str(sum(b)) for b in zip(*([int(x) for x in r["bins"].split(",")] for r in rows)))
    out["man"] = ",".join("/".join(str(sum(p)) for p in zip(*(map(int, m.split("/")) for m in man)))
                          for man in zip(*(r["man"].split(",") for r in rows)))
    return out


def view_stats(rows):
    """NBANGLE lines (NBAngle: the opponent's jumps in the own view, degrees) -> pooled snaps per minute."""
    secs, snaps = sum(int(r["secs"]) for r in rows), sum(int(r["snaps"]) for r in rows)
    if not secs:
        return None
    lo, hi = poisson_ci(snaps)
    return {"secs": secs, "snaps": snaps, "snaps_min": round(60 * snaps / secs, 2),
            "snaps_ci": [round(60 * lo / secs, 2), round(60 * hi / secs, 2)],
            "mean_deg": round(sum(float(r["snapsum"]) for r in rows) / snaps, 2) if snaps else None,
            "max_deg": round(max(float(r["max"]) for r in rows), 2)}


def duel_result(d):
    """aim=duel, duel-wall: both players move and both clients measure. Headline: how each sees the other, both
    directions pooled. Nothing without both clients' logs, since one direction alone is a different test."""
    obs, own, view, mans = {}, {}, {}, {}
    for who, log in (("shooter", "client.log"), ("target", "target.log")):
        rows = lines(d / log, "NBSMOOTH")
        for part, found in ((obs, [x for x in rows if x.get("role") == "obs"]), (own, [x for x in rows if x.get("role") == "self"]),
                            (view, lines(d / log, "NBANGLE")), (mans, [x for x in lines(d / log, "NBMAN") if "okcount" in x])):
            if found:
                part[who] = found[-1]
    out = {"shots": 0, "move_test": True, "smooth": None, "smooth_self": None}
    if not all(len(part) == 2 for part in (obs, own, view, mans)):
        return out
    out["smooth"] = smooth_stats(pooled_line(list(obs.values())))
    out["smooth_self"] = smooth_stats(pooled_line(list(own.values())))
    if not out["smooth"]:
        return out
    out["snaps_min"], out["snaps_ci"] = out["smooth"]["snaps_min"], out["smooth"]["snaps_ci"]
    duel = {"view": view_stats(list(view.values()))}
    for who in ("shooter", "target"):
        sides = smooth_stats(obs[who]), smooth_stats(own[who]), view_stats([view[who]])
        duel[who] = dict(zip(("sees_min", "own_min", "view_min"), (s and s["snaps_min"] for s in sides)))
    srv = lines(d / "server.log", "NBDUEL")
    if srv and int(srv[-1]["ticks"]):
        s = srv[-1]
        duel["still_pct"] = [round(100 * int(s[k]) / int(s["ticks"]), 1) for k in ("sstill", "tstill")]
        duel["dist_uu"] = [int(s["dmin"]), int(s["dmax"])]
    out["duel"] = duel
    counts = [[[int(n) for n in p.split("/")] for p in m["okcount"].split(",")] for m in mans.values()]
    out["maneuvers"] = {n: {"ok": a[0] + b[0], "count": a[1] + b[1]} for n, a, b in zip(MANEUVERS, *counts)}
    out["wall_side"] = int(mans["target"].get("wall", 0))
    return out


CALIBRATION_BUILDS = tuple(f"TRUNetBench_cal{i}" for i in range(1, 8))


class InvalidObservation(ValueError):
    """The recorded events cannot support a registration rate."""


def hit_events(d, shots):
    hits = lines(d / "server.log", "NBHIT")
    info = wmetrics.run_info(d)
    builds = ("TRUNetBench_t19", "TRUNetBench_t36", *CALIBRATION_BUILDS)
    if info.get("pb") not in builds or info.get("weapon") != "lg":
        return hits, {}
    # these builds log any sufficiently large damage event on the target. An unrelated
    # rocket can arrive even after the first shot. Never trim by time or count.
    accepted, excluded = [], Counter()
    for hit in hits:
        kind = hit.get("type")
        if kind in ("DamTypeSniperShot", "DamTypeSniperHeadShot"):
            accepted.append(hit)
        elif kind == "DamTypeRocket":
            excluded[kind] += 1
        else:
            raise InvalidObservation(f"unrecognized LG damage type: {kind}")
    if accepted and not shots:
        # server telemetry counts reported shots, not the shots these hits belong to: no rate without the client log
        raise InvalidObservation(f"{len(accepted)} LG hits without recorded client shots (client log lost?)")
    if len(accepted) > len(shots):
        raise InvalidObservation(f"{len(accepted)} LG hits exceed {len(shots)} recorded client shots")
    return accepted, dict(excluded)


def tus_round_check(d):
    """TUS game runs (TRUNetBenchTusProbe2 and 3, NBTUSROUND lines): one round, live before the shooter's first shot, for the
    whole run. A shot fired during TAM's round-start countdown deals no damage and would count as an unregistered hit;
    a round that ends (time limit, overtime) or restarts mid-run starts a new countdown. Runs without the probe's lines
    (other netcodes, older TUS runs) are not checked."""
    rows = lines(d / "server.log", "NBTUSROUND")
    if not rows:
        return
    if any(r.get("event") == "error" for r in rows):
        raise InvalidObservation("TUS round probe could not read TAM's round state")
    live = [i for i, r in enumerate(rows) if r.get("event") == "live"]
    if not live:
        raise InvalidObservation("TUS round never went live")
    if rows[live[0]].get("shots") != "0":
        raise InvalidObservation(f"{rows[live[0]].get('shots')} shots before the TUS round went live")
    after = rows[live[0] + 1:]
    if any(r.get("event") in ("countdown", "shorten", "live") for r in after):
        raise InvalidObservation("the TUS round restarted during the run")
    for r in after:
        if r.get("event") != "tick":
            continue
        try:
            remain, count = int(r.get("remain", "")), int(r.get("countdown", ""))
        except ValueError:
            raise InvalidObservation("TUS round probe logged an unreadable round clock") from None
        if count != 0:
            raise InvalidObservation("the TUS round restarted during the run")
        if remain <= 0:
            raise InvalidObservation("the TUS round time ran out during the run (overtime)")


MAX_SHOT_GAP = 30   # s; the slowest weapon fires every 5 s


def shooting_check(d, shots, cstat):
    """A dead player ends the measurement, and the rest of the run measures nothing (the translocator test telefragged its
    target). Only for the bench's own maps: the runs on DM-Rankin are published as they are."""
    if wmetrics.run_info(d).get("map") not in ("DM-NetBench", "DM-NetBench2", "DM-NetBench3"):
        return
    times = [float(x["t"]) for x in shots if "t" in x]
    if not times:
        return
    times += [float(x["t"]) for x in cstat[-1:] if "t" in x]
    gap = max((b - a for a, b in zip(times, times[1:])), default=0)
    if gap > MAX_SHOT_GAP:
        raise InvalidObservation(f"no shot for {gap:.0f} s: shooter or target gone")


MAX_LINK_STALL = 1.0     # s of a run
LINK_SLOW_MS = 100       # above the run's median
LINK_TWICE_MS = 2500     # a connect is sent again after 1 s, then after 2 more: this slow, two in a row were lost
LINK_EVERY = 0.25        # s between probes (linkwatch.py)


def link_stalls(probes):
    """Seconds the line stalled: probes [(start, ms)], ms < 0 = no answer. One slow probe between normal ones is a
    single lost packet (0.1 % of them on 18 and 19 December, hitting one of four parallel benches at a time, with
    no effect on the results of 99 re-measured runs) and counts nothing. Slow probes in a row are a stall as long as
    the time they span, at least a quarter second each. A probe that lost two packets in a row saw at least a second
    of it. Files of the first linkwatch.py, where a probe waited for the one before, cannot tell a one second stall
    from one lost packet, and two lost packets in a row read as a stall there."""
    probes = sorted(probes)
    answered = sorted(ms for _, ms in probes if ms >= 0)
    usual = answered[len(answered) // 2] if answered else 0
    twice = lambda ms: ms < 0 or ms > usual + LINK_TWICE_MS   # noqa: E731
    total, row = 0.0, []
    for start, ms in probes + [(None, usual)]:
        if start is not None and (ms < 0 or ms > usual + LINK_SLOW_MS):
            row.append((start, ms))
            continue
        if row:
            span = max(row[-1][0] - row[0][0] + LINK_EVERY, len(row) * LINK_EVERY) if len(row) > 1 else 0.0
            total += max(span, 1.0) if any(twice(m) for _, m in row) else span
            row = []
    return total


def link_check(d):
    """The line between the runner and the bench host, measured next to the run (linkwatch.py; older runs have no file).
    On 17 December two stalls of up to 1.3 s hit all four instances at once and cost netcodes up to 35 % of their hits."""
    p = Path(d) / "link.txt"
    if not p.exists():
        return
    probes = []
    for x in p.read_text().splitlines():
        try:
            start, ms = x.split()
            probes.append((float(start), float(ms)))
        except ValueError:
            pass   # a line cut off when the probe was stopped
    if len(probes) < 100:
        raise InvalidObservation("the line to the bench host was not measured")
    stalled = link_stalls(probes)
    if stalled >= MAX_LINK_STALL:
        raise InvalidObservation(f"the line to the bench host stalled for {stalled:.1f} s")


def result(d):
    """The machine-readable summary (status feed "result" object)."""
    d = Path(d)
    link_check(d)
    tus_round_check(d)
    shots = lines(d / "client.log", "NBSHOT")
    cstat = lines(d / "client.log", "NBCSTAT")
    shooting_check(d, shots, cstat)
    hits, excluded = hit_events(d, shots)
    sstat = lines(d / "server.log", "NBSTAT")
    tel = lines(d / "server.log", "TRUNET shot")
    r1 = lambda x: None if x is None else round(x, 1)
    # the client fires only when its trace is on the target (and the head), so every logged shot is a
    # believed hit; body/head in NBSHOT are re-checked a frame later and miss when the shooter moves
    body = len(shots)
    if not shots and tel:   # client log lost: the shots the client reported to the server (attributed LG hits: hit_events refuses)
        body = sum(1 for t in tel if t.get("bel") == "1")
    n_hits = len(hits)
    out = {"shots": body, "hits": n_hits, "unreg_pct": None, "unreg_ci": None,
           "head_shots": None, "head_lost_pct": None, "head_lost_ci": None, "tel": None,
           "ping_ms": None, "tick": None, "client_fps": None, "moving_pct": None}
    if excluded:
        out["excluded_hit_types"] = excluded
    obs = [x for x in lines(d / "client.log", "NBSMOOTH") if x.get("role") == "obs"]
    if lines(d / "client.log", "NBANGLE"):
        out |= duel_result(d)
    elif obs:
        # smoothness test (aim=move, move-lift, move-pad): how the watcher saw the moving player, and the mover's own corrections
        mine = [x for x in lines(d / "target.log", "NBSMOOTH") if x.get("role") == "self"]
        mans = lines(d / "target.log", "NBMAN")
        out["shots"] = 0
        out["move_test"] = True
        out["smooth"] = smooth_stats(obs[-1])
        out["smooth_self"] = smooth_stats(mine[-1]) if mine else None
        if out["smooth"]:
            out["snaps_min"] = out["smooth"]["snaps_min"]
            out["snaps_ci"] = out["smooth"]["snaps_ci"]
        last = next((m for m in reversed(mans) if "okcount" in m), None)
        if last:
            pairs = last["okcount"].split(",")
            out["maneuvers"] = {n: {"ok": int(p.split("/")[0]), "count": int(p.split("/")[1])} for n, p in zip(MANEUVERS, pairs)}
            out["wall_side"] = int(last.get("wall", 0))
    elif any(s.get("miss") == "1" for s in shots):
        # miss mode: the client aimed beside the target and its trace missed; every server hit is a ghost hit
        out["aim_miss"] = True
        out["ghost_pct"] = r1(100 * n_hits / body) if body else None
        out["ghost_ci"] = [r1(100 * x) for x in wilson(min(n_hits, body), body)] if body else None
        out["miss_gap_mean"] = r1(mean([int(s.get("gap", 0)) for s in shots]))
    elif any(s.get("lie") for s in shots):
        # lying-client mode: client aimed off-target (lie-body), at body (lie-head), or through wall (lie-wall),
        # but spoofed the local target so the netcode's client trace claimed a hit/headshot
        lk = next(s["lie"] for s in shots if s.get("lie"))
        n_head = sum(1 for h in hits if h.get("head") == "1")
        vkey = "lhead" if lk == "head" else "lhit"
        out["aim_lie"] = lk
        out["head_hits"] = n_head
        out["lie_verified_pct"] = r1(100 * sum(1 for s in shots if s.get(vkey) == "1") / body) if body else None
        if lk == "head":
            out["body_hit_pct"] = r1(100 * min(n_hits, body) / body) if body else None
            out["false_head_pct"] = r1(100 * min(n_head, body) / body) if body else None
            out["false_head_ci"] = [r1(100 * x) for x in wilson(min(n_head, body), body)] if body else None
        else:
            out["false_hit_pct"] = r1(100 * min(n_hits, body) / body) if body else None
            out["false_hit_ci"] = [r1(100 * x) for x in wilson(min(n_hits, body), body)] if body else None
    elif body:
        k = max(0, body - n_hits)
        out["unreg_pct"] = r1(100 * k / body)
        out["unreg_ci"] = [r1(100 * x) for x in wilson(k, body)]
    if any(s.get("aimhead") == "1" for s in shots):
        nh = len(shots)
        k = max(0, nh - sum(1 for h in hits if h.get("head") == "1"))
        out["head_shots"] = nh
        if nh:
            out["head_lost_pct"] = r1(100 * k / nh)
            out["head_lost_ci"] = [r1(100 * x) for x in wilson(k, nh)]
    if tel:
        res = Counter(t.get("res") for t in tel)
        out["tel"] = {k: res[k] for k in ("HIT", "FIX", "TOL", "UNREG", "GHOST", "REV", "MISS") if res[k]}
        out["tel"]["rep0_pct"] = r1(100 * sum(1 for t in tel if t.get("rep") == "0") / len(tel))
        out["moving_pct"] = r1(100 * sum(1 for t in tel if int(t.get("sv", 0)) > 50) / len(tel))
        # TRUnet v6+: hits the server accepted only because the client claimed them (the trust a modified client could
        # abuse): body tolerance (res=TOL) per seen hit, head tolerance (headshot given with hd >= 0 and no time fix)
        # per seen headshot. ut-admin compares the live players with these.
        if any("hd" in t for t in tel):
            bel = [t for t in tel if t.get("bel") == "1"]
            belh = [t for t in tel if t.get("belh") == "1"]
            out["trust"] = {"tol": sum(1 for t in bel if t.get("res") == "TOL"), "seen": len(bel),
                            "head_tol": sum(1 for t in belh if t.get("head") == "1" and int(t.get("hd", -1)) >= 0 and t.get("hfix", "0") == "0"),
                            "head_seen": len(belh)}
    # bench client brought the LG up before it replicated (fixed in TRUNetBench_t19); broke HexedNET for the whole run
    clog = (d / "client.log").read_text(encoding="latin-1", errors="replace") if (d / "client.log").exists() else ""
    out["weapon_state_wrong"] = clog.count("ClientState was WRONG") + clog.count("BringUp:000F) Accessed None 'Instigator'")
    out["shooter_resets"] = int(sstat[-1].get("sresets", 0)) if sstat else 0
    if sstat and "shots" in sstat[-1]:   # bench t15+: shots the server saw, for any netcode
        out["server_shots"] = int(sstat[-1]["shots"])
    tp = [int(x["tping"]) for x in sstat if int(x.get("tping", -1)) >= 0]
    if tp:   # target is a second client
        out["target_ping_ms"] = round(statistics.median(tp))
        out["target_resets"] = int(sstat[-1].get("tresets", 0))
    pings = [int(s["ping"]) for s in sstat if "ping" in s]
    ticks = [float(s["tick"]) for s in sstat if "tick" in s]
    fps = [float(c["fps"]) for c in cstat if "fps" in c]
    if pings:
        out["ping_ms"] = round(statistics.median(pings))
    if ticks:
        out["tick"] = r1(mean(ticks))
    if fps:
        out["client_fps"] = round(mean(fps))
    # bench t21+ (weapon profiles): weapon metrics; runs of older bench versions keep exactly the keys above
    if wmetrics.has_weapon_logs(d) and not out.get("move_test"):
        out.update(wmetrics.extend(d, out))
    return out


def main(d):
    d = Path(d)
    info = (d / "run.txt").read_text() if (d / "run.txt").exists() else ""
    shots = lines(d / "client.log", "NBSHOT")
    cstat = lines(d / "client.log", "NBCSTAT")
    hits, excluded = hit_events(d, shots)
    sstat = lines(d / "server.log", "NBSTAT")
    tel = lines(d / "server.log", "TRUNET shot")

    print(info.strip())
    if excluded:
        print("Excluded unrelated damage:", excluded)
    if wmetrics.has_weapon_logs(d) and not lines(d / "client.log", "NBSMOOTH"):
        add = wmetrics.extend(d, {})
        print(wmetrics.text(add))
        if add["weapon"] != "lg" or add["w"]["aim"] in ("self", "block"):
            r = result(d)
            if r.get("aim_miss"):
                print(f"GHOST (shots the client saw miss, server registered): {r.get('ghost_pct')} % (95% CI {r.get('ghost_ci')})")
            elif r.get("unreg_pct") is not None:
                print(f"UNREG ({add['weapon']}): {r.get('unreg_pct')} % (95% CI {r.get('unreg_ci')}), shots {r.get('shots')}, registered {r.get('hits')}")
            else:
                print(f"shots {r.get('shots')}, server registered {r.get('hits')} (no hit registration headline for "
                      f"{add['weapon']} with aim {add['w']['aim']}, see the metrics above)")
            return
    aimhead = any(s.get("aimhead") == "1" for s in shots)
    body_bel = shots
    head_bel = shots if any(s.get("aimhead") == "1" for s in shots) else []
    n_hits = len(hits)
    n_head = sum(1 for h in hits if h.get("head") == "1")
    print(f"client shots: {len(shots)} (client saw body hit {len(body_bel)}, head {len(head_bel)})")
    print(f"server hits:  {n_hits} (headshots {n_head})")
    n = len(body_bel)
    obs = [x for x in lines(d / "client.log", "NBSMOOTH") if x.get("role") == "obs"]
    if obs:
        r = result(d)
        sm, ss = r.get("smooth"), r.get("smooth_self")
        if sm:
            print(f"SNAPS seen by the watcher: {sm['snaps_min']}/min (95% CI {sm['snaps_ci'][0]}-{sm['snaps_ci'][1]}), {sm['snaps']} in {sm['secs']} s, "
                  f"mean {sm['mean_uu']} uu, max {sm['max_uu']} uu, p95 residual <= {sm['p95_uu']} uu, fps {sm['fps']}, teleports {sm['teleports']}")
            for k, v in sm["by_maneuver"].items():
                print(f"  {k:16s} {v['snaps_min']}/min ({v['snaps']} in {v['secs']} s, mean {v['mean_uu']} uu)")
        if r.get("duel"):
            v, sides = r["duel"]["view"], r["duel"]
            print(f"in the own view: {v['snaps_min']} jumps/min of 0.35 degrees or more (95% CI {v['snaps_ci'][0]}-{v['snaps_ci'][1]}), "
                  f"mean {v['mean_deg']}, max {v['max_deg']} degrees")
            print("per player (sees the other / own corrections / in view, per min):",
                  {w: list(sides[w].values()) for w in ("shooter", "target")}, "still %", sides.get("still_pct"), "distance uu", sides.get("dist_uu"))
        if ss:
            print(f"own corrections of the moving player: {ss['snaps_min']}/min, mean {ss['mean_uu']} uu, max {ss['max_uu']} uu")
        print("maneuvers ok/count:", r.get("maneuvers"), "wall side", r.get("wall_side"))
        return
    if any(s.get("miss") == "1" for s in shots):
        print(f"GHOST (client aimed beside the target and missed, server hit): {pct(min(n_hits, n), n)}")
        print(f"  gap past the collision cylinder: mean {mean([int(s.get('gap', 0)) for s in shots]):.1f} uu")
        return
    if any(s.get("lie") for s in shots):
        lk = next(s["lie"] for s in shots if s.get("lie"))
        vkey = "lhead" if lk == "head" else "lhit"
        ver = sum(1 for s in shots if s.get(vkey) == "1")
        sync = sum(1 for s in shots if s.get("lsync") == "1")
        if lk == "head":
            print(f"LIE-HEAD (aimed at body, claimed headshot): false headshots {pct(min(n_head, n), n)}, body hits {pct(min(n_hits, n), n)}")
        elif lk == "wall":
            print(f"LIE-WALL (target behind solid wall, claimed hit): false hits {pct(min(n_hits, n), n)}")
        elif lk == "high":
            print(f"LIE-HIGH (aimed above walking target, claimed hit): false hits {pct(min(n_hits, n), n)}")
        elif lk == "eye":
            print(f"LIE-EYE (shifted local shooter eye sideways, claimed hit): false hits {pct(min(n_hits, n), n)}")
        else:
            print(f"LIE-BODY (aimed beside target, claimed hit): false hits {pct(min(n_hits, n), n)}")
        print(f"  client spoof verified: {pct(ver, n)}; synchronous fire: {pct(sync, n)}")
        return
    print(f"UNREG (client saw a hit, server none): {pct(max(0, n - n_hits), n)}")
    if aimhead:
        nh = len(head_bel)
        print(f"HEADSHOT LOST (client saw head, server no headshot): {pct(max(0, nh - n_head), nh)}")
    if tel:
        res = Counter(t.get("res") for t in tel)
        print("NewNet telemetry:", dict(res))
        bel = [t for t in tel if t.get("bel") == "1"]
        print(f"  server-side unreg (bel=1, res=UNREG): {pct(res['UNREG'], len(bel))}")
        print(f"  saved by the +-rewind search (FIX):   {pct(res['FIX'], len(bel))}")
        belh = [t for t in tel if t.get("belh") == "1"]
        if belh:
            lost = sum(1 for t in belh if t.get("head") != "1")
            print(f"  headshot lost (belh=1, head=0):       {pct(lost, len(belh))}")
        hd = sorted(int(t["hd"]) for t in tel if int(t.get("hd", -1)) >= 0)
        if hd:   # TRUnet v4+: distance of the ray from the server's head estimate for headshots the client saw
            print(f"  head distance of claimed headshots the estimate missed (uu, head radius 9): {hd}")
            for tol in (1.5, 2.0, 2.5):
                print(f"    within {tol}x radius: {sum(1 for x in hd if x < 9 * tol)}/{len(hd)}")
        hfix = [t for t in tel if t.get("hfix") not in (None, "0")]
        if hfix:
            print(f"  headshots found by the +-time head search (hfix): {len(hfix)}")
        norep = sum(1 for t in tel if t.get("rep") == "0")
        print(f"  shots with client eye/aim rejected (rep=0): {pct(norep, len(tel))}")
        fixes = Counter(t.get("fix") for t in tel if t.get("fix") not in (None, "0"))
        if fixes:
            print("  rewind offsets of fixes (ms):", dict(sorted(fixes.items(), key=lambda x: int(x[0]))))
        pdt = [int(t["pdt"]) for t in tel if "pdt" in t]
        print(f"  rewind (pdt) mean {mean(pdt):.0f} ms, min {min(pdt)} max {max(pdt)}")
        un = [t for t in tel if t.get("res") == "UNREG"]
        if un:
            print("  unreg victim physics:", dict(Counter(t.get("vph") for t in un)),
                  "speed mean", f"{mean([int(t['vv']) for t in un]):.0f}")
    ticks = [float(s["tick"]) for s in sstat if "tick" in s]
    pings = [int(s["ping"]) for s in sstat if "ping" in s]
    if ticks:
        print(f"server tick: mean {mean(ticks):.1f}, min {min(ticks):.1f}; shooter ping (server) mean {mean(pings):.0f} ms, max {max(pings)}")
    fps = [float(c["fps"]) for c in cstat if "fps" in c]
    if fps:
        print(f"client fps: mean {mean(fps):.0f}, min {min(fps):.0f}; anims seen: {dict(Counter(c.get('anim') for c in cstat))}")
    if tel:
        mv = [t for t in tel if int(t.get("sv", 0)) > 50]
        print(f"shooter moving at {len(mv)}/{len(tel)} shots; unreg moving {sum(1 for t in mv if t.get('res') == 'UNREG')}, "
              f"standing {sum(1 for t in tel if t not in mv and t.get('res') == 'UNREG')}")
    ph = Counter(s.get("ph") for s in body_bel)
    if ph:
        print("target physics at client shots:", dict(ph))


def cli(d):
    """Print the report and write result.json. A run that cannot be scored keeps no summary."""
    out = Path(d) / "result.json"
    try:
        tus_round_check(Path(d))   # before any report: an invalid TUS run prints no metrics
        main(d)
        summary = result(d)
    except InvalidObservation as exc:
        out.unlink(missing_ok=True)   # a summary from an earlier analysis would look current
        print(f"invalid observation: {exc}", file=sys.stderr)
        return 2
    out.write_text(json.dumps(summary) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1]))

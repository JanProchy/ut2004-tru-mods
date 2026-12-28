"""Public broadcast view. Only known measurements cross the boundary, never log lines or paths."""

import datetime
import math
import re

EVENT = re.compile(r"^(?:ScriptLog: )?(TRUNET shot|NBSHOT|NBCSTAT|NBSTAT|NBHIT|NBDMG|NBSSHOT|NBSMOOTH|NBANGLE) (.*)")
FIELD = re.compile(r"(?:^| )(\w+)=([^ ]+)")
NAMES = {
    "TRUUTComp_v18": "TRUnet v14",
    "TRUUTComp_v19": "TRUnet v15",
    "TRUUTComp_v20": "TRUnet v17",
    "TRUUTComp_v23": "TRUnet 1.10",
    "TRUUTComp_v24": "TRUnet 1.11",
    "TRUUTComp_t23": "WSUTComp+",
    "WSUTComp_V34": "WSUTComp V34",
    "WSUTComp_V35": "WSUTComp",
    "UTCompv20": "UTComp v20",
    "UTCompv51": "F51 HitReg",
    "HexedNETv10": "HexedNET",
    "MiAHexedNET": "MiAHexedNET",
    "HexedNET": "MiAHexedNET",
    "NetcodePlus_WS34": "NetcodePlus",
}
AIMS = {
    "head": "Headshots",
    "body": "Body hits",
    "move": "Movement",
    "duel": "Position snaps",
    "duel-wall": "Wall dodges",
    "miss": "Near misses",
    "feet": "Splash",
    "knock": "Knockback",
    "self": "Self damage",
    "block": "Blocked shots",
    "move-lift": "Lift / movement",
    "move-pad": "Jump pads",
    "lift-head": "Lift / head",
    "lift-body": "Lift / body",
    "lift-miss": "Lift / miss",
    "lie-body": "False body",
    "lie-head": "False head",
    "lie-high": "Above target",
    "lie-eye": "Eye offset",
    "lie-wall": "Through wall",
}
WEAPONS = {
    "lg": "Lightning Gun",
    "shock": "Shock Rifle",
    "rocket": "Rocket Launcher",
    "flak": "Flak Cannon",
    "mini": "Minigun",
    "link": "Link Gun",
    "sniper": "Sniper Rifle",
    "shock-alt": "Shock core",
    "combo": "Shock combo",
    "mini-alt": "Minigun alt",
    "ar": "Assault Rifle",
    "ar-alt": "AR grenade",
    "link-alt": "Link beam",
    "flak-alt": "Flak shell",
    "rocket-alt": "Rocket volley",
    "bio": "Bio Rifle",
    "bio-alt": "Bio charged",
    "shield": "Shield Gun",
    "trans": "Translocator",
    "mine": "Mine Layer",
    "gl": "Grenade Launcher",
    "avril": "AVRiL",
    "redeemer": "Redeemer",
}


def number(value):
    try:
        n = float(value)
        if math.isfinite(n) and 0 <= n < 10_000_000:
            return n
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def value(fields, key, unit=""):
    n = number(fields.get(key))
    return f"{n:g}{unit}" if n is not None else "–"


def stamp(run):
    try:
        return datetime.datetime.fromisoformat(run["started"]).timestamp()
    except (KeyError, AttributeError, ValueError, TypeError, OSError, OverflowError):
        return None


def profile(netem):
    if not netem:
        return "Clean link"
    delay = re.search(r"\bdelay (\d+(?:\.\d+)?)ms(?: (\d+(?:\.\d+)?)ms)?", netem)
    loss = re.search(r"\bloss (\d+(?:\.\d+)?)%", netem)
    parts = []
    if delay:
        parts.append(delay[1] + (" ± " + delay[2] if delay[2] else "") + " ms")
    if loss:
        parts.append(loss[1] + "% loss")
    return "  /  ".join(parts) or "Custom link"


def title(run):
    pkg = (run.get("package") or "").split(".")[0].split("__")[0]
    name = run.get("netcode") or pkg
    name = NAMES.get(name, name)
    if run.get("mode") == "stock":
        name = "Stock"
    if run.get("mode") == "game" and name in ("", "Stock", "TAMv45_Alpha"):
        variant = run.get("label", "").split("-")[0]
        name = {
            "tamlegacy": "TUS Legacy",
            "tamsoftmax": "TUS Softmax",
            "tamclamp": "TUS Clamp",
            "tamclampultra": "TUS Clamp Ultra",
        }.get(variant, "TUS")
    return re.sub(r"[^a-zA-Z0-9 .+_-]", "", name).split(" (")[0][:32].strip() or "NetBench"


def describe(run, index):
    weapon = run.get("weapon") or "lg"
    return {
        "name": title(run),
        "index": index,
        "aim": AIMS.get(run.get("aim"), "Scenario"),
        "weapon": WEAPONS.get(weapon, re.sub("[^a-z-]", "", weapon)[:16].title()),
        "link": profile(run.get("netem")),
        "inbound": profile(run["netem_in"]) if run.get("netem_in") else "",
        "moving": bool(run.get("move")),
        "tick": value(run, "tick"),
        "secs": number(run.get("secs")) or 0,
    }


RATES = {
    "unreg_pct": "unreg",
    "ghost_pct": "ghost",
    "false_hit_pct": "false hits",
    "false_head_pct": "false heads",
    "head_lost_pct": "HS lost",
}


def summary(run):
    result = run.get("result") or {}
    first = None
    for key, label in RATES.items():
        rate = number(result.get(key))
        if rate is not None:
            if rate:
                return f"{rate:.1f}% {label}" if rate >= 0.05 else f"<0.1% {label}"
            first = first or label
    if first:
        return f"0.0% {first}"
    snaps = number(result.get("snaps_min"))
    if snaps is not None:
        return f"{snaps:.1f} snaps/min"
    return value(result, "hits") + " hits"


def events(lines):
    for line in lines:
        match = EVENT.match(line[:1500])
        if match:
            fields = dict(FIELD.findall(match[2]))
            t = number(fields.get("t"))
            if t is not None:
                yield match[1], fields, t


def row(t, label, left, right, tone="plain"):
    return [t, label, left, right, tone]


def client_view(lines):
    rows, stat = [], {}
    for kind, f, t in events(lines):
        if kind == "NBCSTAT":
            stat = {"fps": value(f, "fps"), "ping": value(f, "ping"), "shots": value(f, "shots")}
        elif kind == "NBSHOT":
            label = (
                "MISS"
                if f.get("miss") == "1"
                else "HEAD"
                if f.get("head") == "1"
                else ("BODY" if f.get("body") == "1" else "FIRE")
            )
            motion = {"PHYS_Falling": "Airborne", "PHYS_Walking": "Grounded"}.get(f.get("ph"), "Target")
            rows.append(
                row(t, label, "#" + value(f, "n"), motion + "  /  " + value(f, "dist", " uu"), "blue")
            )
        elif kind == "NBANGLE":
            # both players move: jumps of the opponent in the own view, 0.35 degrees and more
            rows.append(row(t, "VIEW", value(f, "secs", " s"), value(f, "snaps", " jumps"), "blue"))
        elif kind == "NBSMOOTH" and f.get("role") == "obs":
            rows.append(row(t, "MOTION", value(f, "frames", " frames"), value(f, "snaps", " snaps"), "blue"))
    return dict(rows=rows[-5:], **stat)


# lying-client runs with no real hit behind the claim; lie-head does hit the body
FALSE_HITS = ("lie-body", "lie-high", "lie-wall")


def verdict(f, aim):
    res = f.get("res")
    if f.get("new") == "0":
        return "REFIRE", "No report", "warn"
    accepted = res in ("HIT", "FIX", "TOL", "GHOST")
    if aim in FALSE_HITS:
        # the client claims a hit it did not have: here a refusal is the right answer
        if accepted:
            return "FALSE HIT", "Accepted", "bad"
        return "REFUSED", "False claim", "ok"
    if aim == "lie-head" and accepted and f.get("head") == "1":
        return "FALSE HS", "Accepted", "bad"
    if res == "UNREG" and f.get("bel") == "1":
        return "UNREG", "Hit rejected", "bad"
    if res == "GHOST":
        return "GHOST", "Extra hit", "bad"
    if (
        f.get("belh") == "1"
        and f.get("head") == "0"
        and res in ("HIT", "FIX", "TOL")
        and aim in ("head", "lift-head")
    ):
        return "HS LOST", "Body only", "warn"
    if res in ("HIT", "FIX", "TOL"):
        return (
            "HEAD" if f.get("head") == "1" else "BODY",
            {"HIT": "Registered", "FIX": "Time fix", "TOL": "Tolerance"}[res],
            "ok",
        )
    if res == "REV":
        return "MISS", "Hit revoked", "plain"
    return "MISS", "No hit", "plain"


def server_view(lines, aim):
    rows, stat = [], {}
    records = list(events(lines))
    # A TRUNET verdict and an NBHIT may be two records of the same event.
    # Do not infer a lost shot by subtracting a delayed client counter.
    native = any(kind == "TRUNET shot" for kind, _, _ in records)
    hit_times = {t for kind, _, t in records if kind == "NBHIT"}
    for kind, f, t in records:
        if kind == "NBSTAT":
            stat = {
                "tick": value(f, "tick"),
                "hits": value(f, "hits"),
                "shots": value(f, "shots"),
                "heads": value(f, "head"),
                "ping": value(f, "ping"),
            }
            if aim in ("move", "duel", "duel-wall", "move-lift", "move-pad"):
                rows.append(row(t, "SAMPLE", value(f, "tick", " Hz"), value(f, "ping", " ms")))
        elif kind == "TRUNET shot":
            tag, detail, tone = verdict(f, aim)
            rows.append(
                row(t, tag, detail, value(f, "ping", " ms") + "  /  " + value(f, "dist", " uu"), tone)
            )
        elif not native and kind in ("NBHIT", "NBDMG"):
            if kind == "NBDMG" and (
                not number(f.get("dmg")) or t in hit_times or f.get("who") != "t" or f.get("by") != "1"
            ):
                continue
            tag, tone = ("HEAD" if f.get("head") == "1" else "HIT"), "ok"
            if aim in ("miss", "lift-miss"):
                tag, tone = "GHOST", "bad"
            elif aim in FALSE_HITS:
                tag, tone = "FALSE HIT", "bad"
            elif aim == "lie-head" and f.get("head") == "1":
                tag, tone = "FALSE HS", "bad"
            elif aim in ("head", "lift-head") and kind == "NBHIT" and f.get("head") == "0":
                tag, tone = "HS LOST", "warn"
            rows.append(row(t, tag, value(f, "dmg", " dmg"), value(f, "dist", " uu"), tone))
        elif not native and kind == "NBSSHOT" and t not in hit_times:
            rows.append(row(t, "FIRE", "#" + value(f, "n"), "Server shot"))
    totals = {"UNREG": 0, "GHOST": 0, "HS LOST": 0}
    for _, tag, *_ in rows:
        if tag in totals:
            totals[tag] += 1
    return dict(rows=rows[-5:], totals=totals, **stat)


def other_benches(statuses, selected, running, now):
    """Expose the current scenario only. Never copy a peer's raw run or logs."""
    peers = []
    for instance in range(1, 5):
        if instance == selected:
            continue
        up = instance in running
        entry = {"instance": instance, "state": "active" if up else "idle"}
        peers.append(entry)
        data = statuses.get(instance)
        if data and data.get("no_feed"):
            entry["state"] = "idle"
            continue
        if not data or data.get("state") != "running":
            continue
        runs = data.get("runs") or []
        for i, run in enumerate(runs, 1):
            if run.get("state") != "running":
                continue
            start = stamp(run)
            duration = number(run.get("secs")) or 0
            if not start or now < start or now - start > (duration or 3600) + 180:
                break
            info = describe(run, i)
            entry.update(
                state="running" if up else "starting",
                name=info["name"],
                aim=info["aim"],
                weapon=info["weapon"],
                index=i,
                total=len(runs),
            )
            break
    return peers


def snapshot(data, instance, running, now, client, server):
    out = {
        "schema": 1,
        "instance": instance,
        "state": "idle",
        "total": 0,
        "done": 0,
        "failed": 0,
        "queue": [],
        "client": {"rows": []},
        "server": {"rows": []},
        "sent": now,
    }
    if not data or data.get("no_feed") or data.get("bench_instance") != instance:
        return out
    runs = data.get("runs") or []
    active = data.get("state") == "running"
    finished = [r for r in runs if r.get("state") == "done"]
    out.update(total=len(runs), done=len(finished), failed=sum(r.get("state") == "failed" for r in runs))
    out["results"] = []
    for i, run in reversed(list(enumerate(runs, 1))):
        if run.get("state") in ("failed", "done"):
            result = run.get("result") or {}
            issue = run["state"] == "failed" or any(number(result.get(k)) for k in RATES)
            out["results"].append(
                {
                    "index": i,
                    "name": title(run),
                    "aim": AIMS.get(run.get("aim"), "Scenario"),
                    "summary": "Failed" if run["state"] == "failed" else summary(run),
                    "issue": issue,
                }
            )
            if len(out["results"]) == 5:
                break
    if finished:
        out["last"] = title(finished[-1]) + "  /  " + summary(finished[-1])
    if not active:
        out["state"] = "complete" if data.get("state") == "done" else "stopped"
        return out
    out["queue"] = [describe(r, i) for i, r in enumerate(runs, 1) if r.get("state") in ("queued", "pending")][
        :4
    ]
    out["state"] = "between"
    for i, run in enumerate(runs, 1):
        if run.get("state") != "running":
            continue
        start = stamp(run)
        current = describe(run, i)
        elapsed = max(0, now - start) if start else 0
        out.update(current=current, elapsed=elapsed, state="running" if running else "starting")
        if not running and elapsed > current["secs"] + 90:
            out["state"] = "stalled"
        if running and start:
            out["client"] = client_view(client(start))
            samples = [(at, line) for at, line in server if at >= start]
            out["server"] = server_view((line for _, line in samples), run.get("aim", ""))
            if (run.get("weapon") or "lg") != "lg":
                # NBSTAT counts Lightning Gun hits only. The overlay shows the shots instead.
                out["server"].pop("hits", None)
            if samples:
                out["server"]["age"] = max(0, now - samples[-1][0])
                # Keep the alert visible for six seconds even on rapid-fire runs.
                recent = [(at, line) for at, line in samples if 0 <= now - at < 6]
                if recent:
                    native = any("TRUNET shot " in line for _, line in samples)
                    for at, line in reversed(recent):
                        if native and "TRUNET shot " not in line:
                            continue
                        rows = server_view([line], run.get("aim", ""))["rows"]
                        if not rows:
                            continue
                        tone = rows[-1][-1]
                        if tone == "bad" or (tone == "warn" and "alert" not in out):
                            out["alert"] = {"row": rows[-1], "life": 1 - (now - at) / 6}
                            if tone == "bad":
                                break
        break
    return out

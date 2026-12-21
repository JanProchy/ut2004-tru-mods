#!/usr/bin/env python3
"""TRU NetBench • transparent 1080p broadcast graphics, independent of the spectator and encoder."""

import argparse
import json
import math
import os
import sys
import threading
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().with_name("assets")
SIZE = 1920, 1080
WHITE = "#f4f1ea"
DIM = "#a8b1c3"
MUTED = "#8895ad"
RED = "#ff504f"
BLUE = "#6db9ff"
GREEN = "#52dfb3"
GOLD = "#ffca62"
HAIR = "#343a48"
INK = "#0c0f17"
TONES = {"blue": BLUE, "plain": DIM, "ok": GREEN, "bad": "#ff6965", "warn": GOLD}
FONT = ("ChakraPetch-SemiBold.ttf", "JetBrainsMono-SemiBold.ttf")
FPS = 4
RESULTS_URL = "therealunreal.net/netcode"
MOTION_TESTS = {"Movement": "Observer tracking", "Position snaps": "Both moving", "Wall dodges": "Both players move"}


@lru_cache(maxsize=60)
def font(size, mono=False):
    return ImageFont.truetype(str(ASSETS / FONT[mono]), size, layout_engine=ImageFont.Layout.BASIC)


def clock(seconds):
    m, s = divmod(int(max(0, seconds)), 60)
    return f"{m:02}:{s:02}"


def event_time(seconds):
    m, s = divmod(int(seconds * 10 + 0.5), 600)
    return f"{m:02}:{s // 10:02}.{s % 10}"


def cut(x, y, w, h, k=13):
    return [(x + k, y), (x + w, y), (x + w, y + h - k), (x + w - k, y + h), (x, y + h), (x, y + k)]


def tint(hexcolor, alpha):
    return (*bytes.fromhex(hexcolor[1:]), alpha)


def rail(d, x, y, w, h, color):
    d.polygon([(x + 5, y), (x + w, y), (x + w - 5, y + h), (x, y + h)], color)


def text(d, x, y, label, size, color=WHITE, mono=False, right=False, width=None, tracking=0):
    label = str(label)
    face = font(size, mono)
    if width:
        while size > 15 and face.getlength(label) + tracking * (len(label) - 1) > width:
            size -= 1
            face = font(size, mono)
        if face.getlength(label) > width:
            while label and face.getlength(label + "...") > width:
                label = label[:-1]
            label += "..."
    if right:
        x -= round(face.getlength(label) + tracking * (len(label) - 1))
    if tracking:
        for c in label:
            d.text((x, y), c, color, font=face, anchor="lm")
            x += face.getlength(c) + tracking
    else:
        d.text((x, y), label, color, font=face, anchor="lm")


def icon(d, x, y, kind, color):
    """Small line icons on a 24 px grid."""

    def line(*points):
        d.line([(x + i, y + j) for i, j in points], color, 2, joint="curve")

    if kind == "client":
        d.rounded_rectangle((x, y + 1, x + 25, y + 17), 3, outline=color, width=2)
        line((12, 17), (12, 22))
        line((6, 22), (19, 22))
        line((5, 6), (8, 9), (5, 12))
        line((11, 12), (17, 12))
    elif kind == "server":
        for top in (y + 1, y + 13):
            d.rounded_rectangle((x, top, x + 25, top + 9), 2, outline=color, width=2)
            d.rectangle((x + 4, top + 3, x + 6, top + 5), color)
    elif kind == "schedule":
        for i in (3, 11, 19):
            d.rectangle((x, y + i - 1, x + 3, y + i + 2), color)
            line((7, i), (23, i))
    elif kind == "alert":
        line((0, 21), (12, 0), (24, 21), (0, 21))
        line((12, 8), (12, 13))
        line((12, 16), (12, 18))


def panel(d, x, y, w, h, color):
    d.polygon(cut(x, y, w, h), (10, 13, 21, 252), outline="#434957")
    d.polygon(
        [(x + 1, y + 13), (x + 13, y + 1), (x + w - 1, y + 1), (x + w - 1, y + 54), (x + 1, y + 54)],
        "#141924",
    )
    d.line((x + 1, y + 54, x + w - 1, y + 54), HAIR)
    d.line([(x, y + 37), (x, y + 13), (x + 13, y), (x + 142, y)], color, 3)
    for k in range(3):
        rail(d, x + w - 43 + k * 11, y + 2, 10, 7, color if k == 2 else "#474f5e")


@lru_cache(maxsize=1)
def base():
    im = Image.new("RGBA", SIZE)
    d = ImageDraw.Draw(im)
    # Edge scrims keep the playfield clear, even on bright maps.
    for i in range(190):
        alpha = int(145 * (1 - i / 190) ** 2)
        d.line((0, i, 1919, i), (2, 4, 9, alpha))
    for i in range(315):
        d.line((0, 1079 - i, 1919, 1079 - i), (3, 6, 12, int(255 * min(1, (315 - i) / 246) ** 1.2)))
    d.polygon(
        [(32, 46), (54, 24), (1888, 24), (1888, 103), (1865, 126), (32, 126)],
        (10, 13, 21, 252),
        outline="#4a4b55",
    )
    d.polygon([(33, 47), (55, 25), (418, 25), (372, 125), (33, 125)], "#21141c")
    for x in range(88, 417, 10):
        d.line((x, 25, x - 45, 125), "#301a22", 2)
    d.line([(33, 86), (33, 46), (55, 24), (412, 24)], RED, 3)
    d.line([(33, 126), (372, 126), (417, 25)], "#bc343b", 3)
    for x in (428, 438):
        d.line((x, 25, x - 45, 125), "#58252c", 2)
    emblem = Image.open(ASSETS / "tru-emblem-256.png").convert("RGBA")
    im.alpha_composite(emblem.resize((125, 125), Image.Resampling.LANCZOS), (40, 11))
    text(d, 169, 55, "THE REAL UNREAL", 15, "#ff7b76", tracking=3)
    text(d, 166, 89, "NETBENCH", 39, WHITE, tracking=1)
    for x in (799, 1208, 1632):
        d.line((x, 44, x, 106), HAIR, 2)
    for x, w, name, kind, col in (
        (32, 676, "CLIENT LOG", "client", BLUE),
        (722, 676, "SERVER LOG", "server", RED),
        (1412, 476, "SCHEDULE", "schedule", GOLD),
    ):
        panel(d, x, 821, w, 233, col)
        icon(d, x + 21, 837, kind, col)
        text(d, x + 60, 849, name, 23, WHITE, tracking=1)
        if kind != "schedule":
            for j in range(4):
                d.line((x + 20, 916 + 32 * j, x + w - 20, 916 + 32 * j), "#222834")
    return im


def header(d, view, now):
    state = view["state"]
    run = view.get("current", {})
    n = run.get("index", view.get("done", 0))
    total = view.get("total", 0)
    label, color = {
        "running": ("RUNNING", RED),
        "between": ("NEXT RUN", GOLD),
        "starting": ("STARTING", GOLD),
        "idle": ("STANDBY", DIM),
        "stalled": ("DELAYED", GOLD),
        "complete": ("FINAL", GREEN),
        "offline": ("NO FEED", GOLD),
        "stopped": ("STOPPED", GOLD),
    }[state]
    text(d, 453, 59, run.get("name", "NetBench"), 34, width=315)
    sub = run.get("weapon", "Benchmark suite")
    if run:
        sub = (MOTION_TESTS.get(run["aim"]) or sub) + (
            "  /  Moving shooter" if run["moving"] and run["aim"] not in MOTION_TESTS else ""
        )
    text(d, 454, 96, sub, 20, DIM, width=320)
    text(
        d,
        830,
        59,
        run.get("aim", "Awaiting telemetry" if state == "offline" else "Session summary"),
        28,
        width=350,
    )
    net = run.get("link", RESULTS_URL)
    if run.get("inbound"):
        net = "In: " + run["inbound"]
    text(d, 831, 96, net, 19, BLUE, True, width=350)
    text(
        d,
        1239,
        54,
        ((f"RUN  {n:02} / {total:02}" if run else f"{n:02} / {total:02} DONE") if total else "SESSION"),
        18,
        WHITE,
        True,
        width=180,
    )
    secs = run.get("secs", 0)
    elapsed = view.get("elapsed", 0)
    if secs:
        remaining = clock(elapsed) + " / " + clock(secs) if elapsed < secs else "FINALIZING"
    else:
        remaining = f"{view.get('failed', 0)} failed" if total else "–"
    text(d, 1601, 54, remaining, 18, DIM, True, True, width=190)
    fraction = min(1, elapsed / secs) if secs else view.get("done", 0) / max(1, total)
    d.rectangle((1240, 82, 1600, 94), "#303543")
    if fraction:
        d.rectangle((1240, 82, 1240 + int(360 * fraction), 94), RED if secs else GREEN)
    for j in range(1, 20):
        d.line((1240 + j * 18, 82, 1240 + j * 18, 94), INK, 3)
    d.ellipse((1667, 51, 1679, 63), color)
    if state == "running":
        radius = int(10 + 2 * math.sin(now * math.pi))
        d.ellipse((1673 - radius, 57 - radius, 1673 + radius, 57 + radius), outline="#933237", width=2)
    text(d, 1695, 57, label, 20, color, tracking=2)
    text(
        d,
        1667,
        96,
        "BENCH  " + (f"{view['instance']:02}" if view.get("instance") else "--"),
        19,
        DIM,
        True,
        tracking=2,
    )


def other_benches(d, peers):
    if not peers:
        return
    active = [p for p in peers if p["state"] != "idle"]
    idle = [f"{p['instance']:02}" for p in peers if p["state"] == "idle"]
    x, y, w = 1412, 144, 476
    h = below_benches(peers) - y - 12
    d.polygon(cut(x, y, w, h), (10, 13, 21, 238), outline="#424857")
    d.line([(x, y + 28), (x, y + 13), (x + 13, y), (x + 115, y)], BLUE, 2)
    for k in range(3):
        rail(d, x + 20 + k * 9, y + 16, 9, 11, BLUE if k < len(active) else "#485162")
    text(d, x + 59, y + 22, "OTHER BENCHES", 18, WHITE, tracking=1)
    if idle:
        text(d, x + w - 20, y + 22, "IDLE  " + " / ".join(idle), 16, DIM, True, True)
    for i, p in enumerate(active):
        top = y + 43 + i * 69
        d.line((x + 14, top, x + w - 14, top), HAIR)
        starting = p["state"] == "starting"
        tone = GOLD if starting else GREEN
        d.polygon(cut(x + 17, top + 13, 51, 42, 7), ("#302716" if starting else "#122a29"), outline=tone)
        text(d, x + 28, top + 34, f"{p['instance']:02}", 23, tone, True)
        if "index" not in p:
            text(d, x + 86, top + 34, "Active  /  awaiting test data", 20, DIM)
            continue
        text(d, x + 85, top + 21, p["name"], 23, WHITE, width=222)
        detail = p["aim"] + "   /   " + (MOTION_TESTS.get(p["aim"]) or p["weapon"])
        text(d, x + 86, top + 47, detail, 18, DIM, width=270)
        text(d, x + w - 20, top + 21, f"{p['index']:02} / {p['total']:02}", 17, tone, True, True, width=127)
        text(d, x + w - 20, top + 47, "STARTING" if starting else "RUNNING", 15, tone, True, True)


def below_benches(peers):
    return 144 + (43 + 69 * sum(p["state"] != "idle" for p in peers) + 12 if peers else 0)


def log_panel(d, x, data, client, active):
    if client:
        metrics = (("PING", data.get("ping", "–"), "ms"), ("FPS", data.get("fps", "–"), ""))
    else:
        count = ("SHOTS", data["shots"]) if "hits" not in data and "shots" in data else ("HITS", data.get("hits", "–"))
        metrics = (("TICK", data.get("tick", "–"), "Hz"), (*count, ""))
    for offset, (name, val, unit) in zip((339, 515), metrics):
        text(d, x + offset, 849, name, 14, DIM, True)
        text(
            d,
            x + offset + 51,
            849,
            str(val) + (" " + unit if unit else ""),
            17,
            WHITE,
            True,
            width=116 if offset == 339 else 87,
        )
    if client:
        text(d, x + 207, 849, "BUFFERED", 13, BLUE, True)
    elif data.get("age", 0) > 12:
        text(d, x + 211, 849, "DELAYED", 13, GOLD, True)
    if not data["rows"]:
        text(
            d,
            x + 25,
            931,
            "Waiting for " + ("client samples" if client else "server events") if active else "No active run",
            23,
            DIM,
        )
        text(
            d,
            x + 25,
            967,
            "Client output arrives in batches" if client else "Only confirmed results trigger alerts",
            17,
            MUTED,
        )
    rows = data["rows"][-5:]
    first_row = 0
    if not client and active and data.get("totals"):
        for i, label in enumerate(("UNREG", "GHOST", "HS LOST")):
            count = data["totals"][label]
            color = GOLD if label == "HS LOST" else TONES["bad"]
            text(d, x + 21 + i * 218, 900, f"{label} {count}", 21, color if count else DIM, True, width=198)
        rows = rows[-4:]
        first_row = 1
    for i, (t, tag, detail, extra, tone) in enumerate(rows, first_row):
        y = 900 + i * 32
        color = TONES[tone]
        if tone in ("bad", "warn"):
            d.rectangle((x + 2, y - 15, x + 674, y + 15), "#421a24" if tone == "bad" else "#392b1b")
            d.rectangle((x + 2, y - 15, x + 5, y + 15), color)
        text(d, x + 21, y, event_time(t), 18, DIM, True, width=100)
        d.rectangle((x + 126, y - 3, x + 132, y + 3), color)
        text(d, x + 146, y, tag, 18, color, True, width=109)
        text(d, x + 262, y, detail, 18, WHITE, True, width=147)
        text(d, x + 654, y, extra, 18, DIM, True, True, width=242)


def schedule(d, view):
    x = 1412
    total = view.get("total", 0)
    done = view.get("done", 0)
    failed = view.get("failed", 0)
    text(d, 1864, 849, f"{done}/{total} DONE" if total else "STANDBY", 16, DIM, True, True)
    items = ([view["current"]] if "current" in view else []) + view.get("queue", [])
    for i, r in enumerate(items[:4]):
        y = 899 + i * 31
        current = i == 0 and "current" in view
        col = GOLD if current else DIM
        if current:
            d.polygon([(1435, y - 7), (1435, y + 7), (1446, y)], GOLD)
        text(d, 1484, y, f"{r['index']:02}", 17, col, True, True, width=36)
        text(d, 1500, y, r["name"], 18, WHITE if current else DIM, width=154)
        text(d, 1666, y, r["aim"], 17, col, width=117)
        link = r["inbound"] or r["link"]
        short = (
            "Clean"
            if link == "Clean link"
            else link.split(" ±")[0].split(" ms")[0] + " ms"
            if "ms" in link
            else "Custom"
        )
        text(d, 1865, y, short, 16, col, True, True, width=81)
    if not items:
        text(
            d, x + 23, 925, "Set complete" if view["state"] == "complete" else "No scheduled runs", 24, WHITE
        )
        text(
            d,
            x + 23,
            960,
            f"{done} completed  /  {failed} failed" if total else "Waiting for the benchmark queue",
            17,
            DIM,
        )
    d.line((1433, 1014, 1865, 1014), HAIR)
    if failed:
        text(d, 1434, 1034, f"{failed} FAILED", 15, RED, True)
    else:
        text(d, 1434, 1034, "LAST", 15, MUTED, True)
    text(d, 1864, 1034, view.get("last") or "No result yet", 16, WHITE, True, True, width=330)


def alert(d, title, message, color, life):
    x, y = 722, 734
    d.polygon(cut(x, y, 676, 70, 12), "#36141d" if color == RED else "#2b2116", outline=color)
    d.polygon([(x + 12, y), (x + 187, y), (x + 160, y + 70), (x, y + 70), (x, y + 12)], color)
    icon(d, x + 18, y + 22, "alert", INK)
    text(d, x + 52, y + 35, title, 23, INK, width=108)
    text(d, x + 199, y + 35, message, 20, WHITE, width=455)
    d.line((x + 1, y + 69, x + int(660 * life), y + 69), color, 3)


def results_link(d):
    """Where the results are, readable at first sight."""
    x, y, w, h = 32, 144, 452, 74
    d.polygon(cut(x, y, w, h), (10, 13, 21, 244), outline="#7b3036")
    d.polygon([(x + 13, y), (x + 20, y), (x + 20, y + h), (x, y + h), (x, y + 13)], RED)
    text(d, x + 39, y + 21, "ALL RESULTS AND COMPARISONS", 16, "#ff7b76", tracking=1)
    text(d, x + 39, y + 50, RESULTS_URL, 31, WHITE, width=w - 58)


def measured(value, unit, best):
    sign = "+" if best == "zero" and value > 0 else ""
    digits = 0 if abs(value) >= 100 or unit == " ms" else 1
    return f"{sign}{value:.{digits}f}{unit}"


def comparison(d, chart, y):
    """The running test's metric for every netcode measured under the same conditions, the current one highlighted."""
    x, w, rows = 1412, 476, chart["rows"]
    step = min(26, (806 - y - 72) // len(rows))
    h = 72 + step * len(rows)
    d.polygon(cut(x, y, w, h), (10, 13, 21, 238), outline="#424857")
    d.line([(x, y + 28), (x, y + 13), (x + 13, y), (x + 115, y)], RED, 2)
    text(d, x + 20, y + 23, chart["title"].upper(), 18, WHITE, width=275, tracking=1)
    hint = {"low": "LOWER IS BETTER", "high": "HIGHER IS BETTER", "zero": "0 IS BEST"}[chart["best"]]
    text(d, x + w - 20, y + 23, hint, 14, DIM, True, True)
    others = any(r["v"] is not None and not r.get("current") for r in rows)
    text(d, x + 20, y + 47, "Same weapon, link, map and bench build" if others
         else "No other netcode measured in this test yet", 15, MUTED)
    left, span = x + 217, 151
    text(d, x + w - 20, y + 47, "n = runs", 15, BLUE, True, True)
    top = max([abs(v) for r in rows for v in (r["v"], r.get("lo"), r.get("hi")) if v is not None] + [1e-9])
    top = min(top, 1.6 * max([abs(r["v"]) for r in rows if r["v"] is not None] + [top / 1.6]))
    scale = lambda v: left + round(span * min(1, abs(v) / top))
    d.line((left - 1, y + 62, left - 1, y + h - 10), "#485162")
    for i, r in enumerate(rows):
        mid = y + 64 + step * i + step // 2
        current = r.get("current")
        if current:
            d.rectangle((x + 2, mid - step // 2, x + w - 2, mid + step // 2 - 1), "#3a1a22")
            d.rectangle((x + 2, mid - step // 2, x + 6, mid + step // 2 - 1), RED)
        text(d, x + 20, mid, r["name"], 17, WHITE if current else DIM, width=154)
        if "runs" in r:
            text(d, left - 10, mid, f"n={r['runs']}", 15, BLUE, True, True)
        if r["v"] is None:
            text(d, left + 10, mid, "MEASURING NOW", 15, "#ff7b76", True)
            continue
        d.rectangle((left, mid - 5, max(left + 2, scale(r["v"])), mid + 5), RED if current else "#51688c")
        if r.get("lo") is not None and r["lo"] * r["hi"] >= 0:
            a, b = sorted((scale(r["lo"]), scale(r["hi"])))
            d.line((a, mid, b, mid), "#dfe5f0")
            for edge in (a, b):
                d.line((edge, mid - 3, edge, mid + 3), "#dfe5f0")
        text(d, x + w - 16, mid, measured(r["v"], chart["unit"], chart["best"]), 16, WHITE if current else DIM, True, True, width=88)


OFFLINE = {"schema": 1, "state": "offline", "client": {"rows": []}, "server": {"rows": []}}


def render(view, now):
    if view["state"] not in ("running", "offline"):
        return intermission(view, now)
    im = base().copy()
    d = ImageDraw.Draw(im)
    header(d, view, now)
    other_benches(d, view.get("peers"))
    results_link(d)
    active = view["state"] == "running"
    if active and view.get("chart"):
        comparison(d, view["chart"], below_benches(view.get("peers")))
    log_panel(d, 32, view["client"], True, active)
    log_panel(d, 722, view["server"], False, active)
    schedule(d, view)
    issue = view.get("alert")
    if view["state"] == "offline":
        alert(d, "OFFLINE", "Telemetry unavailable  /  reconnecting", GOLD, 1)
    elif active and view["server"].get("age", view["elapsed"]) > 20:
        alert(d, "STALE", "No recent server samples", GOLD, 1)
    elif issue:
        t, tag, detail, extra, tone = issue["row"]
        alert(
            d,
            tag,
            event_time(t) + "   /   " + detail + "   /   " + extra.split("  /  ")[0],
            RED if tone == "bad" else GOLD,
            issue["life"],
        )
    return im


@lru_cache(maxsize=1)
def backdrop():
    """A full-bleed intermission plate, behind the score and schedule."""
    im = Image.new("RGBA", SIZE, INK)
    d = ImageDraw.Draw(im)
    for x in range(1920):
        k = abs(x - 960) / 960
        d.line((x, 0, x, 1080), (int(11 + 26 * k**2), int(14 + 3 * k), int(22 + 7 * k)))
    for i in range(-480, 2500, 16):
        d.line((i, 0, i - 475, 1080), "#24212a" if i % 80 == 0 else "#191b24")
    for x, y, dx in [(0, 0, 1), (1920, 1080, -1)]:
        for j, c in [(230, "#3e202b"), (255, "#61262f"), (262, "#ae3540")]:
            d.line((x + j * dx, y, x, y + int(j * 2.25) * dx), c, 3)
    logo = Image.open(ASSETS / "tru-emblem-256.png").convert("RGBA")
    im.alpha_composite(logo.resize((206, 206), Image.Resampling.LANCZOS), (857, 161))
    return im


def intermission(view, now):
    im = backdrop().copy()
    im.alpha_composite(base().crop((0, 0, 1920, 156)))
    d = ImageDraw.Draw(im)
    header(d, view, now)
    other_benches(d, view.get("peers"))
    state = view["state"]
    titles = {
        "starting": "BENCH WARMUP",
        "between": "UP NEXT",
        "complete": "SET COMPLETE",
        "idle": "BENCH STANDBY",
        "stopped": "SESSION STOPPED",
        "stalled": "SERVER DELAY",
    }
    title = titles[state]

    def centre(y, label, size, col, spacing=0):
        while size > 16 and font(size).getlength(label) + spacing * (len(label) - 1) > 1660:
            size -= 1
        x = 960 - (font(size).getlength(label) + spacing * (len(label) - 1)) / 2
        text(d, int(x), y, label, size, col, tracking=spacing)

    centre(404, title, 56, WHITE, 4)
    upcoming = view.get("queue", [])
    current = view.get("current")
    if current or upcoming:
        r = current or upcoming[0]
        centre(475, r["name"] + "   /   " + r["aim"] + "   /   " + r["link"], 26, BLUE)
    else:
        centre(475, "THE REAL UNREAL    /    NETCODE BENCHMARK", 21, RED, 3)
    for x, kind, heading, col in [
        (288, "schedule", "RUN ORDER", GOLD),
        (974, "server", "LATEST RESULTS", RED),
    ]:
        panel(d, x, 551, 658, 329, col)
        icon(d, x + 24, 566, kind, col)
        text(d, x + 65, 579, heading, 23, tracking=1)
    runs = ([current] if current else []) + upcoming
    results = view.get("results", [])
    for i, r in enumerate(runs[:5]):
        y = 638 + 51 * i
        text(d, 314, y, f"{r['index']:02}", 19, GOLD, True)
        text(d, 375, y, r["name"], 21, width=170)
        text(d, 557, y, r["aim"], 19, DIM, width=136)
        text(d, 919, y, r["link"], 16, BLUE, True, True, width=216)
    if not runs:
        text(d, 317, 662, f"{view.get('done', 0)} of {view.get('total', 0)} runs completed", 29)
        text(d, 317, 724, f"{view.get('failed', 0)} failed", 20, GOLD if view.get("failed") else DIM, True)
        text(d, 317, 824, "Waiting for a new set", 21, DIM)
    for i, r in enumerate(results[:5]):
        y = 638 + 51 * i
        text(d, 1000, y, f"{r['index']:02}", 19, MUTED, True)
        text(d, 1057, y, r["name"], 20, width=164)
        text(d, 1230, y, r["aim"], 18, DIM, width=130)
        text(d, 1604, y, r["summary"], 18, RED if r.get("issue") else WHITE, True, True, width=226)
    if not results:
        text(d, 1004, 664, "No finished runs yet", 23, DIM)
    centre(936, "ALL RESULTS AND COMPARISONS", 19, "#ff7b76", 4)
    centre(982, RESULTS_URL, 44, WHITE, 1)
    return im


class Feed:
    """The HTTP poll never blocks the video clock. Discard stale frames on loss."""

    def __init__(self, url):
        self.url = url
        self.latest = None

    def poll(self):
        while True:
            try:
                with urllib.request.urlopen(self.url, timeout=2) as response:
                    snapshot = json.loads(response.read(65536))
                if snapshot.get("schema") == 1 and abs(time.time() - snapshot["sent"]) < 10:
                    self.latest = (time.monotonic(), snapshot)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                pass
            time.sleep(1)

    def view(self, now):
        latest = self.latest
        if not latest or now - latest[0] > 5:
            return OFFLINE
        received, data = latest
        view = data.copy()
        delta = now - received
        if "elapsed" in view:
            view["elapsed"] += delta
        if "alert" in view:
            life = view["alert"]["life"] - delta / 6
            view["alert"] = {**view["alert"], "life": life} if life > 0 else None
        return view


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stream", action="store_true", help="Repeat graphics at the capture rate, paced by FFmpeg"
    )
    parser.add_argument("--feed", default=os.environ.get("FEED", "http://192.168.0.117:8790"))
    parser.add_argument(
        "--snapshot", type=Path, help="Render a saved public JSON snapshot instead of polling"
    )
    parser.add_argument("--png", type=Path, help="Write a single transparent PNG")
    opts = parser.parse_args()
    source = Feed(opts.feed.rstrip("/") + "/overlay.json")
    frozen = json.loads(opts.snapshot.read_text()) if opts.snapshot else None
    if frozen is None:
        threading.Thread(target=source.poll, daemon=True).start()
        for _ in range(50):
            if source.latest:
                break
            time.sleep(0.05)
    next_frame = time.monotonic()
    raw = None
    while True:
        now = time.monotonic()
        if opts.stream and raw is not None and now < next_frame:
            sys.stdout.buffer.write(raw)
            continue
        try:
            frame = render(frozen or source.view(now), now)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
            if frozen:
                raise
            frame = render(OFFLINE, now)
        if opts.png:
            frame.save(opts.png)
            return
        raw = frame.tobytes()
        sys.stdout.buffer.write(raw)
        sys.stdout.buffer.flush()
        next_frame = max(next_frame + 1 / FPS, time.monotonic())
        if not opts.stream:
            time.sleep(max(0, next_frame - time.monotonic()))


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        os._exit(0)

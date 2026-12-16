#!/usr/bin/env python3
"""UTDV stream: keeps the spectator client on the bench instance the feed describes.

The bench restarts its server for every run, which drops the spectator. The client's own log is flushed too
late to notice that, so this follows the runner's feed instead: when a new run starts it restarts the
client, then closes the TAM login menu and switches the view to a player. Runs as user ut.
"""
import os, subprocess, time, urllib.request

BASE = "/mnt/data/stream"
FEED = os.environ.get("FEED", "http://192.168.0.117:8790")
X = {**os.environ, "DISPLAY": ":1"}
BOOT = 14  # seconds from a new run's start to a joinable server with both bench players in


def run_id():
    try:
        h = urllib.request.urlopen(f"{FEED}/header.txt", timeout=3).read().decode()
    except OSError:
        return None
    lines = h.splitlines()
    if len(lines) < 2 or "run " not in lines[0]:
        return None  # idle or between runs
    return lines[0].split("|")[-1].strip() + " " + lines[1].split("|")[0].strip()


def xdo(*a):
    subprocess.run(["xdotool", *a], env=X, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def grab(w, h, x, y):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "x11grab", "-video_size", f"{w}x{h}", "-i", f":1+{x},{y}",
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], env=X, capture_output=True)
    return r.stdout


def menu_open():
    """A UT/TAM menu fills the centre with its blue panel."""
    d = grab(400, 200, 760, 440)
    n = len(d) // 3
    blue = sum(1 for i in range(0, len(d) - 2, 3) if d[i + 2] > 60 and d[i + 2] > d[i] + 40)
    return n > 0 and blue > 0.6 * n


def viewed():
    """Whom the spectator views, from the name UT shows right of centre after a view change:
    'bench' (shooter, blue team), 'target' (red team) or None."""
    d, blue, red = grab(420, 110, 1500, 690), 0, 0
    for i in range(0, len(d) - 2, 3):
        R, G, B = d[i], d[i + 1], d[i + 2]
        if B > 180 and R < 120 and B - R > 100:
            blue += 1
        elif R > 180 and G < 110 and B < 110:
            red += 1
    if blue > 200 and blue > 2 * red:
        return "bench"
    if red > 200 and red > 2 * blue:
        return "target"
    return None


def click():
    xdo("mousemove", "960", "540")
    xdo("mousedown", "1")
    time.sleep(0.2)
    xdo("mouseup", "1")


def settle(rid):
    """Close the TAM login menu, then Fire until the view is on the shooter, then first person
    (Insert = BehindView 0 in StreamUser.ini): the shooter.s own view, aim, beam and target."""
    end = time.time() + 120
    while time.time() < end:
        if run_id() != rid:
            print(time.strftime("%H:%M:%S"), "run changed while looking for the shooter", flush=True)
            return
        if menu_open():
            xdo("key", "Escape")
            time.sleep(1.5)
            continue
        click()
        time.sleep(1.2)
        v = viewed()
        if v == "bench":
            xdo("key", "Insert")
            print(time.strftime("%H:%M:%S"), "viewing the shooter", flush=True)
            return
        time.sleep(2 if v == "target" else 4)
    print(time.strftime("%H:%M:%S"), "could not find the shooter", flush=True)


class Client:
    p = None

    def stop(self):
        if self.p and self.p.poll() is None:
            os.killpg(self.p.pid, 15)
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(self.p.pid, 9)
        subprocess.run(["pkill", "-u", "ut", "-f", "ut2004-bin .*SpectatorOnly"], stderr=subprocess.DEVNULL)
        self.p = None

    def start(self, rid):
        self.stop()
        self.p = subprocess.Popen([f"{BASE}/client.sh"], stdout=open(f"{BASE}/client.out", "w"),
                                  stderr=subprocess.STDOUT, start_new_session=True)
        time.sleep(20)  # map load and the TAM login menu
        settle(rid)


c, cur = Client(), None
while True:
    rid = run_id()
    if rid and rid != cur:
        cur = rid
        time.sleep(BOOT)
        print(time.strftime("%H:%M:%S"), "run:", rid, flush=True)
        c.start(rid)
    elif rid and c.p and c.p.poll() is not None:
        print(time.strftime("%H:%M:%S"), "client exited, restarting", flush=True)
        c.start(rid)
    time.sleep(3)

#!/usr/bin/env python3
"""UTDV stream: keeps the spectator client running and healthy. Runs as user ut.

The client's console (TRUNetBenchStreamCam.StreamConsole) reconnects to the bench instance by itself when the bench
server restarts between runs, closes menus and keeps the view on the shooter. It logs a heartbeat line every few
seconds to StreamBeat.log (FileLog, flushed at once; the UT log itself is written in 4 KB blocks). This supervisor
watches that heartbeat and the runner feed's /control.json (set in ut-admin: the bench instance, the camera), and
restarts the client when:
  - the feed moved to another bench instance (the client is started on that instance's address),
It sends the camera key (F9 director, F10 shooter, F11 target) every few seconds and reports the client's state and
ffmpeg's output rate to the feed (POST /utdv-status), which passes them on to ut-admin.
  - the client process exits,
  - no heartbeat arrived for BEAT_TIMEOUT seconds (hung client, or an old package without the heartbeat),
  - the client has not been connected for DISCONNECTED_MAX seconds (its own reconnects keep failing),
  - it is connected but has not viewed the shooter for WRONG_VIEW_MAX seconds,
  - the bench runs another netcode than the client joined: builds of one netcode can share package names (TUSHexedNET
    in TRUnet 1.7 and 1.8), and the game keeps the old package in memory ("version mismatch") until it is restarted,
  - it cannot join a run that has been going for JOIN_MAX seconds (once per run).
"""
import json, os, re, signal, subprocess, time, urllib.request

BASE = "/mnt/data/stream"
FEED = os.environ.get("FEED", "http://192.168.0.117:8790")
HOST = "159.195.136.120"
BEATS = (f"{BASE}/UT2004/UserLogs/StreamBeat.log", f"{BASE}/UT2004/System/StreamBeat.log")
STARTUP = 60           # seconds a fresh client gets before the first heartbeat is due
BEAT_TIMEOUT = 45
DISCONNECTED_MAX = 1800   # its own reconnects run every 30 s; this is the last resort
WRONG_VIEW_MAX = 90
JOIN_MAX = 60             # two of its own reconnects
BEAT = re.compile(r"beat connected=(\d) view=(\S+) (?:cam=\S* )?menu=(\d)")
PROGRESS = f"{BASE}/run/ffmpeg-progress"
CAM_KEY = {"director": "F9", "shooter": "F10", "target": "F11"}
X = {**os.environ, "DISPLAY": ":1"}


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


class Client:
    def __init__(self):
        self.p = None

    def stop(self):
        if self.p and self.p.poll() is None:
            os.killpg(self.p.pid, signal.SIGTERM)
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(self.p.pid, signal.SIGKILL)
        subprocess.run(["pkill", "-u", "ut", "-f", "ut2004-bin .*SpectatorOnly"], stderr=subprocess.DEVNULL)
        self.p = None

    def start(self, inst):
        self.stop()
        self.inst = inst
        env = {**os.environ, "TARGET": f"{HOST}:{7797 + 10 * inst}"}
        self.p = subprocess.Popen([f"{BASE}/client.sh"], stdout=open(f"{BASE}/client.out", "w"),
                                  stderr=subprocess.STDOUT, start_new_session=True, env=env)
        self.started = time.time()
        self.seen = 0
        self.last_beat = None
        self.connected_at = self.started   # counts as connected until the first beat says otherwise
        self.view_ok_at = self.started
        self.connected, self.view = False, ""
        self.netcode = None                # the netcode running when it started

    def read_beats(self):
        """The heartbeat written since the last call, as [(connected, view, menu)] (empty if none is new)."""
        for path in BEATS:
            try:
                st = os.stat(path)
            except OSError:
                continue
            if st.st_mtime <= max(self.started, self.seen):
                return []
            self.seen = st.st_mtime
            with open(path, "rb") as f:
                return BEAT.findall(f.read().decode("latin-1", "replace"))
        return []


def feed_control(last):
    """{"enabled", "instance", "camera"} from the feed; the last known settings while the feed is down."""
    try:
        c = json.loads(urllib.request.urlopen(f"{FEED}/control.json", timeout=3).read())
        if 1 <= int(c.get("instance", 0)) <= 4 and c.get("camera") in CAM_KEY:
            return c
    except (OSError, ValueError, TypeError):
        pass
    return last


def feed_run():
    """(netcode, run, seconds it has been going) of the bench run on the stream; None between runs or if unknown."""
    try:
        o = json.loads(urllib.request.urlopen(f"{FEED}/overlay.json", timeout=3).read())
        cur = o["current"]
        if o["state"] == "running" and cur.get("name"):
            return cur["name"], (o["instance"], cur["name"], cur.get("index")), float(o.get("elapsed") or 0)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def join_problem(c, run, retried, now):
    """Why the client must be restarted to see this run, or None. Remembers the netcode of a fresh client."""
    if not run:
        return None
    netcode, key, elapsed = run
    if c.netcode is None:
        c.netcode = netcode
    elif c.netcode != netcode:
        return f"netcode changed: {netcode}"
    offline = now - max(c.connected_at, c.started)
    if not c.connected and elapsed > JOIN_MAX and offline > JOIN_MAX and key != retried:
        return f"not in the run after {int(offline)} s"
    return None


def ffmpeg_state():
    """Only fresh progress proves output. The gate confirms shutdown."""
    try:
        source_ts = os.path.getmtime(PROGRESS)
        if time.time() - source_ts > 15:
            return None, 0.0, None
        with open(PROGRESS, "rb") as f:
            f.seek(max(0, os.path.getsize(PROGRESS) - 2000))
            fps = re.findall(rb"^fps=([\d.]+)", f.read(), re.M)
        return True, float(fps[-1]) if fps else 0.0, source_ts
    except (OSError, ValueError):
        return None, 0.0, None


def report(c, ctl):
    live, fps, source_ts = ffmpeg_state()
    body = json.dumps({"live": live, "source_ts": source_ts, "fps": round(fps, 1), "connected": c.connected, "view": c.view,
                       "camera": ctl["camera"], "instance": c.inst}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"{FEED}/utdv-status", data=body, method="POST",
                                                      headers={"Content-Type": "application/json"}), timeout=3)
    except OSError:
        pass


def main():
    c = Client()
    ctl = feed_control({"enabled": False, "instance": 1, "camera": "director"})
    c.start(int(ctl["instance"]))
    say("client started on instance", c.inst)
    tick = 0
    retried = None
    while True:
        time.sleep(3)
        tick += 1
        now = time.time()
        why = None
        ctl = feed_control(ctl)
        if int(ctl["instance"]) != c.inst:
            say("feed follows instance", ctl["instance"])
            c.start(int(ctl["instance"]))
            continue
        if tick % 2 == 0:   # every 6 s: the camera key (idempotent) and the status report
            subprocess.run(["xdotool", "key", CAM_KEY[ctl["camera"]]], env=X, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            report(c, ctl)
        if c.p.poll() is not None:
            why = f"client exited (rc {c.p.returncode})"
            # Preserve the last failure before the next start truncates both logs.
            for name in ("client.out", "client.log"):
                try:
                    os.replace(f"{BASE}/{name}", f"{BASE}/run/{name}.previous")
                except OSError:
                    pass
        else:
            for conn, view, _menu in c.read_beats():
                c.last_beat = now
                c.connected, c.view = conn == "1", view
                if conn == "1":
                    c.connected_at = now
                    if view in (("Target", "BenchTarget") if ctl["camera"] == "target" else ("Bench",)):
                        c.view_ok_at = now
                else:
                    c.view_ok_at = now   # not connected: the view is the waiting card, nothing to fix
            if c.last_beat is None and now - c.started > STARTUP:
                why = "no heartbeat since start"
            elif c.last_beat is not None and now - c.last_beat > BEAT_TIMEOUT:
                why = f"no heartbeat for {int(now - c.last_beat)} s"
            elif now - c.connected_at > DISCONNECTED_MAX:
                why = f"not connected for {int(now - c.connected_at)} s"
            elif now - c.view_ok_at > WRONG_VIEW_MAX:
                why = f"not viewing the shooter for {int(now - c.view_ok_at)} s"
        if not why and tick % 2 == 0:
            run = feed_run()
            why = join_problem(c, run, retried, now)
            if why:
                retried = run[1]
        if why:
            say("restart:", why)
            c.start(c.inst)


if __name__ == "__main__":
    main()

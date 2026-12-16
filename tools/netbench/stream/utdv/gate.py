#!/usr/bin/env python3
"""UTDV stream gate: switches the whole stream on and off with the setting in ut-admin. Runs as root.

On:  the display (Xvfb :1), the sound (pulseaudio), the spectator client and ffmpeg run (the units are started; each
     restarts itself and the client's supervisor keeps the game right).
Off: all of them are stopped, so no game runs and nothing is sent.
The setting comes from the runner feed's /control.json (it gets it from ut-admin). When the feed does not answer, the
last answer holds (kept in run/stream-enabled, written only by the gate; stream.sh reads it as its own fallback);
with no answer ever seen, the stream stays off.
While off, the gate reports to the feed that nothing is sent, so ut-admin can show the stream as off.
"""
import json, os, shutil, subprocess, time, urllib.request

FEED = os.environ.get("FEED", "http://192.168.0.117:8790")
RUN = "/mnt/data/stream/run"
LASTON = f"{RUN}/stream-enabled"
UNITS = ["utdv-stream-pulse", "utdv-stream-xvfb", "utdv-stream-client", "utdv-stream"]
POLL = 5


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def fetch():
    """The feed's answer (True/False), or None when it does not answer properly."""
    try:
        e = json.loads(urllib.request.urlopen(f"{FEED}/control.json", timeout=3).read())["enabled"]
        return e if isinstance(e, bool) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def remember(on):
    """The gate is the only writer of the cache (stream.sh only reads it); a failed write is logged, never fatal."""
    tmp = f"{LASTON}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w") as f:
            f.write("True\n" if on else "False\n")
        os.replace(tmp, LASTON)
    except OSError as e:
        say("cannot keep the setting:", e)


def cached():
    try:
        with open(LASTON) as f:
            return f.read().strip() == "True"
    except (OSError, UnicodeError):
        return False


def state(unit):
    return subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True).stdout.strip()


def ensure_run_dir():
    # pulseaudio (user ut) puts its socket here: the directory must be ut's, never created as root's
    os.makedirs(RUN, mode=0o700, exist_ok=True)
    try:
        shutil.chown(RUN, "ut", "ut")
        os.chmod(RUN, 0o700)
    except (OSError, LookupError) as e:
        say("cannot set up", RUN, e)


def report_off():
    body = json.dumps({"live": False, "fps": 0, "connected": False, "view": "off"}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"{FEED}/utdv-status", data=body, method="POST",
                                                      headers={"Content-Type": "application/json"}), timeout=3)
    except OSError:
        pass


def main():
    ensure_run_dir()
    known = None   # the last valid answer from the feed (kept in memory even if the cache cannot be written)
    was_on = None
    while True:
        got = fetch()
        if got is not None:
            if got != known:
                remember(got)
            known = got
        on = known if known is not None else cached()
        if on:
            down = [u for u in UNITS if state(u) not in ("active", "activating", "reloading")]
            if down:
                say("stream on: starting", " ".join(down))
                subprocess.run(["systemctl", "start", *UNITS])
        else:
            # always stop on the switch to off (a unit waiting for its automatic restart is not "active")
            left = [u for u in UNITS if state(u) not in ("inactive", "failed")]
            if left or was_on is not False:
                say("stream off: stopping", " ".join(left) or "(all)")
                subprocess.run(["systemctl", "stop", *reversed(UNITS)])
                left = [u for u in UNITS if state(u) not in ("inactive", "failed")]
            if not left:
                report_off()
            else:
                say("still running after stop:", " ".join(left))
        was_on = on
        time.sleep(POLL)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""UTDV stream gate: switches the whole stream on and off with the setting in ut-admin. Runs as root.

On:  the display (Xvfb :1), the sound (pulseaudio), the spectator client and ffmpeg run (the units are started; each
     restarts itself and the client's supervisor keeps the game right).
Off: all of them are stopped, so no game runs and nothing is sent.
The setting comes from the runner feed's /control.json (it gets it from ut-admin). When the feed does not answer, the
last answer holds (kept in run/stream-enabled, shared with stream.sh); with no answer ever seen, the stream is on.
While off, the gate reports to the feed that nothing is sent, so ut-admin can show the stream as off.
"""
import json, os, subprocess, time, urllib.request

FEED = os.environ.get("FEED", "http://192.168.0.117:8790")
LASTON = "/mnt/data/stream/run/stream-enabled"
UNITS = ["utdv-stream-pulse", "utdv-stream-xvfb", "utdv-stream-client", "utdv-stream"]
POLL = 5


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def wanted():
    try:
        e = json.loads(urllib.request.urlopen(f"{FEED}/control.json", timeout=3).read())["enabled"]
        if isinstance(e, bool):
            tmp = LASTON + ".tmp"
            with open(tmp, "w") as f:
                f.write("True\n" if e else "False\n")
            os.replace(tmp, LASTON)
            return e
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        return open(LASTON).read().strip() != "False"
    except OSError:
        return True


def active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode == 0


def report_off():
    body = json.dumps({"live": False, "fps": 0, "connected": False, "view": "off"}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"{FEED}/utdv-status", data=body, method="POST",
                                                      headers={"Content-Type": "application/json"}), timeout=3)
    except OSError:
        pass


def main():
    os.makedirs(os.path.dirname(LASTON), exist_ok=True)
    while True:
        on = wanted()
        if on:
            down = [u for u in UNITS if not active(u)]
            if down:
                say("stream on: starting", " ".join(down))
                subprocess.run(["systemctl", "start", *UNITS])
        else:
            up = [u for u in UNITS if active(u)]
            if up:
                say("stream off: stopping", " ".join(up))
                subprocess.run(["systemctl", "stop", *reversed(UNITS)])
            report_off()
        time.sleep(POLL)


if __name__ == "__main__":
    main()

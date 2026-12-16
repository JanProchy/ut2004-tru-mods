#!/usr/bin/env python3
"""UTDV stream: keeps the spectator client running and healthy. Runs as user ut.

The client's console (TRUNetBenchStreamCam.StreamConsole) reconnects to the bench instance by itself when the bench
server restarts between runs, closes menus and keeps the view on the shooter. It logs a heartbeat line every few
seconds to StreamBeat.log (FileLog, flushed at once; the UT log itself is written in 4 KB blocks). This supervisor
only watches that heartbeat and restarts the client when:
  - the client process exits,
  - no heartbeat arrived for BEAT_TIMEOUT seconds (hung client, or an old package without the heartbeat),
  - the client has not been connected for DISCONNECTED_MAX seconds (its own reconnects keep failing),
  - it is connected but has not viewed the shooter for WRONG_VIEW_MAX seconds.
"""
import os, re, signal, subprocess, time

BASE = "/mnt/data/stream"
BEATS = (f"{BASE}/UT2004/UserLogs/StreamBeat.log", f"{BASE}/UT2004/System/StreamBeat.log")
STARTUP = 60           # seconds a fresh client gets before the first heartbeat is due
BEAT_TIMEOUT = 45
DISCONNECTED_MAX = 300
WRONG_VIEW_MAX = 90
BEAT = re.compile(r"beat connected=(\d) view=(\S+) menu=(\d)")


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

    def start(self):
        self.stop()
        self.p = subprocess.Popen([f"{BASE}/client.sh"], stdout=open(f"{BASE}/client.out", "w"),
                                  stderr=subprocess.STDOUT, start_new_session=True)
        self.started = time.time()
        self.seen = 0
        self.last_beat = None
        self.connected_at = self.started   # counts as connected until the first beat says otherwise
        self.view_ok_at = self.started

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


def main():
    c = Client()
    c.start()
    say("client started")
    while True:
        time.sleep(3)
        now = time.time()
        why = None
        if c.p.poll() is not None:
            why = f"client exited (rc {c.p.returncode})"
        else:
            for conn, view, _menu in c.read_beats():
                c.last_beat = now
                if conn == "1":
                    c.connected_at = now
                    if view == "Bench":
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
        if why:
            say("restart:", why)
            c.start()


if __name__ == "__main__":
    main()

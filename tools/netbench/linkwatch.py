#!/usr/bin/env python3
"""Response time of the line between the runner and the bench host while a run is going, outside the game and its netem:
linkwatch.py HOST PORT FILE    one TCP connect every 0.25 s, "<epoch of its start> <ms>" per line (-1 = no answer in 2 s),
until killed. Every probe runs on its own, so a slow one never delays the next: a single lost packet shows as one slow
probe (the connect is sent again after 1 s) between normal ones, a stalled line as slow probes in a row. Lines are
written as probes finish, so not in order of their start. On SIGTERM no new probe starts and the running ones are
waited for, so a stall at the very end of a run is in the file too.
analyze.py throws a run away when the line itself stalled: every netcode loses hits then, and the next one does not."""
import signal
import socket
import sys
import threading
import time

EVERY, TIMEOUT = 0.25, 2.0


def probe(host: str, port: int, out, lock: threading.Lock) -> None:
    start = time.time()
    try:
        socket.create_connection((host, port), TIMEOUT).close()
        ms = (time.time() - start) * 1000
    except OSError:
        ms = -1
    with lock:
        out.write(f"{start:.2f} {ms:.1f}\n")


def main(host: str, port: str, path: str) -> None:
    lock, stop, running = threading.Lock(), threading.Event(), []
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    with open(path, "w", buffering=1) as out:
        due = time.time()
        while not stop.is_set():
            running = [t for t in running if t.is_alive()]
            t = threading.Thread(target=probe, args=(host, int(port), out, lock))
            t.start()
            running.append(t)
            due += EVERY
            stop.wait(max(0.0, due - time.time()))
        for t in running:
            t.join()


if __name__ == "__main__":
    main(*sys.argv[1:])

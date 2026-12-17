#!/usr/bin/env python3
"""Response time of the line between the runner and the bench host while a run is going, outside the game and its netem:
linkwatch.py HOST PORT FILE    one TCP connect every 0.25 s, "<epoch> <ms>" per line (-1 = no answer in 2 s), until killed.
analyze.py throws a run away when the line itself was disturbed: every netcode loses hits then, and the next one does not."""
import socket
import sys
import time

EVERY, TIMEOUT = 0.25, 2.0


def main(host: str, port: str, path: str) -> None:
    with open(path, "w", buffering=1) as out:
        while True:
            start = time.time()
            try:
                socket.create_connection((host, int(port)), TIMEOUT).close()
                ms = (time.time() - start) * 1000
            except OSError:
                ms = -1
            out.write(f"{start:.2f} {ms:.1f}\n")
            time.sleep(max(0.0, EVERY - (time.time() - start)))


if __name__ == "__main__":
    main(*sys.argv[1:])

#!/usr/bin/env python3
"""NetBench stream feed: the text the UTDV stream overlays on the spectator picture.

Runs on the bench runner. Serves plain-text files over HTTP on the LAN:
  /header.txt  what bench instance N is running now (netcode, scenario, progress)
  /result.txt  the last finished run of the set
  /client.txt  tail of the live shooter client log
  /server.txt  tail of the bench server log (streamed from the bench host over one ssh connection)
Usage: feed.py [--instance N] [--port P] [--bind ADDR]
"""
import argparse, collections, glob, http.server, json, os, re, subprocess, threading, time

p = argparse.ArgumentParser()
p.add_argument("--instance", type=int, default=1)
p.add_argument("--port", type=int, default=8790)
p.add_argument("--bind", default="0.0.0.0")
p.add_argument("--results", default=os.path.expanduser("~/netbench-results"))
p.add_argument("--host", default="ut2004")
a = p.parse_args()
SUF = "" if a.instance == 1 else str(a.instance)
CLIENT_DIR = os.path.expanduser(f"~/ut2004-client-b{a.instance}/System")
SERVER_LOG = f"/opt/ut2004-bench{SUF}/System/bench.log"
WIDTH, LINES = 104, 9

NETCODES = {
    "tamlegacy": "TUS Legacy (original TAMv45 package)", "tamsoftmax": "TUS Softmax (original TAMv45 package)",
    "tamclamp": "TUS Clamp (original TAMv45 package)", "tamclampultra": "TUS Clamp Ultra (original TAMv45 package)",
    "tuslegacy": "TUS Legacy (rebuild)", "tussoftmax": "TUS Softmax (rebuild)", "tusclamp": "TUS Clamp (rebuild)",
    "tusultra": "TUS Clamp Ultra (rebuild)",
}
NOISE = re.compile(r"^(Log: )?(NullDrv|Collecting garbage|Purging garbage|Garbage:|Bound to|Loaded |Precach|Allocating|Created FBO|Static mesh|Finished precaching)")

server_tail = collections.deque(maxlen=200)


def follow_server():
    while True:
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", a.host,
               f"sudo tail -n 40 -F {SERVER_LOG} 2>/dev/null"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace") as pr:
            for line in pr.stdout:
                server_tail.append(line.rstrip("\r\n"))
        time.sleep(5)


def clip(lines):
    out = [l.replace("ScriptLog: ", "")[:WIDTH] for l in lines if l.strip() and not NOISE.match(l)]
    out = out[-LINES:]
    return "\n".join(out + [" "] * (LINES - len(out)))


def tail_file(path, n=400):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 64 * 1024))
            return f.read().decode("latin-1").splitlines()[-n:]
    except OSError:
        return []


def status():
    sets = sorted(glob.glob(f"{a.results}/sets/*/status.json"), key=os.path.getmtime, reverse=True)
    for s in sets[:12]:
        try:
            d = json.load(open(s))
        except (OSError, ValueError):
            continue
        if d.get("bench_instance") == a.instance:
            return d
    return None


def netcode(label):
    head = label.split("-", 1)[0]
    return NETCODES.get(head, head)


def header():
    d = status()
    if not d or d.get("state") != "running":
        return "NetBench  |  bench instance %d idle" % a.instance
    runs = d["runs"]
    cur = next((r for r in runs if r["state"] == "running"), None)
    done = sum(r["state"] == "done" for r in runs)
    if not cur:
        return "NetBench  |  %s  |  between runs (%d/%d done)" % (netcode(runs[-1]["label"]), done, len(runs))
    el = ""
    if cur.get("started"):
        t = time.mktime(time.strptime(cur["started"], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
        el = "%d:%02d" % divmod(max(0, int(time.time() - t)), 60)
    net = cur.get("netem") or "clean link"
    tgt = cur.get("target") or "bot"
    tgt = "bot" if tgt == "bot" else ("target on clean link" if tgt == "none" else
                                      "target on same link" if tgt == cur.get("netem") else "target link: " + tgt)
    move = "shooter moves" if cur.get("move") else "shooter still"
    l1 = "NetBench  |  %s  |  run %d of %d in this set" % (netcode(cur["label"]), done + 1, len(runs))
    l2 = "%s  |  aim %s  |  weapon %s  |  %s, %s  |  %s / %d s" % (
        cur["label"], cur["aim"], cur["weapon"], move, tgt, el, cur["secs"])
    l3 = "shooter link: %s  |  server tick %s" % (net, cur.get("tick"))
    return "\n".join([l1, l2, l3])


def result():
    d = status()
    if not d:
        return " "
    last = [r for r in d["runs"] if r["state"] == "done" and r.get("result")]
    if not last:
        return "last run: none yet"
    r, x = last[-1], last[-1]["result"]
    s = "last run: %s  |  hits %s/%s  |  lost %s %%" % (r["label"], x.get("hits"), x.get("shots"), x.get("unreg_pct"))
    if x.get("head_lost_pct") is not None:
        s += "  |  headshots lost %s %%" % x["head_lost_pct"]
    if x.get("false_hit_pct") is not None:
        s += "  |  false hits %s %%" % x["false_hit_pct"]
    return s


def client():
    logs = glob.glob(f"{CLIENT_DIR}/bench-client-*.log")
    if not logs:
        return clip(["(no client running)"])
    newest = max(logs, key=os.path.getmtime)
    if time.time() - os.path.getmtime(newest) > 60:
        return clip(["(no client running)"])
    return clip(tail_file(newest))


ROUTES = {"/header.txt": header, "/result.txt": result, "/client.txt": client,
          "/server.txt": lambda: clip(list(server_tail))}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        f = ROUTES.get(self.path)
        if not f:
            self.send_error(404)
            return
        try:
            body = f().encode("utf-8", "replace")
        except Exception as e:  # never break the stream over one bad read
            body = ("feed error: %s" % e).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


threading.Thread(target=follow_server, daemon=True).start()
http.server.ThreadingHTTPServer((a.bind, a.port), H).serve_forever()

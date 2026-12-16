#!/usr/bin/env python3
"""NetBench stream feed: the text the UTDV stream overlays on the spectator picture.

Runs on the bench runner. Serves plain-text files over HTTP on the LAN:
  /header.txt  what bench instance N is running now (netcode, scenario, progress)
  /result.txt  the last finished run of the set
  /client.txt  tail of the live shooter client log
  /server.txt  tail of the bench server log (streamed from the bench host over one ssh connection)
  /instance.txt  the bench instance the stream follows; the UTDV supervisor points the spectator client at it
  /control.json  what the UTDV side does: {"enabled", "instance", "camera"} (stream on/off, bench, camera)
  POST /utdv-status  the UTDV side reports here (client heartbeat, ffmpeg fps); passed on to ut-admin
The stream settings come from ut-admin (Netcode benchmark > Live > Twitch stream): every 5 s the feed posts its status
to $UT_ADMIN_URL/api/runner/stream with the runner token and gets the settings back. With the instance setting "auto"
Usage: feed.py [--instance N|auto] [--port P] [--bind ADDR] [--results DIR ...]
(the default) the feed follows a bench instance whose server is running: it keeps the current
one while it runs and for HOLD seconds after it stops (the server restarts between runs of a set), then moves to the
lowest running instance. So the stream shows whatever the bench is doing, on any instance.
"""
import argparse, collections, glob, http.server, json, os, re, subprocess, threading, time, urllib.request

p = argparse.ArgumentParser()
p.add_argument("--instance", default="auto")
p.add_argument("--port", type=int, default=8790)
p.add_argument("--bind", default="0.0.0.0")
p.add_argument("--results", action="append", default=None,
               help="results dirs with sets/*/status.json (default ~/netbench-results and ~/netbench-reviews/*)")
p.add_argument("--host", default="ut2004")
p.add_argument("--admin", default=os.environ.get("UT_ADMIN_URL", "https://ut.imorte.cz"))
p.add_argument("--token-file", default=os.path.expanduser("~/.config/ut-netbench/runner_token"))
p.add_argument("--control-file", default=os.path.expanduser("~/.config/ut-netbench/stream-control.json"),
               help="the last stream settings from ut-admin, kept over feed restarts")
p.add_argument("--status-from", default="192.168.0.118,127.0.0.1",
               help="addresses allowed to POST /utdv-status (the UTDV container)")
a = p.parse_args()
AUTO = a.instance == "auto"
CUR = 1 if AUTO else int(a.instance)   # the instance followed now
HOLD = 45                                # seconds the current instance is kept after its server stopped
INSTANCES = (1, 2, 3, 4)
CONTROL = {"enabled": False, "instance": "auto" if AUTO else str(CUR), "camera": "director"}   # from ut-admin
STATUS_FROM = set(a.status_from.split(","))


def valid_control(c):
    return isinstance(c, dict) and isinstance(c.get("enabled"), bool) and c.get("instance") in ("auto", "1", "2", "3", "4") \
        and c.get("camera") in ("director", "shooter", "target")


def load_control():
    """The settings ut-admin last gave: a feed restart must not switch a stream that is off back on."""
    try:
        c = json.load(open(a.control_file))
        if valid_control(c):
            CONTROL.update(enabled=c["enabled"], instance=c["instance"], camera=c["camera"])
    except (OSError, ValueError):
        pass


def save_control():
    tmp = a.control_file + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(CONTROL, f)
        os.replace(tmp, a.control_file)
    except OSError:
        pass


load_control()
RUNNING: list = []          # bench instances whose server runs
UTDV = {"ts": 0, "data": None}   # the UTDV side's last report
WIDTH, LINES = 104, 9


def suf(i):
    return "" if i == 1 else str(i)


def client_dir():
    return os.path.expanduser(f"~/ut2004-client-b{CUR}/System")


def server_log(i):
    return f"/opt/ut2004-bench{suf(i)}/System/bench.log"


def results_dirs():
    if a.results:
        return [os.path.expanduser(d) for d in a.results]
    return [os.path.expanduser("~/netbench-results")] + sorted(glob.glob(os.path.expanduser("~/netbench-reviews/*")))


def pick_instance():
    """Follow a running bench instance (auto mode): poll the bench servers' units every 5 s."""
    global CUR
    last_up = {i: 0.0 for i in INSTANCES}
    units = " ".join(f"ut2004-bench{suf(i)}" for i in INSTANCES)
    while True:
        try:
            out = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", a.host,
                                  f"systemctl is-active {units}"], capture_output=True, text=True, timeout=20).stdout
            states = out.split()
        except (OSError, subprocess.SubprocessError):
            states = []
        if len(states) == len(INSTANCES):
            now = time.time()
            up = [i for i, st in zip(INSTANCES, states) if st == "active"]
            RUNNING[:] = up
            for i in up:
                last_up[i] = now
            if CONTROL["instance"] != "auto":
                CUR = int(CONTROL["instance"])
            elif CUR not in up and now - last_up[CUR] > HOLD and up:
                CUR = up[0]
        time.sleep(5)

NETCODES = {
    "tamlegacy": "TUS Legacy (original TAMv45 package)", "tamsoftmax": "TUS Softmax (original TAMv45 package)",
    "tamclamp": "TUS Clamp (original TAMv45 package)", "tamclampultra": "TUS Clamp Ultra (original TAMv45 package)",
    "tuslegacy": "TUS Legacy (rebuild)", "tussoftmax": "TUS Softmax (rebuild)", "tusclamp": "TUS Clamp (rebuild)",
    "tusultra": "TUS Clamp Ultra (rebuild)",
}
NOISE = re.compile(r"^(Log: )?(NullDrv|Collecting garbage|Purging garbage|Garbage:|Bound to|Loaded |Precach|Allocating|Created FBO|Static mesh|Finished precaching)")

server_tail = collections.deque(maxlen=200)


def report():
    """Every 5 s: status to ut-admin, stream settings back."""
    while True:
        try:
            token = open(a.token_file).read().strip()
            u = dict(UTDV["data"] or {}, age=int(time.time() - UTDV["ts"])) if UTDV["ts"] else None
            body = json.dumps({"following": CUR, "running": list(RUNNING), "header": header(), "utdv": u}).encode()
            req = urllib.request.Request(a.admin.rstrip("/") + "/api/runner/stream", data=body, method="POST",
                                         headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
            c = json.load(urllib.request.urlopen(req, timeout=10)).get("control") or {}
            if valid_control(c):
                new = {"enabled": c["enabled"], "instance": c["instance"], "camera": c["camera"]}
                if new != CONTROL or not os.path.exists(a.control_file):
                    CONTROL.update(new)
                    save_control()
        except (OSError, ValueError):
            pass   # ut-admin unreachable: keep the last settings
        time.sleep(5)


def control():
    return json.dumps({"enabled": CONTROL["enabled"], "instance": CUR, "camera": CONTROL["camera"]})


def follow_server():
    while True:
        inst = CUR
        server_tail.clear()
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", a.host,
               f"sudo tail -n 40 -F {server_log(inst)} 2>/dev/null"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace") as pr:
            def stop_on_switch():
                while pr.poll() is None:
                    if CUR != inst:
                        pr.terminate()
                        return
                    time.sleep(2)
            threading.Thread(target=stop_on_switch, daemon=True).start()
            for line in pr.stdout:
                server_tail.append(line.rstrip("\r\n"))
        time.sleep(2)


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
    sets = [f for d in results_dirs() for f in glob.glob(f"{d}/sets/*/status.json")]
    sets = sorted(sets, key=os.path.getmtime, reverse=True)
    for s in sets[:24]:
        try:
            d = json.load(open(s))
        except (OSError, ValueError):
            continue
        if d.get("bench_instance") == CUR:
            return d
    return None


def netcode(label):
    head = label.split("-", 1)[0]
    return NETCODES.get(head, head)


def header():
    d = status()
    if not d or d.get("state") != "running":
        return "NetBench  |  bench instance %d idle" % CUR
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
    logs = glob.glob(f"{client_dir()}/bench-client-*.log")
    if not logs:
        return clip(["(no client running)"])
    newest = max(logs, key=os.path.getmtime)
    if time.time() - os.path.getmtime(newest) > 60:
        return clip(["(no client running)"])
    return clip(tail_file(newest))


ROUTES = {"/header.txt": header, "/result.txt": result, "/client.txt": client, "/instance.txt": lambda: str(CUR),
          "/control.json": control,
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

    def do_POST(self):
        if self.path != "/utdv-status":
            self.send_error(404)
            return
        if self.client_address[0] not in STATUS_FROM:
            self.send_error(403)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 <= n <= 4096:
                raise ValueError
            d = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(d, dict):
                raise ValueError
            types = {"live": bool, "fps": (int, float), "connected": bool, "view": str, "camera": str, "instance": int}
            data = {k: d[k] for k, t in types.items() if k in d and isinstance(d[k], t)}
            if isinstance(data.get("fps"), bool) or isinstance(data.get("instance"), bool):
                raise ValueError
            for k in ("view", "camera"):
                if k in data:
                    data[k] = data[k][:64]
            UTDV.update(ts=time.time(), data=data)
        except ValueError:
            self.send_error(400)
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


threading.Thread(target=pick_instance, daemon=True).start()
threading.Thread(target=report, daemon=True).start()
threading.Thread(target=follow_server, daemon=True).start()
http.server.ThreadingHTTPServer((a.bind, a.port), H).serve_forever()

#!/usr/bin/env python3
"""NetBench stream feed: telemetry for the UTDV spectator stream.

Runs on the bench runner. Serves JSON and text over HTTP on the LAN:
  /overlay.json  one consistent public view of the schedule, current run and filtered logs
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

# Installed alongside this script. The service runs Python in isolated mode.
import sys
from functools import lru_cache
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broadcast
import chart

p = argparse.ArgumentParser()
p.add_argument("--instance", default="auto")
p.add_argument("--port", type=int, default=8790)
p.add_argument("--bind", default="0.0.0.0")
p.add_argument("--results", action="append", default=None,
               help="results dirs with sets/*/status.json (default ~/netbench-results, ~/netbench-reviews/* and ~/netbench-reviews/*/*)")
p.add_argument("--host", default="ut2004")
p.add_argument("--admin", default=os.environ.get("UT_ADMIN_URL", "https://ut.imorte.cz"))
p.add_argument("--token-file", default=os.path.expanduser("~/.config/ut-netbench/runner_token"))
p.add_argument("--control-file", default=os.path.expanduser("~/.config/ut-netbench/stream-control.json"),
               help="the last stream settings from ut-admin, kept over feed restarts")
p.add_argument("--status-from", default="192.168.0.118,127.0.0.1",
               help="addresses allowed to POST /utdv-status (the UTDV container)")
p.add_argument("--lineup", default=os.path.expanduser("~/.t3/projects/ut2004-tru-mods/tools/netbench/lineup.json"),
               help="the netcodes /netcode/ publishes; the chart shows no others")
p.add_argument("--private", default=os.path.expanduser("~/.local/state/ut-netbench/private.txt"),
               help="admin-only netcodes, written by publish.sh; without the file there is no chart")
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


def server_command(i, start=None):
    # The file buffers several seconds (sometimes a minute) of shots. The
    # service writes each event immediately to stdout, without ScriptLog:.
    if i not in INSTANCES:
        raise ValueError("Invalid bench")
    history = f"--since=@{int(start)} --no-tail" if start else "-n 0"
    return f"sudo -n journalctl -u ut2004-bench{suf(i)} {history} -f -o json --output-fields=MESSAGE --no-pager"


def journal_sample(raw):
    # Replayed shots count towards the run, but must not trigger fresh alerts.
    try:
        entry = json.loads(raw)
        line = entry["MESSAGE"]
        if isinstance(line, str) and broadcast.EVENT.match(line):
            return int(entry["__REALTIME_TIMESTAMP"]) / 1_000_000, line
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def run_start(inst):
    data = latest_sets((inst,)).get(inst)
    if data and data.get("state") == "running" and not data.get("no_feed"):
        return next((broadcast.stamp(r) for r in data.get("runs") or [] if r.get("state") == "running"), None)


def results_dirs():
    if a.results:
        return [os.path.expanduser(d) for d in a.results]
    # review studies write ~/netbench-reviews/<study>/sets; review jobs queued in ut-admin write
    # ~/netbench-reviews/<job id>/<attempt>/sets (runner.review_plan)
    reviews = os.path.expanduser("~/netbench-reviews")
    return [os.path.expanduser("~/netbench-results")] + sorted(glob.glob(reviews + "/*") + glob.glob(reviews + "/*/*"))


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
measurements = []
sample_lock = threading.Lock()
sample_instance = None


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
    global sample_instance
    while True:
        inst = CUR
        start = run_start(inst)
        server_tail.clear()
        with sample_lock:
            sample_instance = inst
            measurements.clear()
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", a.host,
               server_command(inst, start)]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace") as pr:
            def stop_on_switch(pr=pr, inst=inst, start=start):
                while pr.poll() is None:
                    if CUR != inst or run_start(inst) != start:
                        pr.terminate()
                        return
                    time.sleep(2)
            threading.Thread(target=stop_on_switch, daemon=True).start()
            for raw in pr.stdout:
                sample = journal_sample(raw)
                if sample:
                    server_tail.append(sample[1])
                    if start and sample[0] >= start:
                        with sample_lock:
                            measurements.append(sample)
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
            # Unreal flushes partial lines at the end of its log buffer.
            lines = f.read().decode("latin-1").split("\n")
            return [line.rstrip("\r") for line in lines[:-1][-n:]]
    except OSError:
        return []


def latest_sets(instances):
    found = {}
    sets = [f for d in results_dirs() for f in glob.glob(f"{d}/sets/*/status.json")]
    def modified(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0
    sets = sorted(sets, key=modified, reverse=True)
    for s in sets[:24]:
        try:
            with open(s) as source:
                d = json.load(source)
        except (OSError, ValueError):
            continue
        instance = d.get("bench_instance") if isinstance(d, dict) else None
        if instance in instances and instance not in found:
            found[instance] = dict(d, root=os.path.dirname(os.path.dirname(os.path.dirname(s))))
            if len(found) == len(instances):
                break
    return found


def status():
    inst = CUR
    return latest_sets((inst,)).get(inst)


def netcode(run):
    """The netcode's name; the label prefix only for the original TAMv45 runs (review jobs use rua/rub/...)."""
    head = run["label"].split("-", 1)[0]
    return NETCODES.get(head) or broadcast.title(run)


def header():
    d = status()
    if not d or d.get("state") != "running":
        return "NetBench  |  bench instance %d idle" % CUR
    runs = d["runs"]
    cur = next((r for r in runs if r["state"] == "running"), None)
    done = sum(r["state"] == "done" for r in runs)
    if not cur:
        return "NetBench  |  %s  |  between runs (%d/%d done)" % (netcode(runs[-1]), done, len(runs))
    el = ""
    if cur.get("started"):
        t = time.mktime(time.strptime(cur["started"], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
        el = "%d:%02d" % divmod(max(0, int(time.time() - t)), 60)
    net = cur.get("netem") or "clean link"
    tgt = cur.get("target") or "bot"
    tgt = "bot" if tgt == "bot" else ("target on clean link" if tgt == "none" else
                                      "target on same link" if tgt == cur.get("netem") else "target link: " + tgt)
    move = "shooter moves" if cur.get("move") else "shooter still"
    l1 = "NetBench  |  %s  |  run %d of %d in this set" % (netcode(cur), done + 1, len(runs))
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


@lru_cache(maxsize=16)
def client_started(path):
    # client-session.sh creates a unique log at the start of its timed loop.
    # Linux exposes birth time via statx (GNU stat), but not os.stat().
    try:
        return int(subprocess.check_output(["stat", "-c", "%W", "--", path],
                                           stderr=subprocess.DEVNULL, timeout=1))
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


@lru_cache(maxsize=4)
def chart_json(run, root, _tick):
    try:
        return chart.build(json.loads(run), root, chart.published(a.lineup, a.private), broadcast.title)
    except (OSError, ValueError, KeyError, TypeError) as e:   # the stream goes on without the chart
        print(f"chart: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return None


def overlay():
    inst = CUR
    statuses = latest_sets(INSTANCES)
    data = statuses.get(inst)
    timed_start = 0

    def fresh_client(start):
        nonlocal timed_start
        files = glob.glob(os.path.expanduser(f"~/ut2004-client-b{inst}/System/bench-client-*.log"))
        try:
            newest = max(files, key=os.path.getmtime)
            if os.path.getmtime(newest) >= max(start, time.time() - 60):
                created = client_started(newest)
                if created and created < start:
                    return []
                timed_start = created
                return tail_file(newest)
        except (ValueError, OSError):
            pass
        return []

    with sample_lock:
        samples = list(measurements) if inst == sample_instance else []
    up = tuple(RUNNING)
    view = broadcast.snapshot(data, inst, inst in up, time.time(), fresh_client, samples)
    view["peers"] = broadcast.other_benches(statuses, inst, up, view["sent"])
    if view["state"] == "running" and data.get("root"):
        run = next(r for r in data["runs"] if r.get("state") == "running")
        # other benches finish runs meanwhile: look again every 15 s
        comparison = chart_json(json.dumps(run), data["root"], int(view["sent"] / 15))
        if comparison:
            view["chart"] = comparison
    if timed_start:
        view["elapsed"] = max(0, view["sent"] - timed_start)
    return json.dumps(view, allow_nan=False, separators=(",", ":"))


ROUTES = {"/overlay.json": overlay, "/header.txt": header, "/result.txt": result, "/client.txt": client, "/instance.txt": lambda: str(CUR),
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
            if self.path == "/overlay.json":
                self.send_error(503, "Telemetry unavailable")
                return
            body = ("feed error: %s" % e).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json" if self.path.endswith(".json") else "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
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
            types = {"live": bool, "source_ts": (int, float), "fps": (int, float), "connected": bool, "view": str, "camera": str, "instance": int}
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


if __name__ == "__main__":
    threading.Thread(target=pick_instance, daemon=True).start()
    threading.Thread(target=report, daemon=True).start()
    threading.Thread(target=follow_server, daemon=True).start()
    http.server.ThreadingHTTPServer((a.bind, a.port), H).serve_forever()

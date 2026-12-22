#!/usr/bin/env python3
"""Runs netbench jobs queued in ut-admin (Netcode benchmark → Start a session).

Polls $UT_ADMIN_URL/api/runner/next every 30 s with the runner token (ut-admin data/runner_token, copy in
~/.config/ut-netbench/runner_token), runs one job at a time and reports the result. A job is either a scenario set
(the rows come with the job, edited in ut-admin; part k runs as BENCH_INSTANCE=k matrix.sh <secs> <file>, all parts at
the same time) or a single run (run.sh ...). Progress shows in ut-admin through the usual status feed. While a bench
run started by hand (matrix.sh, run.sh) is going, the runner takes no job: the queue waits until the bench is free, and
it tells ut-admin what is running (/api/runner/ping), so the queue shows that session. A standard-suite job
(<suite>-<slug>[-<part>]) of a netcode no longer in lineup.json (a replaced version) is skipped, not run.
Between jobs the runner re-executes itself when its own code changed (a git pull of this checkout), so a pull never
has to wait for idle benches or a service restart; a job in progress always finishes on the code it started with.

  systemctl --user enable --now ut-netbench-runner     (unit: tools/netbench/ut-netbench-runner.service)
"""
import csv
import hashlib
import json
import os
import re
import shlex
import subprocess
import tempfile
import sys
import time
import threading
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from job_client import Client, owned

URL = os.environ["UT_ADMIN_URL"].rstrip("/")  # base URL of the ut-admin instance that queues jobs
TOKEN_FILE = Path(os.environ.get("RUNNER_TOKEN_FILE", Path.home() / ".config/ut-netbench/runner_token"))
# matrix.sh evals every scenario line: each field is checked again here (ut-admin validates too) and shell-quoted
FIELDS = [("label", r"[A-Za-z0-9_.-]{1,60}"), ("mode", r"newnet|stock|game"),
          ("aim", r"body|head|miss|move|duel|duel-wall|feet|self|block|knock|lie-body|lie-high|lie-head|lie-wall|lie-eye"
                  r"|move-lift|move-pad|lift-body|lift-head|lift-miss"),
          ("netem", r"[A-Za-z0-9 .%]{0,120}"),
          ("seed", r"\d{1,6}"), ("package", r"[A-Za-z0-9_.]{0,60}"), ("move", r"\d{0,6}"), ("target", r"[A-Za-z0-9 .%]{0,120}"),
          ("tick", r"\d{2,3}"), ("weapon", r"[a-z-]{0,20}"),
          ("netem_in", r"[A-Za-z0-9 .%]{0,120}"), ("target_in", r"[A-Za-z0-9 .%]{0,120}")]
HEARTBEAT_INTERVAL = 60
STAGGER = 15  # s between parallel parts (set ids differ, benches do not start at the same second)


def call(path: str, body: dict) -> dict:
    req = urllib.request.Request(f"{URL}{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN_FILE.read_text().strip()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def bench_busy() -> bool:
    """Only pgrep's no-match status establishes an empty bench."""
    result = subprocess.run(['pgrep', '-f', r'(^|[ /])(matrix|run)\.sh( |$)'], stdout=subprocess.DEVNULL)
    return result.returncode != 1


def report_idle() -> bool:
    try:
        idle = not bench_busy()
    except OSError:
        idle = False
    reply = call('/api/runner/ping', {'maintenance_idle': idle})
    return idle and reply.get('maintenance_idle') is True


def manual_sessions() -> list[dict]:
    """What the bench is running by hand: one entry per matrix.sh (scenario file, bench instance) or lone run.sh."""
    out, matrix = [], set()
    pids = subprocess.run(["pgrep", "-f", r"(^|[ /])(matrix|run)\.sh( |$)"], capture_output=True, text=True).stdout.split()
    for pid in pids:
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            env = dict(e.split("=", 1) for e in Path(f"/proc/{pid}/environ").read_bytes().decode(errors="replace").split("\0") if "=" in e)
        except OSError:
            continue
        args = [a.decode(errors="replace") for a in argv if a]
        inst = env.get("BENCH_INSTANCE", "1")
        script = next((a for a in args if a.endswith(("matrix.sh", "run.sh"))), "")
        if script.endswith("matrix.sh"):
            f = Path(args[-1]).stem if len(args) > 2 and args[-1].endswith(".txt") else "scenarios"
            matrix.add(inst)
            out.append({"kind": "set", "name": f, "bench": inst})
        elif script.endswith("run.sh") and env.get("RUN_DIR") is None and len(args) > 2:
            out.append({"kind": "run", "name": args[args.index(script) + 1], "bench": inst})
    seen, uniq = set(), []
    for m in out:   # run.sh under a matrix.sh of the same bench is that matrix's run
        key = (m["kind"], m["name"], m["bench"])
        if key not in seen and not (m["kind"] == "run" and m["bench"] in matrix):
            seen.add(key)
            uniq.append(m)
    return sorted(uniq, key=lambda m: (m["bench"], m["name"]))


def retired_suite_job(job: dict) -> str | None:
    """A standard-suite job (<suite>-<slug>[-all|lag|weapons|missing]) whose netcode is no longer in lineup.json."""
    if job.get("kind") != "set":
        return None
    # longest first, so std1-120-<slug> is read as suite std1-120, not std1
    suites = sorted((p.stem.removeprefix("suite-") for p in HERE.glob("suite-*.txt")), key=len, reverse=True)
    lj = json.loads((HERE / "lineup.json").read_text())
    slugs = {n["slug"] for n in lj["netcodes"] + lj.get("variants", [])}
    labels = [str(r.get("label") or "") for p in (job.get("parts") or []) if isinstance(p, list) for r in p if isinstance(r, dict)]
    for s in suites:
        m = re.fullmatch(rf"{re.escape(s)}-([a-z0-9][a-z0-9-]*?)(?:-(all|lag|weapons|trust|inbound|missing))?", str(job.get("set") or ""))
        # <suite>-<slug>-<anything> (e.g. std1-ncp-smoke) is a hand-made set of a current netcode, not a retired one
        if m and m.group(1) not in slugs and not any(m.group(1).startswith(sl + "-") for sl in slugs):
            # a suite job's rows are labelled <slug>-<row id>; a hand-made set named <suite>-<anything> (e.g.
            # v20-fleet-4x, labels utc20nn-...) is not a suite job of a netcode called <anything>
            if labels and not all(lb.startswith(m.group(1) + "-") for lb in labels):
                continue
            return f"netcode '{m.group(1)}' is no longer in the lineup (lineup.json; replaced by a newer version)"
    return None


def scenario_file(rows: list[dict], title: str) -> str:
    lines = [f"# {title} (from ut-admin)", "# " + "  ".join(n for n, _ in FIELDS)]
    for r in rows:
        if r.get("mode") == "game" and not re.fullmatch(r"[A-Za-z0-9_]+\.[A-Za-z0-9_]+", r.get("package") or ""):
            raise ValueError("game requires Package.GameClass")
        vals = []
        for name, pat in FIELDS:
            v = r.get(name)
            v = "" if v is None else str(v)
            if not re.fullmatch(pat, v):
                raise ValueError(f"bad {name} in scenario row: {v!r}")
            vals.append(shlex.quote(v) if v else '""')
        lines.append("  ".join(vals))
    return "\n".join(lines) + "\n"


def suite_map(set_name: str) -> str:
    """The map of a standard-suite job (<suite>-<slug>...) or of a review set of a suite's rows (review-<suite>-...);
    every other set runs on the default map."""
    import suite
    set_name = set_name.removeprefix("review-")
    for name in sorted(suite.suite_names(), key=len, reverse=True):
        if set_name.startswith(name + "-"):
            return suite.load_suite(name)["map"]
    return suite.DEFAULT_MAP


def frozen_set(grant: dict) -> dict:
    runs = grant["runs"]
    benches = grant["allocation"]
    if not runs or benches != sorted({r["part"] for r in runs}) or any(
            type(b) is not int or not 1 <= b <= 4 for b in benches):
        raise ValueError("invalid allocation")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", grant["id"]) or not grant["attempt"]:
        raise ValueError("invalid grant")
    bench_map, secs = runs[0]["map"], runs[0]["secs"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", bench_map) or type(secs) is not int or not 30 <= secs <= 1800:
        raise ValueError("invalid map or duration")
    if any(r["map"] != bench_map or r["secs"] != secs or r.get("depends_on") for r in runs):
        raise ValueError("incompatible runs")
    groups = [[r for r in runs if r["part"] == b] for b in benches]
    review = grant.get('review')
    return dict(id=grant["id"], attempt=grant["attempt"], kind="set", review=review, rev=review,
                set=("review-job-" if review else "job-") + grant["id"],
                secs=secs, map=bench_map, allocation=benches,
                parts=[[r["settings"] for r in part] for part in groups],
                ids=[[r["id"] for r in part] for part in groups])


def commands(job: dict, tmp: Path) -> list[tuple[list[str], dict]]:
    if "runs" in job:
        job = frozen_set(job)
    secs = str(int(job["secs"]))
    if job["kind"] == "set":
        parts = job.get("parts") or []
        if not 1 <= len(parts) <= 4:
            raise ValueError("a scenario set has 1-4 parts")
        out = []
        bench_map = job["map"] if "attempt" in job else suite_map(str(job["set"]))
        for k, rows in enumerate(parts, 1):
            f = tmp / f"{job['set']}-{k}.txt"
            f.write_text(scenario_file(rows, f"{job['set']} part {k}/{len(parts)}"))
            env = dict(os.environ, BENCH_INSTANCE=str(k), NB_SCENARIO=str(job["set"]), NB_SCENARIO_PART=str(k),
                       NB_SCENARIO_PARTS=str(len(parts)), NB_SCENARIO_REV=str(job.get("rev") or ""),
                       NB_MAP=bench_map)
            if "attempt" in job:
                # Large suites can exceed the per-environment-variable size limit.
                manifest = tmp / f"part-{k}.json"
                manifest.write_text(json.dumps(dict(id=job["id"], attempt=job["attempt"], ids=job["ids"][k - 1])))
                env.update(BENCH_INSTANCE=str(job["allocation"][k - 1]), NB_MANIFEST=str(manifest.resolve()))
            out.append((["bash", str(HERE / "matrix.sh"), secs, str(f)], env))
        return out
    env = dict(os.environ)
    if job.get("package"):
        env["PU"] = job["package"]
    if job.get("move") is not None:
        env["MOVE"] = str(job["move"])
    if job.get("weapon"):
        env["WEAPON"] = str(job["weapon"])
    label = job.get("label") or f"admin-{job['mode']}-{job['aim']}"
    args = ["bash", str(HERE / "run.sh"), label, job["mode"], job["aim"], secs]
    if job.get("netem"):
        args.append(job["netem"])
    return [(args, env)]


def review_plan(job: dict, parts: list, root: Path) -> tuple[Path, str] | None:
    """Keep dated review batches in the admin feed and outside the publisher's archive."""
    m = re.fullmatch(r"review-(fleet|network|timing)-[0-9]{8}", job.get("set") or "")
    if job["kind"] != "set":
        return None
    if not m or m[1] != "timing":
        if any(re.fullmatch(r"timing-i[23]-d[23]-r[12]-p[0-3]", str(r.get("label", "")))
               for part in job.get("parts", []) for r in part):
            raise ValueError("timing rows require a dated review-timing set")
    if job.get('review') and job.get('attempt'):
        if not all(re.fullmatch(r'[A-Za-z0-9-]{1,64}', job[k]) for k in ('id','attempt')):
            raise ValueError('invalid review identity')
        archive = root / job['id'] / job['attempt']
        archive.mkdir(parents=True, exist_ok=False)
        for _, env in parts:
            env.update(OUT=str(archive), FPS='120', NETSPEED='25000')
        return None
    if not m:
        return None
    if not re.fullmatch(r"[a-f0-9]{8}", job["id"]) or job["secs"] != 240:
        raise ValueError("review batches need a queue job ID and 240-second runs")
    batch = m[1]
    if batch == "timing":
        import timing
        rows = list(timing.design())
        expected = [[r for r in rows if r["instance"] == i] for i in (2, 3)]
        if len(parts) != 2 or any(scenario_file(a, "") != scenario_file(b, "")
                                  for a, b in zip(job["parts"], expected)):
            raise ValueError("timing review requires the exact two-part crossover design")
    plan = root / job["id"]
    out = plan / f"results-{batch}"
    out.mkdir(parents=True, exist_ok=False)
    if batch == "timing":
        with (plan / "plan.csv").open("x", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    for i, (args, env) in enumerate(parts, 2 if batch == "timing" else 1):
        if batch == "timing":
            env.update(BENCH_INSTANCE=str(i), NB_TIMING="1", PB="TRUNetBench_t19")
        (plan / f"{batch}-{i}.txt").write_bytes(Path(args[-1]).read_bytes())
        env.pop("NB_NO_FEED", None)
        env.update(OUT=str(out), FPS="120", NETSPEED="25000")
    return plan, batch


def run_job(job: dict, client: Client | None = None) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="netbench-job-") as tmp:
        procs = []
        # each part writes to its own file: with pipes read one after the other, the parts not read yet
        # filled their pipe and stopped (26. 10. 2026: parts 3 and 4 of "final" hung for hours)
        plan = frozen_set(job) if client else job
        parts = commands(plan, Path(tmp))
        review = review_plan(plan, parts, Path.home() / "netbench-reviews")
        for i, (args, env) in enumerate(parts):
            if client:
                env["NB_EVENT_SPOOL"] = str(client.spool.resolve())
            if i:
                time.sleep(STAGGER)
            if client and not owned(client.spool, job["attempt"]):
                break
            log = open(Path(tmp) / f"part-{i + 1}.log", "w+")
            procs.append((subprocess.Popen(args, env=env, cwd=HERE.parent.parent, stdout=log, stderr=subprocess.STDOUT), log))
        ok, details = True, []
        deadline = time.time() + 48 * 3600   # a whole set ("final" ~ 1 day with 4 parts)
        for k, (p, log) in enumerate(procs, 1):
            while p.poll() is None:
                try:
                    p.wait(timeout=min(60, max(1, deadline - time.time())))
                except subprocess.TimeoutExpired:
                    if time.time() >= deadline:
                        p.kill()
                        p.wait()
                        break
                    try:
                        if client and job.get("boundaries"):
                            continue  # Each worker flushes its own rows at boundaries.
                        if client:
                            client.flush(defer=(job["attempt"], job["runs"][-1]["id"]))
                        else:
                            call("/api/runner/ping", {"busy": []})
                    except Exception as e:
                        print(f"runner: progress failed: {e}", file=sys.stderr, flush=True)
            log.seek(0)
            out = log.read()
            log.close()
            ok = ok and p.returncode == 0
            details.append((f"[{k}] " if len(procs) > 1 else "") + out.strip()[-300 // len(procs):])
        if review:
            plan, batch = review
            if batch == "timing":
                import timing
                rows = timing.check(plan)
                with (plan / "results-timing" / "joins.csv").open("x", newline="") as f:
                    timing.write_csv(rows, f)
                return ok, f"{len(rows)} verified timing joins"
            result = subprocess.run([sys.executable, "-I", str(HERE / "check-staged.py"), str(plan), batch],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            print(result.stdout, flush=True)
            return ok and result.returncode == 0, result.stdout[:300]
        return ok, "\n".join(details)


def code_rev() -> str:
    """Hash of the code this process runs: the Python files next to runner.py (the scripts it starts re-read
    themselves on every run)."""
    h = hashlib.sha256()
    for f in sorted(HERE.glob("*.py")):
        try:
            h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
        except OSError:
            pass
    return h.hexdigest()


def reload_if_changed(started_rev: str) -> None:
    """Between jobs only: replace this process with the current code (same pid, so systemd keeps tracking it)."""
    rev = code_rev()
    if rev == started_rev:
        return
    # a git pull may be half done: wait until no git lock and two reads 2 s apart agree (else try again next loop)
    lock = HERE.parents[1] / ".git" / "index.lock"
    for _ in range(15):
        time.sleep(2)
        again = code_rev()
        if again == rev and not lock.exists():
            break
        rev = again
    else:
        return
    print("runner: code changed on disk, reloading", flush=True)
    os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])


def maintain_contact(client: Client, job: dict, stop: threading.Event) -> None:
    # Child waits, staggered launches and event backlog must not delay lease renewal.
    while not stop.wait(HEARTBEAT_INTERVAL):
        try:
            if not client.heartbeat(job):
                print("runner: ownership lost; draining active rows", file=sys.stderr, flush=True)
                return
        except Exception as e:
            print(f"runner: heartbeat failed: {e}", file=sys.stderr, flush=True)


def run_registered(client: Client) -> bool:
    job = client.claim(boundaries=True)
    if not job:
        return False
    # Never fall back to legacy dispatch or invent outcomes on launch/worker failure.
    stop = threading.Event()
    worker = threading.Thread(target=maintain_contact, args=(client, job, stop))
    worker.start()
    try:
        ok, detail = run_job(job, client)
        if ok and job.get('boundaries'):
            client.finish(job)
    finally:
        stop.set()
        worker.join()
    if not ok:
        print(f"runner: registered job {job['id']} failed: {detail}", file=sys.stderr, flush=True)
    client.flush()
    return True


def main() -> None:
    client = None
    if os.environ.get("UT_BENCH_DISPATCH") == "1":
        client = Client(call, Path.home() / ".local/state/ut-netbench/events.db")
    started_rev = code_rev()
    waiting = False
    while True:
        reload_if_changed(started_rev)
        if bench_busy():
            if not waiting:
                print("runner: bench busy (matrix.sh/run.sh running), waiting", flush=True)
            waiting = True
            try:
                call("/api/runner/ping", {"busy": manual_sessions()})
            except Exception:   # older ut-admin without /api/runner/ping
                pass
            time.sleep(60)
            continue
        waiting = False
        try:
            if client:
                if not run_registered(client):
                    time.sleep(30)
                continue
            job = call("/api/runner/next", {}).get("job")
        except Exception as e:  # ut-admin down, token missing: try again later
            print(f"runner: {e}", file=sys.stderr, flush=True)
            time.sleep(60)
            continue
        if not job:
            time.sleep(30)
            continue
        print(f"runner: job {job['id']} {job['kind']} {job.get('set') or job.get('label') or ''}", flush=True)
        retired = None
        try:
            retired = retired_suite_job(job)
            ok, detail = (True, retired) if retired else run_job(job)
        except Exception as e:
            ok, detail = False, str(e)
        try:
            call("/api/runner/done", {"id": job["id"], "ok": ok, "skipped": bool(retired), "detail": detail})
        except Exception as e:
            print(f"runner: could not report {job['id']}: {e}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ['--report-idle']:
        raise SystemExit(0 if report_idle() else 1)
    if sys.argv[1:]:
        raise SystemExit('usage: runner.py [--report-idle]')
    main()

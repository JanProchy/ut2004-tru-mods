#!/usr/bin/env python3
"""Runs netbench jobs queued in ut-admin (Netcode benchmark → Start a session).

Polls https://ut-admin.example/api/runner/next every 30 s with the runner token (ut-admin data/runner_token, copy in
~/.config/ut-netbench/runner_token), runs one job at a time and reports the result. A job is either a scenario set
(matrix.sh <secs> <file>) or a single run (run.sh ...). Progress shows in ut-admin through the usual status feed.

  systemctl --user enable --now ut-netbench-runner     (unit: tools/netbench/ut-netbench-runner.service)
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = os.environ.get("UT_ADMIN_URL", "https://ut-admin.example")
TOKEN_FILE = Path(os.environ.get("RUNNER_TOKEN_FILE", Path.home() / ".config/ut-netbench/runner_token"))
SETS = {"scenarios.txt", "scenarios-v7-1.txt", "scenarios-head.txt", "scenarios-move.txt", "scenarios-v30.txt"}


def call(path: str, body: dict) -> dict:
    req = urllib.request.Request(f"{URL}{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN_FILE.read_text().strip()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def command(job: dict) -> tuple[list[str], dict]:
    env = dict(os.environ)
    secs = str(int(job["secs"]))
    if job["kind"] == "set":
        if job.get("set") not in SETS:
            raise ValueError("unknown scenario set")
        return ["bash", str(HERE / "matrix.sh"), secs, str(HERE / job["set"])], env
    if job.get("package"):
        env["PU"] = job["package"]
    if job.get("move") is not None:
        env["MOVE"] = str(job["move"])
    label = job.get("label") or f"admin-{job['mode']}-{job['aim']}"
    args = ["bash", str(HERE / "run.sh"), label, job["mode"], job["aim"], secs]
    if job.get("netem"):
        args.append(job["netem"])
    return args, env


def main() -> None:
    while True:
        try:
            job = call("/api/runner/next", {}).get("job")
        except Exception as e:  # ut-admin down, token missing: try again later
            print(f"runner: {e}", file=sys.stderr, flush=True)
            time.sleep(60)
            continue
        if not job:
            time.sleep(30)
            continue
        print(f"runner: job {job['id']} {job['kind']} {job.get('set') or job.get('label') or ''}", flush=True)
        try:
            args, env = command(job)
            r = subprocess.run(args, env=env, cwd=HERE.parent.parent, capture_output=True, text=True, timeout=6 * 3600)
            ok, detail = r.returncode == 0, (r.stdout + r.stderr).strip()[-300:]
        except Exception as e:
            ok, detail = False, str(e)
        try:
            call("/api/runner/done", {"id": job["id"], "ok": ok, "detail": detail})
        except Exception as e:
            print(f"runner: could not report {job['id']}: {e}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()

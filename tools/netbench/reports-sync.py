#!/usr/bin/env python3
"""Hands the "newer version out?" reports of https://therealunreal.net/netcode/ (Netcodes tab) to ut-admin.

  reports-sync.py [--dry]

Reads /srv/therealunreal/reports/reports.jsonl over ssh (host $REPORT_HOST, default "web"; written by
public-web/report/report.py of ut2004-server) and posts the newest 2000 to $UT_ADMIN_URL/api/runner/reports with the
runner token. ut-admin merges them by id, so the whole file goes every time and nothing is deleted on the web server.
They show in ut-admin under Netcode benchmark → Netcodes. Run by publish.sh; a failure (web server or ut-admin
unreachable, older ut-admin without the endpoint) is printed and ignored, exit status 0.
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HOST = os.environ.get("REPORT_HOST", "web")
REMOTE = "/srv/therealunreal/reports/reports.jsonl"
URL = os.environ.get("UT_ADMIN_URL", "").rstrip("/")
TOKEN_FILE = Path(os.environ.get("RUNNER_TOKEN_FILE", Path.home() / ".config/ut-netbench/runner_token"))
# the same limits as ut-admin's NetcodeReport: one bad line must not make it refuse the whole batch
LIMITS = {"netcode": 80, "version": 120, "url": 300, "notes": 1000, "contact": 120}


def valid(r: dict) -> bool:
    return (isinstance(r, dict) and isinstance(r.get("id"), str) and re.fullmatch(r"[0-9a-f]{8,32}", r["id"]) is not None
            and isinstance(r.get("ts"), int) and r["ts"] >= 0
            and all(isinstance(r.get(f, ""), str) and len(r.get(f, "")) <= n for f, n in LIMITS.items())
            and re.fullmatch(r"(https?://\S+)?", r.get("url", "")) is not None)


def main(argv: list[str]) -> int:
    dry = "--dry" in argv[1:]
    try:
        out = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", HOST, f"cat {REMOTE} 2>/dev/null || true"],
                             capture_output=True, text=True, timeout=60, check=True).stdout
    except (subprocess.SubprocessError, OSError) as e:
        print(f"reports-sync: cannot read {HOST}:{REMOTE}: {e}", file=sys.stderr)
        return 0
    reports = []
    for line in out.splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if valid(r):
            reports.append({k: r[k] if k in ("id", "ts") else r.get(k, "") for k in ("id", "ts", *LIMITS)})
    reports = reports[-2000:]
    if not reports:
        print("reports-sync: no reports")
        return 0
    if dry:
        print(json.dumps(reports, indent=1, ensure_ascii=False))
        return 0
    if not URL:
        print("reports-sync: UT_ADMIN_URL not set, skipping")
        return 0
    try:
        req = urllib.request.Request(f"{URL}/api/runner/reports", data=json.dumps({"reports": reports}).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {TOKEN_FILE.read_text().strip()}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            added = json.loads(resp.read()).get("added", 0)
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"reports-sync: ut-admin did not take the reports ({len(reports)}): {e}", file=sys.stderr)
        return 0
    print(f"reports-sync: {len(reports)} reports, {added} new in ut-admin")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

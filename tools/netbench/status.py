#!/usr/bin/env python3
"""Status feed of a benchmark set for ut-admin: keeps <set dir>/status.json and copies it to netcup
/var/lib/ut-netbench/status.json (read by ut-agent GET /v1/netbench/status). A failed copy only warns.

  status.py init   <set dir> <scenario file> <secs>     all runs pending, state running
  status.py run    <set dir> <index> running|done|failed|skipped [run dir]   (done: reads <run dir>/result.json)
  status.py finish <set dir> done|aborted               open runs become skipped

Format: tools/netbench/README.md (status feed)."""
import json
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HOST = "ut2004"
REMOTE = "/var/lib/ut-netbench/status.json"
# display names for ut-admin ("netcode" field): Stock, WSUTComp (official), WSUTComp+ (our rebuild with
# telemetry, netcode unchanged), TRUnet vN = our modified WSUTComp
# netcode (TRUUTComp test builds). A new build gets the next TRUnet version here.
NETCODE = {"": "Stock", "WSUTComp_V30": "WSUTComp",
           "TRUUTComp_t23": "WSUTComp+",    # official WSUTComp netcode, our rebuild with telemetry
           "TRUUTComp_t22": "TRUnet v1",    # 0003 v1 (delayed shot keeps client aim), broken
           "TRUUTComp_t24": "TRUnet v2",    # 0003 v2 (+ rewind lengthened by the delay)
           "TRUUTComp_t27": "TRUnet v3",    # 0004: +-time search for headshots the client saw (body found, head missed)
           "TRUUTComp_t28": "TRUnet v4",    # 0005: v3 + a headshot the client saw counts within 1.5 head radii
           # bench-only comparisons, not ours (third-party package or TUS formulas rebuilt on WSUTComp+)
           "MiA_NewNetv4.NewNetMut": "MiA NewNet",
           "TRUUTComp_t30": "TUS Legacy", "TRUUTComp_t31": "TUS Legacy + search",
           "TRUUTComp_t32": "TUS Clamp", "TRUUTComp_t33": "TUS Clamp + search"}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def save(setdir, st):
    st["updated"] = now()
    data = json.dumps(st, indent=1) + "\n"
    (setdir / "status.json").write_text(data)
    cmd = (f"sudo install -d -m 755 /var/lib/ut-netbench && sudo tee {REMOTE}.tmp >/dev/null "
           f"&& sudo chmod 644 {REMOTE}.tmp && sudo mv {REMOTE}.tmp {REMOTE}")
    try:
        subprocess.run(["ssh", "-o", "ConnectTimeout=10", HOST, cmd], input=data.encode(),
                       check=True, timeout=30, stdout=subprocess.DEVNULL)
    except Exception as e:  # the benchmark must not stop because of the feed
        print(f"status push failed: {e}", file=sys.stderr)


def scenarios(path):
    runs = []
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        f = shlex.split(line) + [""] * 7
        mode = f[1]
        runs.append({"label": f[0], "mode": mode, "aim": f[2], "netem": f[3],
                     "package": (f[5] or "TRUUTComp_t23") if mode == "newnet" else "",
                     "move": f[6], "secs": 0, "state": "pending",
                     "started": None, "finished": None, "result": None})
    for r in runs:
        if r["package"] in NETCODE:
            r["netcode"] = NETCODE[r["package"]]
        r["package"] = r["package"].split(".")[0]   # "Package.MutatorClass" (third-party netcode) -> package name
    return runs


def main(argv):
    cmd, setdir = argv[1], Path(argv[2])
    if cmd == "init":
        setdir.mkdir(parents=True, exist_ok=True)
        runs = scenarios(argv[3])
        for r in runs:
            r["secs"] = int(argv[4])
        st = {"schema": 1, "set_id": setdir.name, "state": "running", "started": now(),
              "updated": None, "runs": runs}
        save(setdir, st)
        return
    st = json.loads((setdir / "status.json").read_text())
    if cmd == "run":
        r = st["runs"][int(argv[3])]
        r["state"] = argv[4]
        if argv[4] == "running":
            r["started"] = now()
        else:
            r["finished"] = now()
        if len(argv) > 5:
            r["dir"] = argv[5]
            res = Path(argv[5]) / "result.json"
            if argv[4] == "done" and res.exists():
                r["result"] = json.loads(res.read_text())
    elif cmd == "finish":
        st["state"] = argv[3]
        for r in st["runs"]:
            if r["state"] in ("pending", "running"):
                r["state"] = "skipped"
    save(setdir, st)


if __name__ == "__main__":
    main(sys.argv)

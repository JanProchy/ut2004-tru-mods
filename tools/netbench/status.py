#!/usr/bin/env python3
"""Status feed of a benchmark set for ut-admin: keeps <set dir>/status.json and copies it to netcup
/var/lib/ut-netbench/status.json (read by ut-agent GET /v1/netbench/status). A failed copy only warns.

  status.py init   <set dir> <scenario file> <secs>     all runs pending, state running
  status.py run    <set dir> <index> running|done|failed|skipped [run dir]   (done: reads <run dir>/result.json)
  status.py drain  <set dir>                            abort set, keep pending rows for the registry
  status.py finish <set dir> done|aborted               open runs become skipped

Format: tools/netbench/README.md (status feed)."""
import json
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import os
HOST = "ut2004"
# one feed per bench instance (parallel benches): status.json, status-2.json, status-3.json
_BI = os.environ.get("BENCH_INSTANCE", "1")
REMOTE = "/var/lib/ut-netbench/status.json" if _BI == "1" else f"/var/lib/ut-netbench/status-{_BI}.json"
# display names for ut-admin ("netcode" field): Stock, WSUTComp (official), WSUTComp+ (our rebuild with
# telemetry, netcode unchanged), TRUnet vN = our modified WSUTComp
# netcode (TRUUTComp test builds). A new build gets the next TRUnet version here.
NETCODE = {"": "Stock", "WSUTComp_V35": "WSUTComp", "WSUTComp_V34": "WSUTComp V34 (old)", "WSUTComp_V30": "WSUTComp V30 (old)",
           "TRUUTComp_t23": "WSUTComp+",    # official WSUTComp netcode, our rebuild with telemetry
           "TRUUTComp_t22": "TRUnet v1",    # 0003 v1 (delayed shot keeps client aim), broken
           "TRUUTComp_t24": "TRUnet v2",    # 0003 v2 (+ rewind lengthened by the delay)
           "TRUUTComp_t27": "TRUnet v3",    # 0004: +-time search for headshots the client saw (body found, head missed)
           "TRUUTComp_t28": "TRUnet v4",    # 0005: v3 + a headshot the client saw counts within 1.5 head radii
           "TRUUTComp_t29": "TRUnet v5",    # 0006: v4 with the head tolerance at 2.0 radii
           "TRUUTComp_t34": "TRUnet v6",    # 0007: v4 + a hit the client saw counts if the beam passed within 10 uu of the target in the search window
           "TRUUTComp_t35": "TRUnet v7",    # 0008: v6 with the head tolerance at 2.0 radii (= v5 head + v6 body tolerance)
           "TRUUTComp_t53": "TRUnet v8",    # v7 (wsutcomp patches 0002-0006) ported to WSUTComp V34
           "TRUUTComp_t55": "TRUnet v9",    # v8 + 2.0x head tolerance in +-time search, Classic Sniper head/body tol, Shock body tol, proj immediate touch
           "TRUUTComp_t56": "TRUnet v10",   # v9 + direct ray-to-rewound-head distance in +-time search + simulated TRUClientHeadShot on Classic Sniper
           "TRUUTComp_t57": "TRUnet v11 (old)", "TRUUTComp_v16": "TRUnet v12 (old)",
           "TRUUTComp_v17": "TRUnet v13",   # v12 + stuck-fire logging; review runs only
           "TRUUTComp_v18": "TRUnet v14",   # v13 + Lightning Gun stuck-fire guards (client fire guards, server stop guard)
           "TRUUTComp_v19": "TRUnet v15",   # v14 + knockback taken inside the player's own move is kept (wsutcomp patch 0009)
           "TRUUTComp_v20": "TRUnet v17",   # the TRUnet core (mod/trunet, TRUnet_v17) in our fork; v15's netcode as one package
     "TRUUTComp_v20.MutUTComp__trust": "TRUnet v17 (trust test)",   # review-std2-trust only, netcodes/TRUUTComp_v20__trust.ini
     "TRUTAM_v20.TeamArenaMaster__tam17": "TRUnet v17 (our TAM)",   # review-std2-tam only: TUS snaps, host or player code?
     "TRUUTComp_v20.MutUTComp__glide0": "TRUnet v17 (glide off)",   # review-std2-glide only: bKeepMomentumOnLanding=False
     "TAMv45_Alpha.ReTAM__tru17ndf": "TRUnet v17 (TUS, dodge fix off)",   # review-std2-dodgefix75 only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17nur": "TRUnet v17 (TUS, move rate off)",   # review-std2-nur75 only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17nr75": "TRUnet v17 (TUS, move rate 75)",   # review-std2-nr75 only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17nr120": "TRUnet v17 (TUS, move rate 120)",   # review-std2-nr120 only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17gs104": "TRUnet v17 (TUS, game speed 1.04)",   # review-std2-gs104 only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17sm104": "TRUnet v17 (TUS, 1.04, proxy smoothing)",   # review-std2-sm104, -sm104hit only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17sm2": "TRUnet v17 (TUS, 1.04, proxy smoothing 2)",   # review-std2-sm2, -sm2hit only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17sm3": "TRUnet v17 (TUS, 1.04, proxy smoothing 3)",   # review-std2-sm3, -sm3hit only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru17sm4": "TRUnet v17 (TUS, 1.04, proxy smoothing 4)",   # review-std2-sm4, -sm4hit only (75 Hz)
     "TAMv45_Alpha.ReTAM__tru18gs104": "TRUnet v18 (TUS, 1.04)",   # review-ride-v18, review-std2-v18* (75 Hz), smoothing off
     "TAMv45_Alpha.ReTAM__tru19t62gs104": "TRUnet 1.9 test (TUS, 1.04)",   # review-ride2-v19 (75 Hz), players on lifts
     "TAMv45_Alpha.ReTAM__tru20gs104": "TRUnet 1.10 (TUS, 1.04)",   # review-std2-v20tus (75 Hz), smoothing off
     "TAMv45_Alpha.ReTAM__tru21gs104": "TRUnet 1.11 (TUS, 1.04)",   # review-std2-v21tus (75 Hz), smoothing off
     "TRUUTComp_v24.MutUTComp": "TRUnet 1.11",
     "TRUUTComp_v23.MutUTComp": "TRUnet 1.10",
     "TRUUTComp_v22.MutUTComp": "TRUnet 1.9",   # review-std2-v20, -v20rep
     "TRUUTComp_t64.MutUTComp": "TRUnet 1.10 test",   # review-std2-v20, -v20rep, -v20on, review-ride2-v20lift: build t64 (UTComp V35, PR #98)
     "TRUUTComp_t66.MutUTComp": "TRUnet 1.10 test 2",   # review-std2-v20arc: build t66 (launch speeds, PR #98)
     "TRUUTComp_t67.MutUTComp": "TRUnet 1.10 test 3",   # review-std2-v20nmd: build t67 (PR #98)
     "TRUUTComp_t67.MutUTComp__nmd7": "TRUnet 1.10 test 3 (moves sent more often)",   # review-std2-v20nmd
     "TRUUTComp_t68.MutUTComp": "TRUnet 1.10 candidate",   # review-std2-v20rc: build t68 (PR #98)
     "TRUUTComp_t68.MutUTComp__nmd11": "TRUnet 1.10 candidate (stock move rate)",   # review-std2-v20rate
     "TRUUTComp_t64.MutUTComp__lift0": "TRUnet 1.10 test (lift fix off)",   # review-ride2-v20lift
     "TRUUTComp_t64.MutUTComp__v35on": "TRUnet 1.10 test (all V35 parts on)",   # review-std2-v20on
     "TAMv45_Alpha.ReTAM__tru18sm": "TRUnet v18 (TUS, 1.04, smoothing on)",   # the same sets
           # bench-only comparisons, not ours (third-party package or TUS formulas rebuilt on WSUTComp+)
           "MiA_NewNetv4.NewNetMut": "MiA NewNet (old v4)",
           "MiA_NewNet_3e594e7.NewNetMut": "MiA NewNet (old 3SPN)",   # ukpiglet/3SPNv3225PIG NewNet, standalone (mod/mia-newnet)
           "HexedNET.MutHexedNET__mia1228": "MiAHexedNET",   # MiA's settings and mutator of 28 Dec 2026
           "HexedNET.MutHexedNET__mia": "MiAHexedNET v3 (old)",   # MiA's own package of 22 Dec 2026 with MiA's settings (netcodes/)
           "MiAHexedNET.MutHexedNET": "MiAHexedNET 97f5a435 (old)",   # MariosK145/HexedNET hit-registration-timing with MiA config (mod/mia-hexednet)
           "HexedNETv10.MutHexedNET": "HexedNET", "HexedNETv10rc1.MutHexedNET": "HexedNET v10rc1 (old)",
           "NetcodePlus_WS34.MutNetcodePlus": "NetcodePlus",   # UFC servers, built against WSUTComp V34 (mod/netcodeplus)
           "UTCompv51.UTCompv20_MutUTComp__hr5": "F51 HitReg",   # Antowka's UTCompv51, HRFixLevel=5 (netcodes/)
           "UTCompv20.UTCompv20_MutUTComp__nn": "UTComp v20",   # viperozza's UTComp v20, recommended defaults (netcodes/)
           "UTCompv20.UTCompv20_MutUTComp__fleet": "UTComp v20 (fleet)",   # MaxHitscanRewind 0.200 (netcodes/)
           "UTCompv18c": "UTComp 1.8c", "UTCompv18b": "UTComp 1.8b (old)",   # Deaod's UTComp 1.8b release (github.com/Deaod/UTComp)
           "TRUUTComp_t30": "TUS Legacy (1.75 * DT)", "TRUUTComp_t31": "TUS Legacy (1.75 * DT) + search",
           "TRUUTComp_t32": "TUS Clamp Mode", "TRUUTComp_t33": "TUS Clamp Mode + search",
           "TRUUTComp_t91": "TUS Clamp Mode Ultra", "TRUUTComp_t92": "TUS Softmax Buffer",
           # TUS's own game type (mode game, TAMv45_Alpha.u of 19 Nov 2026); the variant is the player's NetcodeMode
           "TAMv45_Alpha.ReTAM__tustru": "TUSTRUnet", "TAMv45_Alpha.ReTAM__tushex": "TUSHexedNET",
           "TAMv45_Alpha.ReTAM__tru17": "TRUnet v17 (TUS)",   # the same TRUnet_v17 package in TUS TAM (mod/tus-hexednet)
           "TAMv45_Alpha.ReTAM__legacy": "TUS Legacy", "TAMv45_Alpha.ReTAM__softmax": "TUS Softmax",
           "TAMv45_Alpha.ReTAM__clamp": "TUS Clamp", "TAMv45_Alpha.ReTAM__clampultra": "TUS Clamp Ultra"}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def save(setdir, st):
    st["updated"] = now()
    if os.environ.get("NB_NO_FEED"):
        st["no_feed"] = True   # a local test set: live-status.py keeps it off the public feed too
    data = json.dumps(st, indent=1) + "\n"
    (setdir / "status.json").write_text(data)
    if os.environ.get("NB_NO_FEED"):  # test sets stay local, out of ut-admin
        return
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
        f = shlex.split(line) + [""] * 12
        mode = f[1]
        row = {"label": f[0], "mode": mode, "aim": f[2], "netem": f[3], "seed": int(f[4] or 1),
               "package": (f[5] or "TRUUTComp_t23") if mode == "newnet" else f[5] if mode == "game" else "",
               "move": f[6], "target": f[7] if f[7] and f[7] != "bot" else "bot", "tick": int(f[8] or 90),
               "weapon": f[9] or "lg", "secs": 0, "state": "pending",
               "started": None, "finished": None, "result": None}
        if f[10]:
            row["netem_in"] = f[10]
        if f[11]:
            row["target_in"] = f[11]
        runs.append(row)
    for r in runs:
        if r["package"] in NETCODE:
            r["netcode"] = NETCODE[r["package"]]
        # "Package.MutatorClass" (third-party netcode) -> package name; a config variant stays: "Package__variant"
        var = r["package"].split("__", 1)[1] if "__" in r["package"] else ""
        r["package"] = r["package"].split(".")[0].split("__")[0] + (f"__{var}" if var else "")
    return runs


def bench_default():
    """Bench package run.sh will use (env PB, else run.sh's default)."""
    import os, re
    if os.environ.get("PB"):
        return os.environ["PB"]
    m = re.search(r'PB="\$\{PB:-(\w+)\}"', (Path(__file__).parent / "run.sh").read_text())
    return m.group(1) if m else ""


def report(st, row):
    if not os.environ.get("NB_MANIFEST"):
        return
    # matrix.sh invokes status.py in isolated (-I) mode.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from job_client import enqueue, envelope
    grant = dict(id=st["job"], attempt=st["attempt"])
    seq = 1 if row["state"] == "running" else 2
    enqueue(Path(os.environ["NB_EVENT_SPOOL"]), envelope(grant, row["run"], seq, row["state"]))


def main(argv):
    cmd, setdir = argv[1], Path(argv[2])
    if cmd == "init":
        setdir.mkdir(parents=True, exist_ok=True)
        runs = scenarios(argv[3])
        for r in runs:
            r["secs"] = int(argv[4])
            r["bench"] = bench_default()
            r["map"] = os.environ.get("NB_MAP") or "DM-Rankin"
        st = {"schema": 1, "set_id": setdir.name, "bench_instance": int(_BI), "state": "running", "started": now(),
              "updated": None, "runs": runs}
        if manifest := os.environ.get("NB_MANIFEST"):
            grant = json.loads(Path(manifest).read_text())
            st.update(job=grant["id"], attempt=grant["attempt"])
            for row, run in zip(runs, grant["ids"], strict=True):
                row["run"] = run
        # scenario set from ut-admin (runner.py); ut-admin marks the session with it (a plain file: matched by labels)
        if os.environ.get("NB_SCENARIO"):
            st["scenario"] = {"name": os.environ["NB_SCENARIO"],
                              "part": int(os.environ.get("NB_SCENARIO_PART") or 1),
                              "parts": int(os.environ.get("NB_SCENARIO_PARTS") or 1),
                              "rev": os.environ.get("NB_SCENARIO_REV") or None}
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
            info = Path(argv[5]) / "run.txt"
            if info.exists():
                for tok in info.read_text().split():
                    if tok.startswith("pb="):
                        r["bench"] = tok[3:]
            if argv[4] == "done" and res.exists():
                r["result"] = json.loads(res.read_text())
        report(st, r)
    elif cmd == "drain":
        st["state"] = "aborted"
    elif cmd == "finish":
        st["state"] = argv[3]
        for r in st["runs"]:
            if r["state"] in ("pending", "running"):
                r["state"] = "skipped"
                report(st, r)
    save(setdir, st)
    # The feed push may block for 30 seconds before matrix.sh starts the row.
    if cmd == "run" and argv[4] == "running" and os.environ.get("NB_MANIFEST"):
        from job_client import owned
        if not owned(Path(os.environ["NB_EVENT_SPOOL"]), st["attempt"]):
            raise RuntimeError("ownership lost before row start")


if __name__ == "__main__":
    main(sys.argv)

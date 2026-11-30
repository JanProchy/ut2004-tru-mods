# NetBench: Lightning Gun Hit-Registration Benchmark

Repeatable benchmark measuring how many client-seen Lightning Gun hits are actually registered by the server. Runs identical scenarios against stock netcode, upstream WSUTComp, and our TRUnet fork.

## How It Works

- **Server** (netcup, isolated `/opt/ut2004-bench`, port `7807/udp`, unlisted): DeathMatch with `TRUNetBench_tN.NBMut`, optionally with `TRUUTComp_tN.MutUTComp` (NewNet lag compensation).
  - Finds a clear line-of-sight pair of spots (`NBSPOT`) and spawns the shooter and a seeded scripted target (`NBTarget`) that strafes, dodges, and jumps reproducibly.
  - Damage is zeroed (`NBRules`); every server hit is logged as `NBHIT`.
- **Client** (Docker `ut2004-netbench`, null renderer, optional outbound `tc netem`): `NBClient` aims at the target's body or animated head bone each frame and fires only when its own trace hits (`NBSHOT`).
- **Metrics**: `unreg` = client-seen hits minus server-registered hits; `head_lost` = client-seen headshots minus server headshots (95% Wilson CI). With NewNet, fork telemetry (`TRUNET`) logs the exact reason for every shot.
- **Shooter movement (`MOVE=<seed>`)**: `NBMoveInteraction` drives `aStrafe` with dodges through normal client prediction and `ServerMove`.
- **Movement smoothness (`aim=move`, bench t20+)**: a second client (`BenchTarget`) runs through all TAM movement maneuvers while an observer (`Bench`) measures position snaps (`>= 10 uu`, `NBSmooth` → `snaps_min`).

## Usage

```bash
docker build -t ut2004-client-shots tools/client-shots      # once
docker build -t ut2004-netbench tools/netbench               # once
ssh ut2004 'sudo bash /tmp/netbench/build.sh TRUNetBench_t7' # after editing Classes
bash tools/netbench/run.sh newnet-body newnet body 300 "delay 25ms 8ms distribution normal loss 0.5%" 3
bash tools/netbench/matrix.sh 300                            # all scenarios from scenarios.txt
```

- `run.sh <label> <newnet|stock> <body|head|move> <seconds> ["netem"] [seed] [tick] [map]`
- Output: `~/netbench-results/<ts>-<label>/` (`client.log`, `server.log`, `result.txt`, `result.json`, `run.txt`, `netem.txt`).
- Re-analyze a run: `python3 -I tools/netbench/analyze.py <dir>`.
- Stop bench server: `ssh ut2004 'sudo bash /tmp/netbench/server-bench.sh stop'`.

## Running from `ut-admin` (Runner)

`ut-admin` → **Benchmark → Start a session** queues scenario sets or single runs. `runner.py` (`ut-netbench-runner.service`) polls `POST https://ut-admin.example/api/runner/next` every 30 s, runs `matrix.sh` / `run.sh`, pushes live progress via `status.py` to netcup (`/var/lib/ut-netbench/status.json`), and reports completion to `POST /api/runner/done`.

## `TRUNET` Shot Telemetry (`mod/patches/wsutcomp/0002-shot-telemetry.patch`)

One server log line per NewNet LG shot:

| Field | Meaning |
|---|---|
| `bel`, `belh` | Client believed hit / client believed headshot |
| `res` | `HIT`, `FIX` (matched via time search), `UNREG`, `GHOST`, `REV`, `MISS` |
| `head` | Server registered headshot |
| `first` | First trace hit (`B` target, `P` other pawn, `W` world, `N` none) |
| `fix` | Time-search offset in ms |
| `pdt`, `adt` | Rewind time in ms, average server tick in ms |
| `dly`, `dlyms` | Refire-timer delay wait in ms |
| `rep`, `err` | Server used client eye/aim; distance between client and server eye in uu (`-1` if delayed) |
| `ping`, `sv`, `sph`, `vv`, `vph`, `dist` | Shooter ping, shooter/victim speed and physics, distance |

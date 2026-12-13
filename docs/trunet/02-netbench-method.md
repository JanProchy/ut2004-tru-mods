# 🧪 NetBench: how we measure hit registration

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Back to [overview](README.md). Code and how-to: repo `tools/netbench/` (README).

---

## Setup

- **Server**: a separate, unlisted UT2004 instance on the production VPS (netcup, Nuremberg), DeathMatch at **90 Hz** (120 Hz in some tests), with the bench mutator `TRUNetBench.NBMut` and optionally the netcode under test (`<package>.MutUTComp`, `MiA_NewNetv4`, `HexedNETv10rc1`). Damage is zeroed and every server hit is logged (`NBHIT`). Up to **4 bench instances run in parallel**, and every scenario's netcodes are rotated across instances in the same time slot.
- **Shooter**: a headless UT2004 client in Docker at home (null renderer, ~245 fps, real path ~17 ms to the server). Each frame it aims exactly at the target **as its own client shows it** (body centre or the animated head bone) and **fires only when its own trace hits**. So every shot it fires is a hit on the shooter's screen.
- **Target**: either a scripted server bot (`NBTarget`: seeded strafe, dodge and jump pattern) or a **second headless client** with its own network profile, moving with keyboard-like strafe/dodge/jump input through normal client prediction.
- **Network**: Linux `tc netem` on the client containers, applied to shooter and target:
  - clean: real path only (~17 ms)
  - `25±8 ms` normal jitter + 0.5 % loss
  - `30±15 ms` pareto jitter + 1 % bursty loss
- **Shooter movement** (`MOVE=<seed>`): strafes and dodges through normal client prediction and `ServerMove`.

## What it counts

| Metric | Definition |
|---|---|
| **Unreg** | Shots the client saw as a hit that the server did not count |
| **Dropped headshot** | Shots the client saw as a headshot that the server counted as a body hit or a miss |
| **Damage lost** | `(unregs + dropped headshots) / (seen hits + seen headshots)`. Weights an unreg as a full LG shot (70 or 140 HP) and a dropped headshot as half of it. Main overall metric |
| **Ghost hits** | Aim mode `miss`: the shooter aims just past the target and fires when its own trace **misses**; any server hit is a ghost. Makes sure low unreg is not "bought" by accepting misses |
| **Smoothness** | Aim mode `move`: a client target runs all TAM movement manoeuvres while an observer counts position snaps ≥ 10 UU per minute (`NBSmooth`) |

Every run is 600 s (~400 shots). Rates carry **95 % Wilson intervals** (Poisson for snaps per minute). Comparisons only call a difference real when intervals do not overlap.

### TRUNET per-shot telemetry

Our WSUTComp rebuild (`WSUTComp+`, netcode unchanged) logs one line per LG shot in the server log: client believed hit / headshot (`bel`, `belh`), server result (`HIT`, `FIX` = found by the time search, `TOL` = accepted by tolerance, `UNREG`, `GHOST`, `REV` = revoked), first trace class (`B` body, `W` world, `P` other pawn), time-search offset, rewind time, whether the client eye was used and its error, distance of the ray from the server's head estimate (`hd`), closest miss (`md`), speeds and physics of shooter and victim. This is how we found **why** shots were lost, not just how many. The same telemetry runs on the live server.

## Scenarios of the final set

13 scored scenarios × 4 repeats (different seeds) × 9 netcodes, plus smoothness runs. Body and head runs: 6 body + 5 head (stationary or moving shooter; scripted bot or client target; clean, jitter or bad network). Ghost: 2 scenarios. Smoothness: 3 network profiles × 90/120 Hz.

## 🐛 Bench bugs found and fixed

- **Frozen target pose.** Under the null renderer the client did not animate stock pawns, so head positions were wrong. Fixed in bench t12; earlier Stock/MiA headshot results discarded.
- **HexedNET moves its fire timer several times per shot**, so the bench shooter refired too early and the server fired only a fraction of the shots. Fixed in t16 (count once per LG refire, only main-arc hits ≥ 50 damage, server-side shot counter).
- **Shared game directory between parallel clients** rewrote ini files and packages while another client was loading, which broke HexedNET (67–86 % unreg in parallel, 1 % alone). Each bench instance now has its own client copy.
- **Weapon switch before replication.** The bench client switched to the LG before it replicated, giving `ClientState was WRONG` and up to 88 % unreg on HexedNET. Fixed in t19 (wait until the LG is ready); `analyze.py` reports `weapon_state_wrong`, which must be 0.
- **Analysis dropped `res=TOL`** from the summary, so a report said the v6 body tolerance never triggered. It had triggered 22 times. Lesson: check the raw lines, not just the summary.

## ⚠️ Limits

- 1 shooter vs 1 target; the server is not loaded with 10–16 players (CPU, bandwidth). DM instead of TAM (same NewNet weapons).
- The shooter aims perfectly at what its client shows. Unregs are counted only from shots the client saw as hits, so this measures the netcode, not human aim.
- All clients see the same player model as the server; forced models (UTComp) might change headshots in practice. Not measured.
- TUS modes are their formulas rebuilt on WSUTComp+, not the TUS package (which is not public). TUS Softmax assumes `MinPuffer = 0`.
- Pings stay in the EU range (17–60 ms). High-ping behaviour (150 ms+) is not covered.

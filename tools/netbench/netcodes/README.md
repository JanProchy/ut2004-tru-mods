# Netcode config variants

A netcode given as `Package.MutatorClass__<variant>` (scenario file, ut-admin, `PU=`) runs the mutator
`Package.MutatorClass` with `netcodes/Package__<variant>.ini` installed as the package's own config file
(`System/Package.ini` on the bench instance). Used for packages that keep their settings in their own ini
(`Config(Package)`) and have modes worth comparing. Results are keyed `Package__<variant>`.

| File | Netcode |
|---|---|
| `UTCompv51__hr5.ini` | UTCompv51, `HRFixLevel=5`: client hit claims checked against server history (body and head) |
| `UTCompv20__nn.ini` | UTComp v20, recommended defaults (`MaxHitscanRewind=0.125`), all weapon netcode on |
| `UTCompv20__fleet.ini` | UTComp v20 with the rewind cap of production 2.1.1 servers: `__nn` with `MaxHitscanRewind=0.200` (read by the Strict weapons, not by the Lightning Gun or Shock primary). The fleet's `MaxSavedMoves=1500` is a client-side move-buffer setting (`ModernPlayer`), not settable by a server ini and not a hit-registration setting, so it is out of scope |
| `HexedNET__mia.ini` | MiAHexedNET: MiA's own `HexedNET.u` of 22 December 2026 with MiA's server settings, both as supplied. The package is pinned in `/srv/ut-netbench-mia/System` (see `mod/mia-hexednet/README.md`) |

Each file starts with the marker line `; netbench variant`; server-bench.sh removes a marked file before the next run.

## Companion mutators

`netcodes/<Package>.with` lists mutators (`Package.Class`, one per line, `#` comments) that a netcode needs next to
it, e.g. the UTComp it is built on. server-bench.sh installs their packages (same lookup as the netcode's), adds
them to ServerPackages before it and puts them in front of it in the mutator list; run.sh copies them to the client.
A bare `Package` line is a package they need without a mutator of its own. A variant can have its own list,
`netcodes/<Package>__<variant>.with`, used instead of the package's.
A mutator of a stock package (`UnrealGame`, `XGame`; e.g. `UnrealGame.MutGameSpeed`) runs from the install: it is
added to the mutator list, but its package is not copied, listed in `ServerPackages` or required in a pin directory.

Packages are taken from the newest `/srv/ut-build-*/System` that has them. A variant whose packages share their names
with another build (the TUS bundles: `TUSNetSelect`, `TUSHexedNET`) keeps its own copies in
`/srv/ut-netbench-<variant>/System` on the bench host, outside that lookup: server-bench.sh takes any package found
there for that variant only. server-bench.sh prints the sha256 of every companion package it installed, so a run's
`server-start.txt` shows which build it got (the TRUnet core must be the same file in every host).

| File | Netcode |
|---|---|
| `NetcodePlus_WS34.with` | NetcodePlus (UFC servers), built from source against WSUTComp V34 (`mod/netcodeplus/build.sh`), runs next to `WSUTComp_V34.MutUTComp` and turns its NewNet off |
| `TAMv45_Alpha__tushex.with`, `TAMv45_Alpha__tushex.ini` | TUSHexedNET (`mod/tus-hexednet`): HexedNET as a fifth choice in TUS TAM's netcode menu. The list loads the package `TUSHexedNET` and the mutator `TUSNetSelect.MutTUSChoice` next to the TUS probe; the variant file sets the client's saved choice (`[TUSNetSelect.NetChoice] bPreferHex=True`). The bench hands out weapons with `GiveWeapon`, which the module maps to HexedNET's. Measured in std2 only |
| `TAMv45_Alpha__tustru.with`, `TAMv45_Alpha__tustru.ini` | TUSTRUnet, the TRUnet v15 port of 20 December 2026 (RC2; std1, and std2 until v17): select TRUnet with `bPreferTru=True`, `bPreferHex=False`. Its `TUSHexedNET.u`, `TUSTruNet.u` and six-choice `TUSNetSelect.u` are in `/srv/ut-netbench-tustru/System/`, so the original TUSHexedNET benchmark keeps its five-choice selector. |
| `TRUUTComp_v20.with` | TRUnet v17 in our fork (std2): `TRUUTComp_v20` is compiled against the core package `TRUnet_v17`, installed and served with it |
| `TAMv45_Alpha__tru17.with`, `TAMv45_Alpha__tru17.ini` | TRUnet v17 in TUS TAM (std2): the `mod/tus-hexednet` bundle built on the same `TRUnet_v17.u` (`mod/build-trunet-release.sh`), its `TUSNetSelect.u`, `TUSHexedNET.u` and `TRUnet_v17.u` in `/srv/ut-netbench-tru17/System/`; the client selects TRUnet as for `tustru`. See `docs/netbench/trunet-v17-measurement.md` |

## Game-type netcodes (`mode game`)

Some netcodes are built into a whole game type rather than a mutator, so they cannot run inside the bench's DeathMatch.
`server-bench.sh start game <Package.GameClass>[__<variant>] <bench package> …` starts that game type with only the
bench mutator (`NBMut`) added. For package `<Package>`:

- `<Package>.server.ini` is appended to the bench server ini (the game type's own settings, kept to what a two-player
  bench match needs);
- `<Package>.system/*.ini` are copied to the instance's `System` (config files the game type reads by name);
- `<Package>__<variant>.ini` is a **client** setting here: run.sh appends it to the bench client's `BenchUser.ini`.
- `<Package>__<variant>.server.ini`, if present, holds the variant's own server settings: each key replaces the same
  key of its section in the bench server ini (`TAMv45_Alpha__tru17nur`: `[TAMv45_Alpha.ReTAM] UseNetUpdateRate=False`).
- `TAMv45_Alpha__tru17sm104`: TUS at game speed 1.04 with the selector's proxy smoothing (`[TUSNetSelect.NetChoice]
  ProxySmoothTime=0.04`, client); sets `review-std2-sm104` (movement) and `review-std2-sm104hit` (hit registration)
  against `tru17gs104`, pinned in `/srv/ut-netbench-tru17sm104/System`.
- `TAMv45_Alpha__tru17sm2`: as `tru17sm104`, the correction taken in `PostNetReceive` before any actor ticks (in
  sm104 an actor ticking before the pawn saw the replicated position for one frame); sets `review-std2-sm2` and
  `review-std2-sm2hit`, pinned in `/srv/ut-netbench-tru17sm2/System`.
- `TAMv45_Alpha__tru17sm3`: as `tru17sm2` without its step rule (a walking pawn's height change over 4 uu was shown at
  once, which also snapped late jump and dodge starts); sets `review-std2-sm3` and `review-std2-sm3hit`, pinned in
  `/srv/ut-netbench-tru17sm3/System`.
- `TAMv45_Alpha__tru17sm4`: as `tru17sm3`, a correction measured against the position before or after the pawn's
  physics step, whichever is nearer (in the air the step can come after PostNetReceive), and Tick looks for one too;
  sets `review-std2-sm4` and `review-std2-sm4hit`, pinned in `/srv/ut-netbench-tru17sm4/System`.
- `TAMv45_Alpha__tru18gs104` and `TAMv45_Alpha__tru18sm`: TRUnet v18 at game speed 1.04 with its proxy smoothing off (as
  released) and on (0.04 s), the same files; sets `review-ride-v18` (lifts, jump pads), `review-std2-v18` (movement),
  `review-std2-v18hit` (hit registration); `review-std2-v17v18` compares v17 with v18, smoothing off.
- `TAMv45_Alpha__tru19t62gs104`: test build t62 of TRUnet 1.9 (`TruLiftRider`: players on lifts), otherwise as `tru18gs104`;
  set `review-ride2-v19`, pinned in `/srv/ut-netbench-tru19t62gs104/System`.
- `TRUUTComp_t64`: test build t64 of TRUnet 1.10 (UTComp V35) in our UTComp fork, `/srv/ut-build-trunet20t64/System`; set
  `review-std2-v20` against `TRUUTComp_v22` (1.9). `__lift0` turns the lift fix off (`review-ride2-v20lift`), `__v35on` turns the
  optional V35 parts on (`review-std2-v20on`). These three run as mutators (90 Hz), not in TUS.
- `TRUUTComp_t66`: t64 with exact launch speeds of arcing shots and Link plasma, `/srv/ut-build-trunet20t66/System`; set
  `review-std2-v20arc` against t64.
- `TRUUTComp_t67`: t66 with review fixes, `/srv/ut-build-trunet20t67/System`; `__nmd7` sends moves more often
  (`NetMoveDelta=0.007`), set `review-std2-v20nmd`: position jumps with jitter.
- `TRUUTComp_t68`: release candidate of 1.10, t67 with smooth dodges in the fork, `/srv/ut-build-trunet20t68/System`; set
  `review-std2-v20rc` against 1.9; `__nmd11` with the stock `NetMoveDelta` 0.011, set `review-std2-v20rate`.
- `TRUUTComp_v23`: TRUnet 1.10 as released, `/srv/ut-build-trunet20/System`. `TAMv45_Alpha__tru20gs104`: the same core in TUS
  TAM, otherwise as `tru18gs104`; sets `review-std2-v20tus` and `-v20tus2` against 1.8, pinned in `/srv/ut-netbench-tru20gs104/System`.
- `TRUUTComp_v24`: TRUnet 1.11 as released, `/srv/ut-build-trunet21/System`; set `review-std2-v21` against 1.10.
  `TAMv45_Alpha__tru21gs104`: the same core in TUS TAM, the files of the 1.11 package for TUS, otherwise as `tru20gs104`; set
  `review-std2-v21tus` against 1.10, pinned in `/srv/ut-netbench-tru21gs104/System`.
- The package is never put on the public redirect. Place it by hand in `/srv/ut-build-thirdparty/System/` on the bench
  host; run.sh copies it to the client once and skips the copy while its sha256 matches.

| Files | Netcode |
|---|---|
| `TAMv45_Alpha.server.ini`, `TAMv45_Alpha.system/NewNetSettings.ini`, `TAMv45_Alpha__{legacy,softmax,clamp,clampultra}.ini` | TUS "TAM v4.5" (`TAMv45_Alpha.ReTAM`, package of 19 Nov 2026, sha256 `1583dbc8…`). The variant sets the client's `[TAMv45_Alpha.RePlayer] NetcodeMode` (0 Legacy, 1 Softmax, 2 Clamp, 3 Clamp Ultra), which `RePlayer` sends to the server (`RePRI.NetCodeMode`); the LG, Shock, Link, Minigun and Flak use it. `NewNetSettings.ini` holds TUS's own Softmax values as supplied by the TUS admins on 15 Dec 2026. `server.ini` only turns off the camping check (it would punish the still shooter; it does not touch hit registration). A new player's config defaults to `NetcodeMode=0` (Legacy). `TAMv45_Alpha.with` loads the diagnostic mutator `TRUNetBenchTusProbe.NBTusProbe` (source in `tools/netbench/TRUNetBenchTusProbe`, built into `/srv/ut-build-tusprobe`), which logs every player's server-side `RePRI.NetCodeMode` every 2 s as `NBTUSMODE` lines in the server log. Pilot of 15 Dec 2026: ReTAM starts, the human target and log pairing work, and the server read the shooter's mode as 1, 0, 2 and 3 for the four variants. |

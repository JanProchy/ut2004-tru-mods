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
Each file starts with the marker line `; netbench variant`; server-bench.sh removes a marked file before the next run.

## Companion mutators

`netcodes/<Package>.with` lists mutators (`Package.Class`, one per line, `#` comments) that a netcode needs next to
it, e.g. the UTComp it is built on. server-bench.sh installs their packages (same lookup as the netcode's), adds
them to ServerPackages before it and puts them in front of it in the mutator list; run.sh copies them to the client.
A bare `Package` line is a package they need without a mutator of its own. A variant can have its own list,
`netcodes/<Package>__<variant>.with`, used instead of the package's.

| File | Netcode |
|---|---|
| `NetcodePlus_WS34.with` | NetcodePlus (UFC servers), built from source against WSUTComp V34 (`mod/netcodeplus/build.sh`), runs next to `WSUTComp_V34.MutUTComp` and turns its NewNet off |
| `TAMv45_Alpha__tushex.with`, `TAMv45_Alpha__tushex.ini` | TUSHexedNET (`mod/tus-hexednet`): HexedNET as a fifth choice in TUS TAM's netcode menu. The list loads the package `TUSHexedNET` and the mutator `TUSNetSelect.MutTUSChoice` next to the TUS probe; the variant file sets the client's saved choice (`[TUSNetSelect.NetChoice] bPreferHex=True`). The bench hands out weapons with `GiveWeapon`, which the module maps to HexedNET's. Measured in std2 only |
| `TAMv45_Alpha__tustru.with`, `TAMv45_Alpha__tustru.ini` | TUSTRUnet (std1 and std2): select TRUnet with `bPreferTru=True`, `bPreferHex=False`. Install the matching `TUSHexedNET.u`, `TUSTruNet.u` and six-choice `TUSNetSelect.u` together in `/srv/ut-netbench-tustru/System/` outside the newest-build lookup so the original TUSHexedNET benchmark keeps its five-choice selector. |

## Game-type netcodes (`mode game`)

Some netcodes are built into a whole game type rather than a mutator, so they cannot run inside the bench's DeathMatch.
`server-bench.sh start game <Package.GameClass>[__<variant>] <bench package> …` starts that game type with only the
bench mutator (`NBMut`) added. For package `<Package>`:

- `<Package>.server.ini` is appended to the bench server ini (the game type's own settings, kept to what a two-player
  bench match needs);
- `<Package>.system/*.ini` are copied to the instance's `System` (config files the game type reads by name);
- `<Package>__<variant>.ini` is a **client** setting here: run.sh appends it to the bench client's `BenchUser.ini`.
- The package is never put on the public redirect. Place it by hand in `/srv/ut-build-thirdparty/System/` on the bench
  host; run.sh copies it to the client once and skips the copy while its sha256 matches.

| Files | Netcode |
|---|---|
| `TAMv45_Alpha.server.ini`, `TAMv45_Alpha.system/NewNetSettings.ini`, `TAMv45_Alpha__{legacy,softmax,clamp,clampultra}.ini` | TUS "TAM v4.5" (`TAMv45_Alpha.ReTAM`, package of 19 Nov 2026, sha256 `1583dbc8…`). The variant sets the client's `[TAMv45_Alpha.RePlayer] NetcodeMode` (0 Legacy, 1 Softmax, 2 Clamp, 3 Clamp Ultra), which `RePlayer` sends to the server (`RePRI.NetCodeMode`); the LG, Shock, Link, Minigun and Flak use it. `NewNetSettings.ini` holds TUS's own Softmax values as supplied by the TUS admins on 15 Dec 2026. `server.ini` only turns off the camping check (it would punish the still shooter; it does not touch hit registration). A new player's config defaults to `NetcodeMode=0` (Legacy). `TAMv45_Alpha.with` loads the diagnostic mutator `TRUNetBenchTusProbe.NBTusProbe` (source in `tools/netbench/TRUNetBenchTusProbe`, built into `/srv/ut-build-tusprobe`), which logs every player's server-side `RePRI.NetCodeMode` every 2 s as `NBTUSMODE` lines in the server log. Pilot of 15 Dec 2026: ReTAM starts, the human target and log pairing work, and the server read the shooter's mode as 1, 0, 2 and 3 for the four variants. |

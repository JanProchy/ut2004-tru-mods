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

| File | Netcode |
|---|---|
| `NetcodePlus_WS34.with` | NetcodePlus (UFC servers), built from source against WSUTComp V34 (`mod/netcodeplus/build.sh`), runs next to `WSUTComp_V34.MutUTComp` and turns its NewNet off |

# Netcode config variants

A netcode given as `Package.MutatorClass__<variant>` (scenario file, ut-admin, `PU=`) runs the mutator
`Package.MutatorClass` with `netcodes/Package__<variant>.ini` installed as the package's own config file
(`System/Package.ini` on the bench instance). Used for packages that keep their settings in their own ini
(`Config(Package)`) and have modes worth comparing. Results are keyed `Package__<variant>`.

| File | Netcode |
|---|---|
| `UTCompv51__hr5.ini` | UTCompv51, `HRFixLevel=5`: client hit claims checked against server history (body and head) |
Each file starts with the marker line `; netbench variant`; server-bench.sh removes a marked file before the next run.

## Companion mutators

`netcodes/<Package>.with` lists mutators (`Package.Class`, one per line, `#` comments) that a netcode needs next to
it, e.g. the UTComp it is built on. server-bench.sh installs their packages (same lookup as the netcode's), adds
them to ServerPackages before it and puts them in front of it in the mutator list; run.sh copies them to the client.

| File | Netcode |
|---|---|
| `NetcodePlus.with` | NetcodePlus (UFC servers) runs on WSUTComp V23 (`WSUTComp_V23.MutUTComp`) and turns its NewNet off |

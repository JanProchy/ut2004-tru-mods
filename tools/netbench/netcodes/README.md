# Netcode config variants

A netcode given as `Package.MutatorClass__<variant>` (scenario file, ut-admin, `PU=`) runs the mutator
`Package.MutatorClass` with `netcodes/Package__<variant>.ini` installed as the package's own config file
(`System/Package.ini` on the bench instance). Used for packages that keep their settings in their own ini
(`Config(Package)`) and have modes worth comparing. Results are keyed `Package__<variant>`.

| File | Netcode |
|---|---|
| `UTCompv51__hr5.ini` | UTCompv51, `HRFixLevel=5`: client hit claims checked against server history (body and head) |
Each file starts with the marker line `; netbench variant`; server-bench.sh removes a marked file before the next run.

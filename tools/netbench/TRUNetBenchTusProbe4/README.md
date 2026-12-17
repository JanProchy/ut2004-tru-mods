# TUS round start telemetry for the DM-NetBench pilot

This server-side build preserves the timing and shot counters of probe 3. On the pilot the
countdown could start at four, be shortened to one and reach zero in the same Tick. Checking
only the previous Tick then missed the live transition. Version 4 also remembers the value
before the timer step. It emits one live event when either value was positive and the final
count is zero. The normal analyzer still rejects missing starts, pre-live shots and restarts.

Build as a separate package and use `TRUNetBenchTusProbe4.NBTusProbe` in the pilot copy of
`netcodes/TAMv45_Alpha.with`. The standard suite retains its original companion package.

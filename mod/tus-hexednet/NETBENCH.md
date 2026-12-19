# Choosing a TUS candidate

[NetBench export](https://therealunreal.net/netcode/netbench.json), 2026-12-19 00:28 UTC, schema 2, scoring 1.7.0. The tables of this section describe the reference packages. The first rows of TUSHexedNET itself are at the end.

The 90 Hz std1 core ran on DM-Rankin at 248–250 observed client FPS. TUS used the original TAMv45_Alpha game type on Dec 16. MiAHexedNET and TRUnet ran Dec 15 in the benchmark game, 84 standard lag rows per package. The separate cal7 Network work used four connections per cell. The [TUS study](../../docs/netbench/tus-original.md) supersedes the earlier WSUTComp formula comparisons. The full 13-package export and the archived cell counts agree for the retained Network profiles.

| Reference | Damage lost, % (95% range, attempts) | Ghost hits, % (95% range, attempts) | Lightning body misses, nominal 150 ms, % (95% range, attempts) |
|---|---|---|---|
| TUS Legacy | 7.71 (7.05–8.43, 7031) | 3.46 (2.57–4.63, 1237) | 38.75 (34.50–43.18, 480) |
| TUS Softmax | 7.37 (6.78–8.00, 7030) | 2.37 (1.26–4.40, 1257) | 45.42 (41.02–49.89, 480) |
| MiAHexedNET | 4.95 (4.47–5.49, 7054) | 0.30 (0.11–0.79, 1264) | 0.64 (0.22–1.85, 472) |
| TRUnet | 0.91 (0.72–1.16, 7121) | 0.15 (0.04–0.56, 1253) | 0.62 (0.21–1.82, 480) |

At nominal 100 ms Legacy and MiA overlap. At 150 ms, 20 of Legacy's 186 misses had partial damage records below the 50-point cutoff. The other 166 dealt no damage. TUS's 100 ms history is a plausible contributor. The comparison does not isolate its effect. Both Clamp modes also show substantially more ghost hits. Avoid carrying over the TUS buffer formulas.

## Trade-offs

- Use the timing-fixed standalone HexedNET as the reference. It bounds compensation after delayed fire, rejects stale ping replies and maintains its own history. Keep projectile compensation separate. HexedNET v10 and MiA overlap on core damage and ghost rates. The comparison cannot isolate the 200 Hz collision setting from upstream changes.
- Limit how much a client claim can influence the result. In the scripted body-claim test MiA registered 38.9% (31.6–46.7, 157 pairs), Legacy 14.2% (9.6–20.6, 155), Stock 17.2% (12.1–23.9, 157). Moving targets cause hits even on Stock. These are synthetic outcomes, separate from honest ghost hits. TRUnet has a clear damage advantage, but its head-claim rate is 13.7% (9.2–19.8, 161) versus MiA's 1.9% (0.6–5.4, 158). Avoid importing head tolerances or F51 client hit acceptance without independent validation.
- A 20 ms spike tolerance was tried in a smoke test only. It narrows the search in ReconTrace and could lose hits with jitter. Only 45 ms has MiA data, so 45 is the default.
- Movement correction intervals overlap. Keep the TUS controller. The weapons study flags Shock near misses, Flak projectile divergence, Link secondary and self-knockback among MiA's weaker cases. Recheck these separately from Lightning. Shield has no HexedNET replacement.
- The December timing audits found stalls and shooter resets. Prefer the calibrated, repeated Network cells over single joins. The [DM-NetBench retest](../../docs/netbench/retest-dm-netbench.md) was incomplete at export (MiA 122/165, Legacy 128/165). The 120 Hz pilot and v20 fleet study cannot establish behavior on a populated TUS server.

## Before choosing a live profile

Compare Legacy, Softmax and TUSHexedNET on the same TAM binary, map and network draws. Use the [cal7 checks](../../docs/netbench/network-cal7.md) for movement, pacing, ping, loss and resets. Verify active package and fire classes rather than the old player mode for the external module. Repeat at 90 Hz and the actual server tick separately. Retain all connections and partial damage records. Check honest body/head losses, ghost hits, false client claims, projectiles, round resets and server tick under load. No production change follows from a smoke test.

## TUSHexedNET, first rows

Bench 4, 19 Dec 2026: std2 rows with a Lightning Gun, both players moving, both on the same impaired link, 240 s,
90 Hz, DM-NetBench, one run per row. Link "jit" is 25 ms ± 8 ms with 0.5 % loss, "bad" is 30 ms ± 15 ms with 1 % loss
(added one way, measured ping about 40 ms). The other packages are the same rows from the 17 Dec re-test.

| Row (seed 1) | TUSHexedNET | MiAHexedNET | HexedNET v10 | TUS Legacy | TUS Softmax |
|---|---|---|---|---|---|
| body, jit: unregistered % | 0.0 (0/160) | – | – | 0.6 | – |
| body, bad: unregistered % | 0.6 (1/160) | 0.0 | 0.0 | 0.0 | 1.2 |
| head, jit: unregistered % | 1.2 | 0.6 | 1.3 | 9.3 | 6.2 |
| head, jit: headshots lost % | 28.1 | 19.2 | 18.4 | 21.7 | 24.2 |
| head, bad: unregistered % | 0.6 | 1.3 | 0.0 | 6.9 | 6.2 |
| head, bad: headshots lost % | 24.4 | 20.0 | 27.1 | 34.4 | 22.5 |

One run of about 160 shots has a 95 % range of roughly ± 7 points on the headshot rows, so these only show that
TUSHexedNET behaves like the other HexedNET builds. They do not rank it.

The one unregistered body hit on the bad link was shot 1, in two runs out of two. It was the upstream first-shot bug
fixed by `patches/first-shot-client.patch`. These rows were measured before that patch.

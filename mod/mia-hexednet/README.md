# MiAHexedNET (bench-only)

## Current: MiA's own package, 22 December 2026

The lineup entry is `HexedNET__mia` (`HexedNET.MutHexedNET__mia`): the `HexedNET.u` MiA supplied, not a build of ours.

- `HexedNET.u` sha256 `ba26b4a9ec4f1050e05b7c792672472b8956762e28a08cea35810645848c2f92`. The script of all 66 classes
  equals MariosK145/HexedNET `hit-registration-timing` at 15a1f2fe (the last commit that changes `Classes`; the branch
  head is bbc63912).
- Settings: `tools/netbench/netcodes/HexedNET__mia.ini`, as MiA supplied them. The package's own defaults differ
  (ping frequency, rewind limits, tolerances, historical headshots off).
- Bench host: `/srv/ut-netbench-mia/System` holds `HexedNET.u`, `.ucl`, `.int` and `SHA256SUMS`, so no other build of
  the common name `HexedNET` can be measured in its place. No `.u.uz2` there: it is not offered on our redirect.

A newer MiA package keeps the name `HexedNET`: replace the pinned files, `SHA256SUMS` and the ini, then set `since` and
remove `was` in the lineup entry.

Everything below is the previous entry (`MiAHexedNET`), built by us until 22 December 2026.

Standalone HexedNET from [MariosK145/HexedNET (`hit-registration-timing`)](https://github.com/MariosK145/HexedNET/tree/hit-registration-timing) compiled with MiA's server configuration (verified on `ut2004://37.187.146.47:5777`, where MiA runs `MiAStandaloneNet.u` + `MiA3SPNNetBridge.u`).

## Build

```bash
git clone -b hit-registration-timing https://github.com/MariosK145/HexedNET.git /tmp/mia-hexednet-src
ssh ut2004 'rm -rf /tmp/mia-hexednet-src && mkdir -p /tmp/mia-hexednet-src'
scp -r /tmp/mia-hexednet-src/Classes mod/mia-hexednet/build.sh ut2004:/tmp/mia-hexednet-src/
ssh ut2004 'sudo bash /tmp/mia-hexednet-src/build.sh /tmp/mia-hexednet-src MiAHexedNET'
```

`build.sh` compiles in `/srv/ut-build-mia-hexednet` and does not touch `/opt/ut2004`. `server-bench.sh` picks up the newest `/srv/ut-build-*/System/MiAHexedNET.u` automatically. Mutator: `MiAHexedNET.MutHexedNET`, lineup key: `MiAHexedNET`.

`build.sh` removes the previous build directory first: copy `MiAHexedNET.*` elsewhere to keep the old package. A rebuild keeps the package name, so set `"since"` in the lineup entry and queue the whole suite (docs/netbench/universal-benchmark.md, "A new netcode version"). `server-bench.sh` installs the new `.u` into the bench instance and its `.u.uz2` into the redirect on the next run, and `run.sh` copies the instance's `.u` to the bench client before every run, so no old copy stays in use.

## Builds

| Date | Branch, commit | `MiAHexedNET.u` sha256 |
|---|---|---|
| 2026-12-12 | `standalone-restoration` 19463415 | `c13fd45fd79860e84846805737011b82c4ee0577179412e126d176065a335f2d` |
| 2026-12-15 | `hit-registration-timing` 97f5a435 | `d54bbfa201885d8783af21ed41190abdbf786b66b18fe1164212485d55021c7f` |

`hit-registration-timing` over `standalone-restoration` (7 commits):

- Rewind stays within `LagCompensationLimit` / `ProjectileCompensationLimit` after the RTT-deviation and fire-delay adjustments; the measured RTT is never negative.
- A boosted (BAS) shot the server had to postpone until its fire timer allowed it is rewound by that wait as well.
- With forced start-fire RPCs the server stops each boosted shot as soon as it starts, so a late client stop cannot cause an extra server shot with stale aim.
- Out-of-order ping replies and invalid timing statistics are ignored.
- An exact history snapshot also updates the cached crouch posture.
- New settings, left at the branch defaults: `bNotifyRejectedHits=true` with `RejectedHitNoticeInterval=3.0` (the shooter sees "Unstable connection detected" when a boosted origin/aim or a client-reported target is rejected) and `bLogReconciliation` (off; per-shot diagnostics).

## MiA server settings baked into `MutHexedNET`

| Setting | Value | Upstream default |
|---|---|---|
| `PingFrequency` | `2.0` | `2.0` |
| `LagCompensationLimit` | `300` | `300` |
| `ProjectileCompensationLimit` | `75` | `75` |
| `MaxCollisionCheckRate` | `200` | `120` |
| `LocationErrorTolerance` | `36` | `36` |
| `AngleErrorTolerance` | `-0.5` | `-0.5` |
| `bForceStartFireRPCs` | `true` | `true` |
| `bClientSideCollisions` | `true` | `true` |
| `PingSpikeTolerance` | `45` | `48` |
| `bRubberbandingFix` | `false` | `false` |
| `bLinkMeshes` | `true` | `true` |

The settings were verified on MiA's server for the `standalone-restoration` build; whether MiA runs `hit-registration-timing` is not verified.

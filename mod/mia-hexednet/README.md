# MiAHexedNET (bench-only)

Standalone HexedNET from [MariosK145/HexedNET (`standalone-restoration`)](https://github.com/MariosK145/HexedNET/tree/standalone-restoration) compiled with MiA's server configuration (verified on `ut2004://37.187.146.47:5777`, where MiA runs `MiAStandaloneNet.u` + `MiA3SPNNetBridge.u`).

## Build

```bash
git clone -b standalone-restoration https://github.com/MariosK145/HexedNET.git /tmp/mia-hexednet-src
ssh ut2004 'rm -rf /tmp/mia-hexednet-src && mkdir -p /tmp/mia-hexednet-src'
scp -r /tmp/mia-hexednet-src/Classes mod/mia-hexednet/build.sh ut2004:/tmp/mia-hexednet-src/
ssh ut2004 'sudo bash /tmp/mia-hexednet-src/build.sh /tmp/mia-hexednet-src MiAHexedNET'
```

`build.sh` compiles in `/srv/ut-build-mia-hexednet` and does not touch `/opt/ut2004`. `server-bench.sh` picks up the newest `/srv/ut-build-*/System/MiAHexedNET.u` automatically. Mutator: `MiAHexedNET.MutHexedNET`, lineup key: `MiAHexedNET`.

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

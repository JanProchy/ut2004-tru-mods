# TUSHexedNET

Adds [HexedNET](https://github.com/MariosK145/HexedNET) to TUS TAM as a fifth netcode mode. Each player picks it in
**F7 → NetCodeSettings → Netcode Mode → TUSHexedNET**. The four TUS modes stay as they are, and a player who never
picks the new mode plays exactly as before.

`TAMv45_Alpha.u` is not modified or rebuilt. Two extra packages do the work:

| Package | What it is | Changes when |
|---|---|---|
| `TUSHexedNET.u` | HexedNET at the commit in `upstream.rev`, plus `patches/` | HexedNET is updated |
| `TUSNetSelect.u` | the menu entry and the per-player weapon choice (`selector/`) | TAM or HexedNET is updated |

## Install

Needs the TAM build of 19 November 2026 (SHA-256 `1583dbc8…f7c786`) and `EnableNewNet=True` in `[TAMv45_Alpha.ReTAM]`.

1. Copy `TUSHexedNET.u`, `TUSNetSelect.u` and `TUSNetSelect.ucl` to `System/`.
2. Copy `TUSHexedNET.u.uz2` and `TUSNetSelect.u.uz2` to the redirect.
3. Add `?mutator=TUSNetSelect.MutTUSChoice` to the start URL, and the same mutator to map voting.
4. Restart. The server log says `TUSHexedNET is selectable in the netcode menu, spike tolerance 45`.

`ServerPackages` needs no change. Settings are optional: see `TUSHexedNET.ini`.

To remove it, take the mutator out of the URL and the voting and restart.

## How it works

- The server keeps the position history of every player for both netcodes, so any mix of modes can hit each other.
- A player's mode is decided by the weapons they spawn with: TUS weapons or HexedNET weapons. A change in the menu
  therefore applies at the next spawn. HexedNET has no Shield Gun, so that one is always TUS's.
- The choice is saved on the client in `User.ini` under `[TUSNetSelect.NetChoice]`, not in TAM's own mode number:
  TAM resets a saved mode above 3. TAM's mode is kept and used again after leaving HexedNET.
- A new player's choice reaches the server a moment after joining. If they spawned first, their weapons are swapped
  once when it arrives.

## Defaults

`PingSpikeTolerance=45` and `MaxCollisionCheckRate=200`, the values of the MiA server, because that is the HexedNET
setup NetBench measured. Everything else is HexedNET's own default. [NETBENCH.md](NETBENCH.md) has the numbers.

## Build

Linux, Git, Python 3 and a clean UT2004 with the OldUnreal 3374 patch.

```bash
export UT2004_HOME=/path/to/UT2004
./build.sh /path/to/TAMv45_Alpha.u        # also accepts the cache .uxx file
./test/menu.sh /path/to/TAMv45_Alpha.u
```

`build.sh` writes the packages and `TUSHexedNET.tar.gz` (binaries, sources, license) to `dist/`. Every build gives
the packages a new identity, so always replace `System/` and redirect files together.

`test/menu.sh` starts a local server and two headless clients. They open the real menu, pick different modes, and
the test checks the menu, the weapons each got, a lag compensated Lightning Gun shot and the saved choice. It needs
a working client key and `tools/netbench/setup-client.py` from this repository. A failed run leaves its temporary
install, key included, in the directory it prints: delete it afterwards.

## Updating HexedNET

1. Read the upstream changes, then put the new commit id into `upstream.rev`.
2. Run `build.sh`. If a file in `patches/` no longer applies, the build stops: upstream changed that code, so check
   whether the patch is still needed and fix or delete it.
3. Run `test/menu.sh`, then replace both packages on the server and the redirect.

Compare HexedNET's defaults when updating, mainly `LagCompensationLimit` (300 ms), `ProjectileCompensationLimit`
(75 ms), `bForceStartFireRPCs`, `bClientSideCollisions` and `bRubberbandingFix` (off, and it would not apply to
TAM's player class anyway).

## Updating TAM

`selector/` uses TAM's menu (`Menu_Menu3SPN`, `Menu_TabNetcode`), pawn (`AMPawn`) and player (`AMPlayer`), so it is
compiled against one exact TAM build. For a new build, check those classes still fit, change `tam_sha` in
`build.sh`, rebuild and run the test.

## Patches

`patches/first-shot-client.patch`: on a slow link the first shot after joining was sent without a timestamp and
could miss. Worth sending upstream.

## Limits

- Reconstructed from public HexedNET code and the settings seen on MiA. Their own integration is not public.
- HexedNET weapons use the stock damage types and effects, so some TUS-specific effects differ.
- Dedicated servers only: HexedNET does not start in a standalone game, and a listen server's host gets no menu entry.
- Only weapons a player spawns with or is handed are HexedNET's. Weapon bases, pickups and lockers of a map stay
  as they are for everyone, so a weapon picked up there uses the TUS netcode.
- Measured with two players only. Server load with a full server, awards, damage statistics and spectators were
  not tested in real play.

HexedNET is GPLv3: pass `LICENSE`, `HexedNET.tar.gz` and these sources on with the binaries. TAM is not included.

# TUS Netcode Selector: HexedNET and TRUnet

Each player can choose **HexedNET** or **TRUnet** in **F7 → NetCodeSettings → Netcode Mode**
alongside the four original TUS modes. The default remains TUS.

`TAMv45_Alpha.u` is not modified or rebuilt. Three extra packages do the work:

| Package | What it is | Changes when |
|---|---|---|
| `TUSHexedNET.u` | HexedNET at the commit in `upstream.rev`, plus `patches/` and server shot callbacks | HexedNET or the callbacks change |
| `TRUnet.u` | the shared TRUnet core from [`../trunet`](../trunet/README.md), the same file every bundle ships | TRUnet is updated |
| `TUSNetSelect.u` | menu, controller, pawn and per-player weapon choice | TAM or either core is updated |

## Install

Needs the TAM build of 19 November 2026 (SHA-256 `1583dbc8…f7c786`) and `EnableNewNet=True` in `[TAMv45_Alpha.ReTAM]`.

For normal enemy knockback, set `EnemyBoost=1.0` in that same section of the active server INI.
ReTAM defaults to zero, which suppresses enemy weapon momentum across all netcode modes.

1. Copy `TUSHexedNET.u`, `TRUnet.u`, `TUSNetSelect.u` and `TUSNetSelect.ucl` to `System/`.
2. Copy all three `.u.uz2` files to the redirect.
3. Add `?mutator=TUSNetSelect.MutTUSChoice` to the start URL, and the same mutator to map voting.
4. Restart. The server log says `TUSHexedNET and TRUnet are selectable, HexedNET time search 20 ms`.

`ServerPackages` needs no change. Settings are optional: see `TUSHexedNET.ini`.

TRUnet Shock Cores keep the instant local preview. Each new shot retires any
unmatched local preview so it cannot displace the next core. When the matching server core
arrives, the client blends to its replicated path without adding another ping offset.
Unmatched cores keep the v15 fallback. Neither server projectile physics nor damage changes.

Since RC2, `bPreserveCoreLead=True` is the default in `[TUSNetSelect.MutTUSChoice]`.
An explicit `False` in an older INI overrides this. The new timing keeps the shooter's measured forward preview lead (up to
200 ms of travel) while correcting sideways drift. It does not advance other
players' cores. The trade-off is that the local core can travel beyond the
server impact while waiting for removal. Set it to `False` and
restart to return to RC1-core1 timing without changing packages.

`TruShieldAutoFireTestFreq=0` in `[TUSNetSelect.MutTUSChoice]` keeps TAM's Shield Gun for TRUnet players as it is: the
server checks every 0.15 s whether a charging shield touches an enemy and releases it. UTComp runs that check every
0.05 s with its enhanced netcode, so TRUnet in UTComp releases on a fast target that TAM's slower check misses
(NetBench `w-shield-body-bad`, target at full speed: 11.1 % of shield shots without damage in TUS, 0.8 % in UTComp).
`0.05` gives TRUnet players UTComp's rate (recommended); TUS and HexedNET players keep 0.15.

`bLimitGroundHeadHeight=False` in `[TUSNetSelect.MutTUSChoice]` keeps the v15 Lightning
Gun headshot rules. Set it to `True` on the server to limit the vertical component of
the extra headshot tolerance to one scaled head radius on walking targets. This
experimental setting reduced false head awards but may reject some genuine ones.
It does not change stock-confirmed heads, airborne tolerance or the classic sniper.

`GroundHeadDrop=0` keeps the v15 rule too. A value above 0 limits only the part of the extra
Lightning Gun and Classic Sniper headshot tolerance below the head centre on walking targets, in
head radii; `1.0` (recommended) is the bottom of the server's head sphere. A lying client claims a
headshot for a body hit just below the head, while most honest headshots that need the tolerance
pass at or above the bottom of the head, so this rejects fake headshots at a smaller cost than
`bLimitGroundHeadHeight`
(`tools/netbench/studies/trust-head/README.md`).

`WalkClaimZone=0` keeps the v15 rule as well. A value above 0 applies to a walking target that the server's rewound
trace missed: a hit that the time search (`FIX`) or the near-miss tolerance (`TOL`) finds counts only within that many
uu of the top of the target's collision cylinder. `30` is recommended. Honest shots that need these steps on a walking
target pass at head height. A lying client's claim beside the target passes at chest height. The rule applies to the
Lightning Gun, Classic Sniper and Shock beams (`tools/netbench/studies/trust-body/README.md`).

`ProxySmoothTime=0` in `[TUSNetSelect.NetChoice]` of a client's `User.ini` (new in 1.8, off by default, not in the
menu) spreads another player's network correction over that many seconds instead of showing it at once. TUS serves
client moves as they arrive, so other players jump by 6 to 12 uu and start dodges late. NetBench at 75 Hz and game
speed 1.04, `0.04` against `0` (sets `review-std2-sm4` and `review-std2-sm4hit`, build `tru17sm4`): 0.24 to 0.41
times the snaps and at most 20 uu instead of 58, body hits equivalent, but lost headshots +1.3 percentage points
(95 % interval +0.1 to +2.5), not settled. Keep it at 0 until that is explained. Players on lifts are not smoothed;
jump pads and lifts are not measured.

To remove it, take the mutator out of the URL and the voting and restart.

## How it works

- The server tracks every pawn for all three netcode families. The weapons issued at spawn select the shot protocol.
  Switching families applies at the next spawn. The Shield Gun stays TUS's.
- Both external weapon sets report shots to TAM's `AwardPRI` through the selector. F3 uses TAM's own hit
  counters and accuracy calculation. A Shock Combo replaces the triggering beam and, for an own combo,
  the core. Client predictions do not count as shots.
- The choice is saved on the client in `User.ini` under `[TUSNetSelect.NetChoice]`, not in TAM's own mode number:
  TAM resets a saved mode above 3. Existing `bPreferHex` preferences are retained; `bPreferTru` selects TRUnet.
- What each player last played with is also written on the server, for counting: a section `[<id hash> NetRecord]` with
  `Netcode` and `LastPlayed` in TAM's `TAMv45PlayerSettings.ini` (`selector/NetRecord.uc`), and one log line per
  player and map, `TUSNET netcode id=... netcode=... name=...`. TAM's own sections are not touched. Both are written
  when the player leaves or the map changes, so a stopped server loses the players still on it. A player who only
  watched has no record. "Enable Netcode" off is not visible to the server: such a player counts as the saved TAM mode.
  A mode picked while dead does not count until the next spawn. `PROBE_RECORD=1 test/menu.sh` checks it.
- `Netcodes=` is enforced by the server for TRUnet and HexedNET only. TAM handles its own modes, and turning "Enable
  Netcode" off always gives TAM's weapons.
- Shock beam statistics leave out a beam that hit the shooter's own core on the shooter's screen. One that hit somebody
  else's core there and nothing on the server counts as `MISS`.
- A new player's choice reaches the server a moment after joining. If they spawned first, their weapons are swapped
  once when it arrives.
- `ChoicePlayer` uses the V34 server movement path with the stock correction threshold. Each recovered and current
  move is bracketed separately, in `ServerMove` and in `UTComp_ServerMove`, the function TAM's clients actually send
  their moves with (`RePlayer`, `UseNetUpdateRate`). Before 21 Dec 2026 only `ServerMove` was bracketed, so no push
  was ever kept on a real client's move (NetBench `w-rocket-knock`: 46 of 46 own-move pushes lost, v15 in UTComp 0 of 49). The v15 velocity correction only records pushes during TRUnet projectile contacts. The correction applies to every target the push hits, whatever netcode that player chose: a TUS or HexedNET player hit by a TRUnet rocket during their own move keeps the push too.
  It does not add momentum if TAM suppressed it. UTComp's menus, team colours and awards are not installed.
- A Shock Combo costs TRUnet and HexedNET players TAM's 2 cores, not stock's 3: `MutTUSChoice` copies TAM's
  `ComboAmmoCost` to their projectiles at server start (log `TUSNET comboAmmoCost=2`). `ShockComboCost` in
  `[TUSNetSelect.MutTUSChoice]` sets another cost for every netcode, TAM's own included (0 keeps TAM's). The other
  gameplay defaults of the weapons in TAM's loadout already match TAM's.
- TRUnet players keep TAM's career looks (`selector/TUSLook.uc`, the core's `TruLook`): gold, silver and bronze
  Shock Rifle and Lightning Gun, white Bio Rifle, from the counters on `RePRI` with TAM's thresholds. TAM's own
  attachments, `TierShockCombo`, `TierShockBall` and textures are used; only TAM's first person `Apply*` code is
  copied, because it lives in TAM's weapons. The black Shield Gun is TAM's own weapon for every netcode.
  HexedNET weapons keep the stock look.
- `selector/NetPage.uc` replaces TAM's list and text on F7 > NetCodeSettings. TAM's own controls keep working unseen:
  its list saves TAM's modes, and its "Enable Netcode" switch leaves the Extra tab and is worked from our page.
  Off means no lag compensation for anybody: TAM's switch acts on TAM's weapons only, so without it every player
  gets those from the next spawn on, whatever netcode is chosen.
- `Netcodes=` in `TUSHexedNET.ini` lists what players can choose, empty for everything. A saved choice that is
  missing is kept: the player meanwhile gets the saved TAM mode, else Legacy, is told so in the chat and sees it on
  the page. This also covers a netcode that a later package no longer knows, by its saved name (`Preferred`).
  Two switches (`bPreferTru`, `bPreferHex`) stay as they were, so older builds of this package read the same settings.
- While the F7 menu is open, on any tab, the client sends about ten small unreliable messages a second to measure the line. The clocks of
  client and server are not in step, so how a round trip splits into up and down cannot be measured. How much each
  direction varies (jitter) and loses can, over the last 60 answers. The wait for the next server tick or frame is
  taken off the jitter (`NetChoice.Spread`); at a low server tick rate the value is rough.
- "Copy NetBench link" puts https://therealunreal.net/netcode/ into the clipboard. It does not open the web browser:
  on Linux the engine's `LaunchURL` quits the game first.
- "Your hitscan" shows the verdicts for the Shock beam and the Lightning Gun (`NewNet_PRI`), those of the netcode in
  use. "Copy report" puts the settings, the line, the verdicts of TRUnet and HexedNET and the latest unregs into the
  clipboard. HexedNET's verdicts come from `MutTUSChoice.ReconTrace`. It does not tell a hit by tolerance or a lost
  headshot apart, so those lines are missing.
- "Stopped by a projectile" are Lightning Gun shots that ended on one on the shooter's screen and did not hit on the
  server. Next to a player the bolt looks like a hit that did not count. `CORE` is a shock core, `BLOCK` another one with
  `bProjTarget` and a size: bio goop on a surface, a translocator beacon, a Redeemer missile. Rockets, grenades, link
  plasma, flak chunks, flying bio and dropped weapons do not stop a shot, nor does a flak shell (its size is 0). For HexedNET a `BLOCK` that only the shooter saw counts as `MISS`: the
  client's reference to such a projectile does not reach the server.
- FPS and net updates (the packets of moves the client sends) are measured in play, not in menus (`NetChoice.Meter`):
  the average and the worst full second of the map. More can go out than TAM's setting says: `RePlayer` counts the pause in
  game time, and a held back move that cannot be merged with the next one leaves with it at once. The server tick rate is the current one, the report adds average and worst.

## Defaults

HexedNET is commit `15a1f2f` of 22 December 2026 with every setting of the MiA server, as supplied with their build of
that day: NetBench runs the same pair as MiAHexedNET (`tools/netbench/netcodes/HexedNET__mia.ini`). The values are in
`selector/MutTUSChoice.uc`. The numbers in [NETBENCH.md](NETBENCH.md) belong to the build before it (15 December,
`PingSpikeTolerance=45`). HexedNET no longer reads `PingSpikeTolerance`: `CSCTemporalTolerance` replaced it.

## Build

Linux, Git, Python 3 and a clean UT2004 with the OldUnreal 3374 patch.

```bash
export UT2004_HOME=/path/to/UT2004
./build.sh /path/to/TAMv45_Alpha.u        # also accepts the cache .uxx file
./test/menu.sh /path/to/TAMv45_Alpha.u
./test/menu-shot.sh /path/to/TAMv45_Alpha.u   # pictures of the netcode page, needs the image of tools/client-shots
PROBE_BEAM=1 ./test/menu.sh /path/to/TAMv45_Alpha.u
OPPONENT=HexTest PROBE_BEAM=1 ./test/menu.sh /path/to/TAMv45_Alpha.u
OPPONENT=HexTest PROBE_MOVEMENT=1 ./test/menu.sh /path/to/TAMv45_Alpha.u
```

`build.sh` writes the packages and `TUSHexedNET.tar.gz` (binaries, sources, license) to `dist/`. Every build gives
the packages a new identity, so always replace `System/` and redirect files together.

`test/menu.sh` starts a local server and two headless clients. It checks TRUnet against TUS or HexedNET, the menu,
weapons, fresh Lightning Gun reports and saved choices. `PROBE_MOVEMENT=1` also exercises a two-move packet,
rocket damage and a controlled two-impulse recovery case. It needs
a working client key and `tools/netbench/setup-client.py` from this repository. A failed run leaves its temporary
install, key included, in the directory it prints: delete it afterwards.

`test/look.sh` renders the career looks in a headless sway (needs `sway` and `grim`): `NETCODE=tru|tus` is the
netcode of the player "Look", whose counters are above every threshold, `VIEW=look|cam` renders him in first person
or a spectator behind him. Pictures go to `test/shots/`, the logs list what each client drew.

`PROBE_BEAM=1` runs one client against bots, checks beam knockback and reads back TAM's client-side
F3 records for one hit, one miss and an own combo. It uses TRUnet unless `OPPONENT=HexTest` is set.
`COMBO_COST=N` sets `ShockComboCost` and expects a combo to cost N cores (default: TAM's 2).

## Updating HexedNET

1. Read the upstream changes, then put the new commit id into `upstream.rev`.
2. Run `build.sh`. If a file in `patches/` no longer applies, the build stops: upstream changed that code, so check
   whether the patch is still needed and fix or delete it.
3. Run `test/menu.sh`, then replace both packages on the server and the redirect.

Compare HexedNET's defaults when updating, mainly `LagCompensationLimit` (300 ms), `ProjectileCompensationLimit`
(125 ms), `CSCTemporalTolerance` (50 ms), `bForceStartFireRPCs`, `bClientSideCollisions` and `bRubberbandingFix` (off, and it would not apply to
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

Distribute the full archive including the HexedNET source archive, the TRUnet core sources, both licenses,
`generated.tar.gz` and the build scripts. TAM is not included.

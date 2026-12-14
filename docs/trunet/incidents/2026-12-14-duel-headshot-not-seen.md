# 2026-12-14 Duel: headshot awarded that the shooter's game showed as a body hit

**Server:** Duel (`/opt/ut2004-duel`, DM-Rankin-NE2, UTDuel_v125). Netcode: TRUUTComp_v14 = WSUTComp V34 + TRUnet v11.
**Players:** shooter `dmg.normal` (pid 4, ping 128, rewind `pdt` 135–146 ms); victim `morte^` (pid 5, ping 16–20).
**Report:** about 00:56 CET, dmg.normal said that a shot that was not a headshot counted as a headshot. About
20 minutes earlier he had also reported an unreg.

Raw evidence: [`2026-12-14-duel-dmg-normal.log`](2026-12-14-duel-dmg-normal.log), the `TRUNET shot` lines plus
connects and level loads from `duel.log`. The log was opened at 00:23:58 and is overwritten when the Duel server restarts.
`t` is level time, not wall-clock time.

## The reported shot

```
TRUNET shot t=2092.35 pid=4 ping=128 pdt=144 adt=9 rep=1 err=0 bel=1 belh=0 first=B fix=0 res=HIT head=1
            hfix=0 hd=-1 md=-1 vid=5 dist=937 sv=771 sph=2 vv=865 vph=2 name=dmg.normal
```

- `bel=1 belh=0`: dmg.normal's game showed a **body** hit.
- `res=HIT head=1`: the server applied **headshot** damage.
- `first=B fix=0`: the server's first trace, at the normal rewind, hit the body. No time search was needed.
- `hfix=0 hd=-1`: **the TRUnet head tolerance did not run.** `TRUIsHeadShot` only uses it when the client saw a
  headshot (`bBelievesHead`). The first line of `TRUIsHeadShot`, the stock `P.IsHeadShot(Loc, Ray, 1.0)`, returned true.
- `sph=2 vph=2`: both players were airborne (falling). The victim's speed was 865, a dodge or jump.
- `dist=937`: medium range.

The next candidate, `t=2112.28` (`belh=0 head=1`, victim falling, speed 440), has the same shape. It may be the one he meant.

## The whole session (Lightning Gun only, 00:24–00:57)

| | shots | server hits | client body / server head | client head / server body | both head | unreg | ghost |
|---|---|---|---|---|---|---|---|
| dmg.normal (128 ms) | 167 | 49 | **4** (t=1234, 1399, 2092, 2112) | 1 | 2 | 1 (t=1249, err=73, md=25) | 2 |
| morte^ (20 ms) | 69 | 27 | 0 | 0 | 4 | 0 | 0 |

Four of the six headshots the server gave dmg.normal were ones his game drew as body hits. In all four the victim was
airborne (`vph=2`) and the first trace hit the body (`first=B`). For the low-ping player, client and server agreed on every headshot.

## What this means

- **This is not TRUnet's tolerance.** The added head tolerance and head search only run for shots the client saw
  as headshots, and these shots were not. The decision came from the stock `xPawn.IsHeadShot` on the server.
- **Likely cause (hypothesis, not verified):** NewNet rewinds the victim's collision position by the shooter's ping,
  but `IsHeadShot` uses the head bone of the pawn's *current* animation pose. At 128 ms, mid-jump or mid-dodge, the
  current pose (or how far the bone sits above the cylinder) can differ from what the shooter saw, so a ray across
  the upper body lands within the head radius on the server. That would explain why it happens only at high ping and
  only against airborne targets.
- Headshot decisions in both directions disagree with the client (4 + 1 of 7 for the 128 ms player, 0 of 4 at 20 ms).

## Not visible in ut-admin

ut-admin's Hit registration page reads `TRUNET` lines only from the TAM server's agent
(`ut_agent.py` `/v1/telemetry/lg` on the live instance; `app.py` `ingest_lg`). The Duel and TDM agents are not polled.

## Possible follow-ups (not done)

1. Make ut-admin collect TRUNET lines from the Duel and TDM agents, with a server column and filter.
2. Log the server's head distance for every hit that the server counted as a headshot (today `hd` is only
   computed for client-seen headshots). Then it can be checked how far inside the head radius these were.
3. Compare in NetBench: a lying-free high-ping bot shooting airborne targets. Count headshots awarded where the
   client saw body, for stock WSUTComp versus TRUnet. Is this a stock NewNet behaviour, or does our build change it?
4. If confirmed: when the client did not see a headshot, require the ray to pass clearly inside the head
   (e.g. `IsHeadShot` with a scale < 1.0) before awarding one.

---

# Same evening: Lightning Gun firing on its own ("stuck fire")

**Report:** about 01:01 CET, dmg.normal said that his Lightning Gun kept firing by itself, as if he were holding the
fire button. It stopped when he switched weapons.

Wall-clock times are estimated from level time. Level time runs about 1.1x real time (2445 at 01:02:07).

## Episode 2 (the reported one): t=2354.09 – 2390.89, about 01:00:45 – 01:01:20

- 24 shots from pid 4, **exactly 1.60 s apart** (the Lightning Gun refire time). The server kept the fire mode firing.
- 21 of them are `rep=0`: the server fired **without a shot report from the client** (NewNet's per-shot data).
  The 3 `rep=1` shots at 2374.89, 2384.50 and 2387.69 are most likely his clicks while trying to stop it. They
  did not stop the loop.
- `pdt`, `err`, `bel` and `first` stay frozen across the `rep=0` shots (`pdt=145 err=2 bel=1` until 2373.29,
  then `pdt=141 err=0 bel=0`). The telemetry repeats the last client report. So **the 13 `UNREG` results at
  2354.09–2373.29 are artefacts**, not lost hits: the shooter never fired those shots.
- It ended at 2390.89; the next shot is at 2419.14 (the weapon switch).

## Episode 1 (not reported): t=1263.49 – 1290.69, about 00:44 – 00:45

- 18 shots at the same 1.60 s rhythm, almost all `rep=0` (one `rep=1` click at 1268.28).
- **The ghost hit at t=1281.09 came from this loop.** The server hit morte^ with a shot dmg.normal never fired.
- The unreg at t=1249.50, earlier in this note, is also `rep=0` (`err=73`). Its client report did not
  arrive, so it was judged with the previous shot's stale data. It may be a lost report, not a hit-registration error.

## Totals

dmg.normal: 43 of 235 shots without a client report (`rep=0`). morte^: 0 of 93.

## Reading

- The loop runs **server-side**: the server's Lightning Gun fire mode stays "held" after the client let go.
  The likely cause is a lost or out-of-order stop-fire at 128 ms. The client's start/stop and NewNet's own shot
  messages take different paths, so a stop can be processed before the start it belongs to. This is a hypothesis.
  Switching weapons resets the fire modes, which matches what he saw.
- It also breaks the telemetry: `rep=0` shots inherit the previous `bel`, so they count as unregs or misses.
  The Hit registration statistics should exclude `rep=0` shots, or count them separately.

## Follow-ups (not done)

5. Find where the server's Lightning Gun fire loop can outlive the client's stop-fire in WSUTComp
   `NewNet_SniperRifle` / `NewNet_SniperFire` (and `BS_xPlayer`). Check whether stock WSUTComp V34 has the same
   path or our patches (0002 telemetry, 0007/0008) touched it.
6. Guard on the server: stop a fire loop after N refires with no client shot report (`rep=0`), e.g. 2.
7. Telemetry: log `rep=0` shots as their own result (`res=NOREP`) instead of inheriting the client's last `bel`.

---

# End of session (01:23) and what changed

The session ended at 01:22 (dmg.normal) and 01:23 (morte^). Reported in total: one unreg, one headshot that the
shooter saw as a body hit, and about four times the Lightning Gun firing on its own (never another weapon). morte^
also once heard a strange sound from a direction where nobody was. The AntiTCC log for the match
(`/opt/ut2004-duel/UserLogs/AntiTCC_2026-12-14_00-24_DuelGame_DM-Rankin-NE2.log`) has only connects, package lists,
"secured" and disconnects: no detections, nothing that explains the sound.

Fix: `mod/patches/wsutcomp/0009-trunet-v12-stuck-fire-head-gate-fresh-report.patch` (TRUnet v12):

- **Stuck fire.** After the client lets go of the Lightning Gun, it resends the stop at +0.3 s and +1.0 s, only
  while it is not firing (`TRUServerStopFire`, reliable, so it arrives before any later start). If a server fire
  loop is still running when a resend arrives, it is a stuck one: it is stopped and logged as
  `TRUNET stopfix pid=.. held=<ms since the last client report> name=..`. The root cause in the engine's
  start/stop handling is not proven. This makes any stuck loop end within about a second instead of running until
  a weapon switch, and the log line shows how often it happens.
- **A client claim covers one shot only.** At the end of each server shot, `bBelievesHit`, `bBelievesHead`,
  `BelievedHitActor` and the new `bFreshReport` are cleared. A refire without a client report (held or stuck fire)
  is no longer judged, or logged, with the previous shot's claim.
- **Head gate.** If the client reported this very shot as a body hit on this pawn, the stock head check can no
  longer turn it into a headshot (`hgate=1` in the log). A client can only lower its own damage with this claim.
- **Telemetry.** New fields `new=1|0` (this shot has its own client report) and `hgate=0|1`. ut-admin counts only
  `new=1` shots (legacy lines: `rep=1`) for unreg, headshots lost and ghost hits, and shows the rest as unreported.

Deployed 2026-12-14 while all servers were empty: `TRUTAM_v16` + `TRUUTComp_v16` (+ `TRUiTAM_v13`) on TAM, and
`TRUUTComp_v16` on Duel and TDM (which were still on v14). Watch the Duel log for `TRUNET stopfix` and `hgate=1`.
Not compared on NetBench yet (v12 against v11).

---

# It happened again on v12 (match 235, about 04:44 server time)

Same player (dmg.normal, ping 128), Duel against Lethargy on DM-Rankin-NE2, server already on `TRUUTComp_v16`
(TRUnet v12). Log excerpt: [2026-12-14-duel-dmg-normal-v12.log](2026-12-14-duel-dmg-normal-v12.log).

- t=12139.77: his last reported shot (`rep=1 new=1`).
- t=12141.36 – 12163.76: 15 server shots at the 1.6 s refire, all `rep=0 first=N new=0`, about 22 s.
- t=12166.92: reported shots again. The log does not show what ended the loop.
- t=12131.98, ten seconds earlier: one `rep=0` shot, but with `new=1 err=91`: the client did report it, the server
  only rejected its eye position (`rep` is "client eye position used", `new` is "own client report"). Not stuck fire.
- **No `TRUNET stopfix` line anywhere in the log.** The v12 stop resend did not end the loop.

On the bench (bench instance 5, 3 min of hold-heavy fire through a v12-based build) the resends do reach the server:
211 resent stops arrived while the server was not firing, about two per shot, as designed. So in the live case
one of these happened, and the log cannot tell them apart:

- No resend reached the server before the loop: the client cancelled it (`WeaponTick` cancels the resends while
  `FireMode[0].bIsFiring`, so the client believed it was still firing), never scheduled it (no `ClientStopFire`,
  e.g. a switch away first), or it was delayed.
- The resend arrived while the server's primary fire was in the engine-delayed start (`bServerDelayStartFire`),
  where `TRUServerStopFire` does not count it as stuck and `ServerStopFire` only sets the delayed stop again.
- The resend arrived in the same frame as a start (`ServerStartFireTime == Level.TimeSeconds`), which v12 also
  does not count as stuck.

Reproduction attempts on the bench, all on v11 (`TRUUTComp_v15`) and none reproduced it (server shots never exceeded
client shots): tap, tap-and-hold and death-respawn-switch fire patterns; DM-Rankin and DM-Rankin-NE2; random spawns
and forced spawns at MyPlayerStart15 (the spawn he named, by the link gun above the flak) and MyPlayerStart2;
UTComp warmup with all weapons; ping 120–140 ms with jitter, 1 % and 5 % loss, Pareto spikes and slotted delivery;
client at 250 and 360 fps, netspeed 64000. About 30 runs and over 400 death-respawn-LG cycles.

Next: `0010-trunet-v13-fire-diagnostics.patch` (logging only). Every shot without its own client report (`new=0`)
gets `lrep= lstop= ns= sst= lres= nr= rs1= rs2= st= cs= pw=` appended: ms since the last report, the last original
stop and the last resent stop; since the report, the original stops (`ns`) with the state the last one found
(`sst`) and the resends (`nr`) with the state the first and the last one found (`rs1`, `rs2`); and the state now.
A state is firing/delayed start/delayed stop/ms to the next allowed shot (signed; about zero or negative on a shot
line, sampled before the refire timer advances)/ms since the last start. `nr=0` means no resend arrived since the
report, not necessarily that the client never sent one. Rare events get their own `TRUNET firediag ev=` line: `mismatch` (start for a weapon the server
does not hold), `reject`, `sstart-wait` (an engine-delayed start that keeps waiting) and `bringup` while firing.

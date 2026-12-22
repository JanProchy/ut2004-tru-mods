# NetBench ideas

Requests from players and testers that are not planned work yet. Nothing here is in a suite or in the score.

## 1. Peek shots: who wins when two players shoot around a corner

- [ ] Open. Source: snarf, Discord, 15 December 2026.

**Claim:** the benchmark favours high ping. It counts shots the shooter saw hit but the server dropped, so a netcode
that trusts the shooter always looks good. It does not show the other side, getting hit after you are back in cover.
snarf expects F51 HitReg (Antowka) to favour the high-ping player in a peek fight and WSUTComp the low-ping player.

**Today:** no test covers this. Ghost hits are shots that missed on the shooter's screen, which is a different thing.

**Test:** two live clients step out from a corner, shoot and step back, on a fixed script.

- Pings: equal low, equal high, and low against high in both directions.
- *Hit in cover:* how often, and how many ms after the victim reached cover on their own screen.
- *Conflict:* both fire at nearly the same time. Who gets the kill, how often both die, and how often a shot is lost
  because its shooter was already dead on the server.
- *Ping advantage:* win rate of the high-ping player. 50 % is neutral.

**To decide:** whether "hit in cover" enters the score or stays a separate chart. Every netcode that rewinds has some
of it, so Stock is the natural reference.

## 2. Spoofed aim: false pitch and yaw in the fire call

- [ ] Open, low priority. Source: hexengraf, Discord, 19 December 2026.

**Claim:** a cheat can change the pitch and yaw sent with the shot (`ServerStartFire`) and so correct its aim.
hexengraf expects this to beat all the netcodes. They do not consider it very important, because a cheat can
also just move the mouse.

**Today:** the Client trust tests fake the target's position on the shooter's client. None of them fakes the aim.
From the code:

- TRUnet uses the aim the client sends without checking it. It only checks the eye position.
- HexedNET also checks the view angle, but loosely (`dot > -0.5`).
- Stock sends no aim with the shot. It uses the view from the last move, which a cheat can fake too.

**Test:** the shooter looks 5, 15, 45, 90 and 180 degrees away from the target and sends the exact aim with the shot.
Measure how many shots the server accepts per angle.

**To decide:** whether it counts in Client trust. If every netcode accepts everything, it says nothing about the ranking
and belongs in the text only.

**Possible fix in TRUnet:** compare the sent aim with the view in the player's recent moves. Fast honest flicks must
still pass.

## 3. Instant Action as a reference

- [ ] Open. Source: Discord, December 2026.

**Request:** compare with the vanilla game offline, at up to 250 fps.

**Why:** offline there is no network and no separate server, so it shows what the game does at best. It is a reference
line, not a netcode to rank.

**Test:** the `body`, `head`, `miss` and `move` scripts in a local game, bot target only, capped at 250 fps. The online
bench client already runs at about 250 fps.

**Check first:** the bench mutator logs client and server separately. It has to work when both are the same process.

## 4. Game speed and tick rate

- [ ] In progress. Source: Discord, December 2026 (Freon servers run at game speed 1.1).

| Setting | State on 22 December 2026 |
|---|---|
| Game speed 1.04 (TUS) | Runs exist, but only TRUnet variants against each other, all at 1.04 |
| Game speed 1.0 against 1.04 | Set `review-std2-gs104` is ready (28 runs), no results found on the runner |
| Game speed 1.1 (Freon) | Nothing yet |
| Tick rate 75, 90, 120 | Runs exist at all three, most of them at 90 |

**Next:** run `review-std2-gs104`, then add the same set at 1.1.

**Watch out:** snaps are counted per game second. Multiply the rate by the game speed before comparing with 1.0.

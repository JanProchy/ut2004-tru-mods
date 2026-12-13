# 🛡️ Client trust, abuse monitoring and open questions

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Back to [overview](README.md).

---

## Where TRUnet trusts the client

Like every NewNet, TRUnet favours the shooter: the server rewinds targets to what the shooter saw. That means you can sometimes take damage after reaching cover on your own screen. With a ±62 ms search window plus EU pings this is a matter of tens of milliseconds, and it is the price of not having to lead hitscan.

On top of WSUTComp, TRUnet adds two places where the client's **claim** decides a close call:

| Path | Client claim | Server check | Bound |
|---|---|---|---|
| Body tolerance (`TOL`) | "I hit this pawn" | Ray within 10 UU of the claimed pawn's rewound cylinder in the ±time window, world not blocking | 10 UU |
| Head tolerance | "I hit the head" | Ray within 2.0 × head radius (≈ 18 UU) of the head centre in the server's pose | 2.0 × HeadRadius |

Both are **off when the client did not claim a hit**, so they cannot create ghost hits. A modified client could send the claim on every shot, though. The bounds are fixed and geometric, so the best a liar gets is: every ray within 10 UU of a body counts as a body hit, and every body hit within ~18 UU of the server's head estimate counts as a headshot.

## How we watch for abuse on the live server

- The live server writes the same TRUNET line per LG shot. ut-agent forwards them and ut-admin stores every shot.
- Per player, ut-admin counts hits accepted by the body tolerance (`res=TOL`) and headshots given by the head tolerance (`hd ≥ 0`, no time fix).
- A player is **flagged** when the lower end of their 95 % interval is above both the rest of the server and **3× (TOL) / 2× (head)** the bench rate of TRUnet v7. Bench reference: `TOL` ≈ 0.3 % of seen hits, head tolerance ≈ 19 % of seen headshots.

## How many tolerance headshots are real?

If the client has to claim a headshot first, a wider server tolerance cannot turn a body shot on the shooter's screen into a headshot. It only lets more client-claimed headshots pass. The real question is **how many of those extra accepts are real headshots rescued from animation desync**.

From our bench (the shooter fires only when its own trace hits the animated head bone, so every claim is honest):

| Client saw a headshot; server result | Shots | Share |
|---|---|---|
| Server pose agrees directly | 23,205 | 74 % |
| Rescued by the head time search | 874 | 3 % |
| Rescued by the 1–2× head radius tolerance | 5,591 | 18 % |
| Still lost | 1,503 | 5 % |

*(~190 runs with head telemetry, mixed TRUnet builds; v7 alone in the final set: 76 / 2 / 19 / 3 %.)*

- Most tolerance rescues sit at **9–12 UU** from the server's head estimate; the tail goes to 17 UU.
- Some lost headshots were **18–29 UU** off, mostly jumps and dodges. Real desync sometimes exceeds even 2×.
- **For honest clients, every extra accept is a real headshot.** The cost of a wider tolerance shows only with a lying client.

### Alternative: client-reported head position

The idea: the client sends the head position it actually saw; the server checks it is plausible relative to the target's body and tests the ray against that head with the normal radius + 1 UU.

- For honest clients this should get close to 0 % dropped headshots.
- For a lying client, the security bound moves from the radius to the **plausibility envelope**: a cheat reports the head at the closest plausible point to its ray, so it gets headshots for any ray within *envelope + radius + 1 UU*. Our data says the envelope must allow at least ~20–30 UU of desync or honest headshots get rejected, so a lying client may gain about as much as with our 2.0× tolerance, or more.
- It could beat both approaches if the plausibility check is tied to the server's animation state (sequence and frame ± desync) rather than a fixed sphere around the body.

## 🔭 Open questions and next experiments

1. **Lying-client bench mode.** `NBClient` claims a headshot on every body hit and, for the head-position approach, sends a fake head at the edge of the plausibility envelope. Measure the false headshot rate per approach, next to honest dropped headshots. That gives both sides of the trade-off with numbers.
2. **Rewind cap and who picks the time.** TRUnet rewinds by the WSUTComp stamp; the history is 0.35 s. Worth comparing a server-side RTT estimate and an explicit compensation cap for high pings.
3. **Tick 120 under load.** Fewer delayed shots and smoother movement in short tests; CPU with a full server not verified.
4. **Remote pawn smoothing.** Movement smoothness is the same for all NewNet variants; nobody improves it yet.
5. **Eye-position desync (35 UU `IsReasonable`).** Not touched by TRUnet; HexedNET's stricter check (19 UU + angle) is an alternative.
6. **Full-server conditions.** Bandwidth saturation with 10–16 players and forced models are not covered by the 1v1 bench.

---
name: netbench-results
description: Fetch, read, and accurately interpret UT2004 NetBench benchmark results from therealunreal.net/netcode (Hitreg & Move, all 22 Weapons, and Client trust / lying-client stress tests). Use when comparing UT2004 netcodes (WSUTComp, UTComp v20, HexedNET, NetcodePlus, F51 HitReg, TRUnet, TUS, MiA NewNet, Stock), evaluating a netcode patch, or answering questions about UT2004 hit registration and anti-cheat trade-offs.
---

# Reading & Interpreting UT2004 NetBench Results

NetBench is an automated, reproducible benchmark for Unreal Tournament 2004 (OldUnreal 3374) netcodes maintained by The Real Unreal. All netcodes run the exact same scenarios, random seeds, target movement paths, and `tc netem` network profiles using unmodified Linux clients.

## 1. Where to fetch live data

Prefer the machine-readable exports over scraping HTML:

- **Structured JSON** (best for scripts & exact comparisons):
  `https://therealunreal.net/netcode/netbench.json`
- **Markdown summary** (best for direct reading):
  `https://therealunreal.net/netcode/netbench.md`
- **Interactive web page** (includes lying-client `LIE` dataset inline):
  `https://therealunreal.net/netcode/`

Quick fetch example:

```bash
curl -sS https://therealunreal.net/netcode/netbench.json | python3 -c '
import sys, json
d = json.load(sys.stdin)
print("Exported:", d["exported"])
for r in d["lag_test"]["ranking"]:
    print(f"#{r[\"place\"]} {r[\"name\"]:22s} score={r[\"score\"]:.1f} dmg_lost={r[\"dmg\"][\"v\"]:.2f}% ghost={r[\"ghost\"][\"v\"]:.2f}% snaps={r[\"snaps\"][\"v\"]:.1f}/m")
'
```

## 2. The three benchmark pillars

1. **Hitreg & Move (`lag_test` in JSON, 76 four-minute runs per netcode)**
   - **Body hits (24)** & **Headshots (20)**: stationary and moving shooter against a dodging bot and live second client across clean (~17 ms), jitter (`25 ± 8 ms`, 0.5% loss), and heavy-jitter (`30 ± 15 ms` Pareto, 1% loss) links. Reports **unreg %**, **dropped headshots %**, and combined **damage lost %**.
   - **Near misses (8)**: honest shooter intentionally aims just outside the hitbox under lag. Reports **ghost hits %** (honest misses wrongly counted as hits).
   - **Movement smoothness (24)**: live client dodges, wall-dodges, and jumps while an observer counts server position corrections ≥ 10 UU (**snaps / min**).
2. **Weapons (`weapons` in JSON, 62 four-minute runs across all 22 fire modes)**
   - Covers hitscan (LG, Sniper, Shock, Minigun, AR, Link beam, Shield), projectiles & splash (Shock core, Combo, Link plasma, Flak, Rocket, Bio, Mine, Grenade, AVRiL, Redeemer), self-knockback delay, knockback sync, Shield Gun reflect angle, and Translocator teleport delay.
3. **Client trust (Lying-client stress test, `const LIE` on `/netcode/`)**
   - Tests what happens **if** a cheat bypasses client-side anti-cheat (AntiTCC). The shooter deliberately aims off-target while spoofing its local client trace so the netcode's unmodified client code sends a hit or headshot claim:
     - `head` (`lie-head`): aims 12–42 UU below head on body, claims headshot.
     - `high` (`lie-high`): aims 5–100 UU above a walking target (outside horizontal strafe trail), claims hit.
     - `body` (`lie-body`): aims 5–100 UU beside a strafing target (tests ±time hit search + spatial tolerance).
     - `wall` (`lie-wall`): target behind solid world geometry (wallbang LOS check).

## 3. Score formula & modes

Each metric is mapped to **0–100 points** (`100` = ideal: 0% damage lost, 0% ghost hits, smoothest movement; `0` = Stock UT2004 baseline; smoothness `0` = 20% more snaps than the smoothest).

- **Client trust points**: `100 − (0.75 × fake_head% + 0.25 × fake_high%)`
- **Incl. exploit penalty (default)**: `(4·Dmg + 1·Ghost + 1·Smooth + 2·Trust) / 8`
  - Weights: Damage lost **50%**, Client trust **25%**, Ghost hits **12.5%**, Smoothness **12.5%**.
- **Honest clients only**: `(4·Dmg + 1·Ghost + 1·Smooth) / 6` (exploit penalty weight = `0`).
- **Weapons** are currently reported separately (`tests won / decided`) and are not folded into the 0–100 score yet.

## 4. Rules for accurate interpretation (avoid common mistakes)

1. **Always check 95% confidence intervals before calling a winner.**
   - Percentages use 95% Wilson intervals; rates use 95% Poisson intervals.
   - Marks in `netbench.json`:
     - `win` = statistically clearly best (95% CI does not overlap runner-up).
     - `tie` = tied for best (CI overlaps the best).
     - `behind` / `worst` = measurably worse than the best.
     - `lean-best` / `lean-worst` = best/worst point estimate, **within statistical noise**; do NOT report these as real differences.
2. **Never confuse Ghost hits with Fake hits.**
   - **Ghost hits** happen to *honest, unmodified* clients aiming near the hitbox edge.
   - **Fake hits** require a *modified / cheating* client bypassing AntiTCC.
3. **Check `lag_test.sources[key]` for version currency.**
   - If `previous` is set, a newer version of that netcode is currently being benchmarked and the published numbers still reflect the previous complete suite run.
4. **Never pool different tickrates silently.**
   - Standard suite `std1` runs at **90 Hz**; `std1-120` runs at **120 Hz**. Always compare 90 Hz against 90 Hz and 120 Hz against 120 Hz.
5. **Contextualize results on the UE2.5 server-authority spectrum.**
   - UT2004's 2004 UE2.5 dedicated server does not evaluate full client skeletal animation poses (unlike CS2/Valorant):
     - **Strict server rewind** (`Stock`, `TUS`, `MiA NewNet`, and `UTComp v20` on every hitscan weapon except the Lightning Gun): one check against server history (Stock: no rewind), client hit claims cannot widen it; ~25–35% honest headshots dropped under jitter.
     - **Rewind + ±time search** (`WSUTComp V34`, `UTComp 1.8b`, `NetcodePlus`, `HexedNET`, and `UTComp v20`'s Lightning Gun): 0–2% fake headshots; a client claiming a hit can get shots beside or above the target accepted; ~24–30% honest headshots dropped.
     - **UTComp v20 is a hybrid**: its Lightning Gun is the unmodified 1.8b-K4 class with the believed-hit ±(40 ms + 2 ticks) search; its rewind and search ignore `MaxHitscanRewind` (bounded by the 350 ms pawn history); only the other hitscan weapons are strict single-snapshot. NetBench's hitreg and trust tests use the Lightning Gun, so v20's trust rows measure the client-assisted path.
     - **Rewind + bounded tolerance** (`TRUnet`): ~5% honest headshots dropped, ~10% combined fake hits if AntiTCC is bypassed.
     - **Client-reported hitreg** (`F51 HitReg`): ~0% honest unregs, 92% fake headshots if AntiTCC is bypassed.

## 5. Comparing two netcodes for a developer

When asked to compare netcode A vs netcode B:
1. Report **both** `Incl. exploit penalty` and `Honest clients only` scores.
2. Break down `Dmg lost` (body unreg vs dropped headshots), `Ghost hits`, `Smoothness`, and `Client trust` (`head` + `high` + `wall`).
3. List **only** weapon tests where one netcode has `win`/`tie` and the other is `behind`/`worst` (ignore `same` and `lean-*` noise).
4. State clearly which trade-off on the server-authority spectrum explains the difference.

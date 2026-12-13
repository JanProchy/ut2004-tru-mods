---
name: netbench-results
description: Fetch, read, and accurately interpret UT2004 NetBench benchmark results from therealunreal.net/netcode (Hitreg & Move lag test, Weapons, and Client trust / lying-client tests). Use when comparing UT2004 netcodes (WSUTComp, UTComp v20, UTComp 1.8b, HexedNET, NetcodePlus, F51 HitReg, TRUnet, TUS, MiA, Stock), evaluating a netcode patch, or answering questions about UT2004 hit registration and client-trust trade-offs.
---

# Reading & Interpreting UT2004 NetBench Results

NetBench is an automated benchmark for Unreal Tournament 2004 (OldUnreal 3374) netcodes, run by The Real Unreal. Every netcode runs the same scenarios, seeds, target paths and `tc netem` network profiles with scripted, unmodified clients.

**This skill contains no results on purpose.** Netcode versions, bench versions and numbers change with every publish. Always fetch the live data, quote numbers only from it, and cite its `exported` timestamp (e.g. "NetBench, exported 2026-12-12 23:42 UTC"). If you cannot fetch it, say so; do not quote numbers from memory, from this repo's docs, or from older answers.

## 1. Fetch the live data

| What | URL | Contains |
|---|---|---|
| JSON (use for anything exact) | `https://therealunreal.net/netcode/netbench.json` | netcodes + lineup metadata, lag test, weapons |
| Markdown (same data as text) | `https://therealunreal.net/netcode/netbench.md` | |
| Page | `https://therealunreal.net/netcode/` | also the Client trust (lying-client) data, which is **not** in the JSON |

`netbench.json` schema (top level: `about`, `exported`, `netcodes`, `lag_test`, `weapons`):

- `netcodes[]`: `key`, `name`, `short`, `principle`, `version`, `color`, `tag`, `desc`, `pros`, `cons` (the lineup; `desc` explains the mechanism).
- `lag_test` (Lightning Gun hitreg and movement):
  - `suite` (`name`, `secs`, run counts), `sources[key]` (`suite`, `runs`, `from`, `to`, optional `previous` = a newer version is being measured, the numbers are still the previous version's).
  - `metrics[m]` for `m` in `dmg` (damage lost %), `ghost` (ghost hits %), `snaps` (snaps / min): `label`, `unit`, `definition`, `common_scenarios`.
  - `ranking[]`: `place`, `netcode`, `name`, `score`, `complete`, `metrics[m]` = `{value, range95: [lo, hi], n, points, best, tied}`.
  - `weights`: the weights behind `score` in this export (editorial, see §4).
  - `runs_fields` (description) and `runs[]` (per-run rows: `aim`, `netem`, `tick`, `shots`, `unreg_pct`, `head_lost_pct`, `ghost_pct`, `snaps`, ...).
- `weapons`: `generated`, `suite`, `netcodes` (key → name), `metrics` (id → `label`, `better`, `desc`, `unit`), `cell_format`, `lag_test_marks`, `tests[]` with `id`, `group`, `name`, `weapon`, `aim`, `net`, `tick`, `main_metrics`, `runs` (key → runs), `warnings`, `marks` (metric → key → mark), `values` (key → metric → `[value, range95_lo, range95_hi, n]`, `null` = not available).

Lag test per netcode, with principle, 95 % range and sample size:

```bash
NB=$(mktemp); curl -sSf https://therealunreal.net/netcode/netbench.json -o "$NB"
python3 - "$NB" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print("NetBench, exported", d["exported"])
meta = {n["key"]: n for n in d["netcodes"]}
L = d["lag_test"]
for r in L["ranking"]:
    src = L["sources"].get(r["netcode"], {})
    cells = []
    for m, x in r["metrics"].items():
        if x.get("value") is None:
            cells.append(f"{m}=n/a")
            continue
        lo, hi = x.get("range95") or (None, None)
        cells.append(f"{m}={x['value']:.2f} [{lo}-{hi}] n={x.get('n') or 0:.0f}")
    print(f"{r['name']:22s} | {meta.get(r['netcode'], {}).get('principle', '?'):48s} | {' '.join(cells)}"
          f" | suite {src.get('suite')} {src.get('from')}{' (previous version)' if src.get('previous') else ''}")
PY
```

One weapon metric across netcodes, dropping cells with n < 30:

```bash
python3 - "$NB" "hit.unreg_pct" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); metric = sys.argv[2]
W = d["weapons"]
print("NetBench, exported", d["exported"], "| weapons generated", W["generated"])
for t in W["tests"]:
    for key, vals in t["values"].items():
        c = vals.get(metric)
        if not c or c[0] is None or (c[3] or 0) < 30:
            continue
        mark = t["marks"].get(metric, {}).get(key, "")
        print(f"{t['group']:16s} {t['name'][:45]:45s} {W['netcodes'].get(key, key):22s} {c[0]:7.2f} [{c[1]}-{c[2]}] n={c[3]} {mark}")
PY
```

Client trust (lying-client) data lives in the page's script: the page loads `/assets/netcode.js`, which holds `const LIE = {...}` between `/* LIE:BEGIN` and `/* LIE:END */`. Shape: `LIE.netcodes[key][test]` with `test` in `head`, `high`, `body`, `wall` and fields `runs`, `shots`, `count`, `rate` (%), `ci` ([lo, hi] %).

```bash
JS=$(curl -sSf https://therealunreal.net/netcode/ | grep -o '/assets/netcode\.js[^"]*' | head -1)
curl -sSf "https://therealunreal.net$JS" | python3 -c '
import json, re, sys
m = re.search(r"LIE = (\{.*?\});\n/\* LIE:END", sys.stdin.read(), re.S)
lie = json.loads(m.group(1))
for key, tests in lie["netcodes"].items():
    print(key, {t: (x["rate"], x["ci"], x["shots"]) for t, x in tests.items()
               if isinstance(x, dict) and (x.get("shots") or 0) >= 30})
'
```

## 2. What is measured

1. **Lag test (`lag_test`)**: Lightning Gun only. Body and head shots under clean, jittered and lossy networks, still and moving shooter, scripted and live targets: **damage lost** (unregistered hits plus headshots scored as body hits), **ghost hits** (honest near misses beside the target that the server counted) and **snaps / min** (position corrections of a dodging target, i.e. smoothness).
2. **Weapons (`weapons`)**: every weapon and fire mode (hitscan, projectiles, splash, knockback, shield angle, translocator). Reported per test with marks; not folded into the lag-test score.
3. **Client trust (`LIE` on the page)**: a lying client spoofs the target's position during the fire call, so each netcode's own unmodified client code sends a hit or headshot claim it should not: `head` (aim at the body, claim a headshot), `high` (aim above a walking target), `body` (aim beside a strafing target), `wall` (target behind world geometry). The rate is how often the server accepted the fake.

## 3. Classify netcodes by `principle`

Read each netcode's `principle` (and `desc`) from `netbench.json` → `netcodes[]` and group by it; do not keep your own list. The mechanisms behind the principles:

- **No compensation** (Stock): the server checks the shot against the live position.
- **Server rewind**: the server rewinds the target to the shot time and checks there. With a **±time search** (UTComp 1.8b, WSUTComp, NetcodePlus): when the shooter's client saw a hit the first check missed, the server searches neighbouring times, so a client claim widens the check. Without it (TUS modes): one check.
- **Hybrid** (UTComp v20): the Lightning Gun is the unmodified UTComp 1.8b-K4 class, with the believed-hit ±(40 ms + 2 ticks) search on client hit and miss claims; its rewind and search ignore `MaxHitscanRewind` (bounded by the 350 ms pawn history); all other hitscan weapons are strict single-snapshot rewind capped at `MaxHitscanRewind`. NetBench's lag test and trust tests use the Lightning Gun, so v20's rows measure the client-assisted path.
- **Client-assisted rewind** (HexedNET, MiAHexedNET): the client sends its own position, aim and hit with each shot; the server matches it within a tolerance.
- **Server rewind + tolerance** (TRUnet): a shot the client saw counts within a bounded head/body distance.
- **Client hit registration** (F51 HitReg): the client's claim decides the hit; the server sanity-checks it.

On every server-side netcode, UE2.5's dedicated server forces its own animation pose for headshot checks, so honest headshots drop under jitter however good the rewind is.

## 4. Rules and caveats

1. **Quote metrics with their 95 % range and n, not places or scores.** The composite score and its weights are editorial choices; the JSON export, the page and ut-admin weight differently. If asked for a ranking, give the per-metric values and say which way the weights you mention lean.
2. **Marks**: `win` = clearly best, `tie` = tied for best (range overlaps the best), `behind` / `worst` = measurably behind the best, `lean-best` / `lean-worst` = best / worst value **within noise**. Never report `lean-*` as a real difference.
3. **Don't quote rows with n < 30** (weapon cells: `values[...][3]`; trust tests: `shots`). Some weapon cells have n = 1–2.
4. **Ghost hits ≠ fake hits.** Ghost hits happen to honest clients; fake hits need a lying client.
5. **Trust data is a lying-client test with the Lightning Gun only.** It says nothing direct about other weapons (e.g. UTComp v20's strict weapons). Rows can come from different bench versions: UTComp v20's `high` row was measured on a later bench (the `high` target no longer jumps) than UTComp 1.8b / WSUTComp / HexedNET, so don't compare `high` across those until they are re-run. `body` for v20 and 1.8b (same Lightning Gun code) agrees.
6. **The AntiTCC framing applies only to servers that run AntiTCC.** On a server with no client-side anti-cheat, the trust numbers are the expected exposure, not a hypothetical.
7. **TUS rows are TUS formulas rebuilt on WSUTComp+, not the TUS package.** Report them as "TUS formula on WSUTComp", never as measurements of TUS itself.
8. **Bench conditions**: 90 Hz server tick (a separate 120 Hz suite exists; never pool tickrates), `MaxHitscanRewind=0.125` (UTComp v20 bench ini; other netcodes use their package defaults), `MaxSavedMoves=750` (UTComp-based default), client netspeed 25000, empty 1v1 DM, about 17–60 ms in the core lag test (separate ~100 / ~150 ms high-ping runs exist and are not in the lag-test ranking). The ±time search window scales with tick, and caps and history matter at higher ping, so **re-measure before predicting a different config** (other tick, rewind cap, history, ping, a full server).
9. **Check `lag_test.sources[key]`**: suite, run count and date of each netcode's numbers; `previous` means a newer version is being measured.
10. **Old docs are history.** `docs/trunet/*` and `docs/research/netbench-2026-10-23-night.md` are October 2026 snapshots (older bench and netcode versions); never quote their numbers as current.

## 5. Use it for / don't use it for

| Use it for | Don't use it for |
|---|---|
| UE2.5 hit-registration mechanisms: server headshot pose, believed-hit search, rewind quantization, extrapolation | Trust / exploitability verdicts for the UTComp 1.8 lineage (UTComp v20, 1.8b, WSUTComp, NetcodePlus) from the `high` test until it is re-run on one bench version |
| Directional honest-hitreg comparisons within the bench conditions (§4.8) | Absolute scores, places, or rankings across surfaces (editorial, differing weights) |
| The F51 HitReg client-trust result (independently corroborated) | Predictions for another tick, rewind cap, `MaxSavedMoves`, ping range or a loaded server without re-measuring |
| Weapon findings with large n and tight ranges | Weapon or trust rows with n < 30 |

## 6. Comparing two netcodes

1. Fetch live data; state `exported` and each netcode's `sources` entry (suite, date, `previous`).
2. Name each netcode's `principle` and the mechanism that explains the difference (§3).
3. Lag test: damage lost (split into unreg and dropped headshots from `runs` if needed), ghost hits, snaps / min, each with range and n; say which differences are `win`/`behind` and which are within noise.
4. Weapons: list only tests where one is `win`/`tie` and the other `behind`/`worst`, with n ≥ 30.
5. Client trust: `head`, `high`, `body`, `wall` rates with range and shots, plus the caveats in §4.5–4.6.
6. State the bench conditions (§4.8) and what would need re-measuring for the asker's config.

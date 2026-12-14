---
name: netbench-results
description: Fetch, read, and accurately interpret UT2004 NetBench benchmark results from therealunreal.net/netcode (Hitreg & Move lag test, network, Weapons, Client trust / lying-client tests, and the composite rankings). Use when comparing UT2004 netcodes (WSUTComp, UTComp v20, UTComp 1.8b, HexedNET, NetcodePlus, F51 HitReg, TRUnet, TUS, MiA, Stock), evaluating a netcode patch, or answering questions about UT2004 hit registration and client-trust trade-offs.
---

# Reading & Interpreting UT2004 NetBench Results

NetBench is an automated benchmark for Unreal Tournament 2004 (OldUnreal 3374) netcodes, run by The Real Unreal. Every netcode runs the same scripted scenarios, game seeds and network profiles. Standard runs draw network jitter and loss independently.

**This skill contains no results on purpose.** Netcode versions, bench versions and numbers change with every publish. Always fetch the live data, quote numbers only from it, and cite its `exported` timestamp (e.g. "NetBench, exported 2026-12-13 20:15 UTC"). If you cannot fetch it, say so; do not quote numbers from memory, from this repo's docs, or from older answers.

## 1. Fetch the live data

| What | URL | Contains |
|---|---|---|
| JSON (use for anything exact) | `https://therealunreal.net/netcode/netbench.json` | everything below, including client trust |
| Markdown (same data as text) | `https://therealunreal.net/netcode/netbench.md` | |
| Page | `https://therealunreal.net/netcode/` | the same data, rendered |

Check `schema_version` first. This skill describes **schema 2**; `schema_changelog` lists what each version added. If it is higher, read the new changelog entry before trusting the field list below. If it is 1 or missing, there is no `client_trust`, `rankings` or `scoring`.

Top level: `schema_version`, `schema_changelog`, `about`, `exported`, `scoring`, `rankings`, `metrics_by_netcode`, `client_trust`, `bench`, `provenance`, `studies`, `netcodes`, `lag_test`, `weapons`.

- `netcodes[]`: the current lineup. `key`, `name`, `short`, `principle`, `version`, `color`, `tag`, `desc`, `pros`, `cons`; optional `was` / `was_version` = the key and version the netcode's numbers used to come from. **Only keys in `netcodes[]` are current.** Other sections can still hold rows for retired keys (e.g. a `was` key in `client_trust.netcodes`), so filter by `netcodes[]`.
- `metrics_by_netcode[key][m]` for `m` in `dmg`, `net`, `ghost`, `snaps`, `trust`: the per-metric values behind the composite. Each has `value`, `range95`, `points` (0–100 on a fixed scale, clamped), `points_raw` (unclamped), `points_range`; `dmg`, `ghost`, `snaps` also `n`. Missing data: `dmg`, `ghost`, `snaps` are `null` (none, or below `min_n`); `net` and `trust` have `complete: false` with `missing[]` and no `value` / `points`, and `trust` may carry `pending` (see `client_trust`).
  - `dmg`: damage lost % in the lag test (unregistered hits plus headshots the server scored as body hits).
  - `net`: damage lost % under inbound / asymmetric jitter and ~100 / ~150 ms ping; `components.inbound` and `components.highping`.
  - `ghost`: ghost hits % (honest near misses the server counted as hits).
  - `snaps`: position corrections / min of a dodging target (smoothness).
  - `trust`: `tests[t]` = `{rate, range95, shots, stock_rate, excess, severity}`; `points` = the trust points from `client_trust.formula` (100 = no excess over the historical Stock references), `value` = 100 − points (a loss, not the trust score). **Quote trust as `points`**, as the page and `netbench.md` do.
- `scoring`: `version`, `default_preset`, `presets`, and `spec` = the full `scoring.json` (anchors, metric scales, `min_n`, `ci`, `tiers`, `composite`). `spec.metrics[m].scale` gives the fixed `full_at` (100 points) and `zero_at` (0 points) anchors for `dmg` and `ghost` (zero = Stock's value) and `snaps` (absolute 0–100 /min, not Stock); `net` has one scale per `components.{inbound,highping}.scale` (Stock-anchored); `trust` has no scale, it uses `tests[t]` and `formula`.
- `rankings[preset][]` for `editorial` and `equal`: `tier`, `place`, `netcode`, `name`, `score`, `score_range95`, `complete`, `missing`, `points[m]`, optional `pending`.
  - `score: null` and `tier: "incomplete"` = a weighted metric is missing; `missing` lists the metric names, and optional `pending[metric][test]` says when the reason is a lying-client test awaiting a re-run.
  - `tier` `=2` = a tie from place 2: these netcodes' composite ranges overlap the tier leader's (`spec.tiers`).
- `client_trust`: `formula`, `tests[t]` (`label`, `severity`, `stock_rate`, `why`, `stock_reference` from scoring 1.5.0 with the frozen run stamp, seed, registration count and paired shots, optional `stock_rate_note` on older exports), `total_shots`, `total_runs`, and `netcodes[key][t]` = `{rate, ci, shots, count, runs, ver}` for `t` in `head`, `high`, `body`, `wall`.
  - `other_weapons[key][weapon][t]` (changelog `2.1`; `weapon` = `shock` or `sniper`, `t` = `body`, `high`, plus `head` for `sniper`): the same cell fields for the same lies with other weapons. Not part of `trust` or any score.
  - `rate` and `ci` are %. `ver` = % of shots where the local trace saw the intended result. It cannot verify transmission. Changelog 2.2 adds `attempts`, `sources` and `bins[gap] = [shots, count, rate, lo, hi]`. `shots` counts paired observations. `ver` uses all attempts and may be null.
  - `netcodes[key].pending[t]` = that test's data is excluded until it is re-run on a newer bench (`status`, `label`, `min_bench`, `excluded_runs`, `excluded_bench`).
- `bench`: `game` (build), `map`, `mode`, `players`, `client_fps_cap`, `client_netspeed`, `server_tick_hz`, `lag_runs_per_aim_and_tick`, `suite`, `max_hitscan_rewind[key]` (seconds, `null` = the package default), `bench_packages` (bench version per test family), `network`. Quote bench conditions from here.
- `provenance`: `repo`, `git_rev`, `dirty`, and `files[name]` = `{path, last_commit}` for each script and spec behind the export.
- `studies[]` (added in changelog `2.1`, called `open_measurements` in exports of 2026-12-13; may be absent in older exports): extra measurements outside the standard suite that the published numbers do **not** cover yet, e.g. the suite at 120 Hz, UTComp v20 under other server settings. `name`, `title`, `why`, `secs`, `netcodes[key]` = `{done, total, last}`. Never part of a ranking. Report actual coverage and study limitations. For `std1-120`, use `netcodes[key].paired.pilot` (8 matching game seeds and scenarios) or `.core` (76 pairs). Only complete samples have `90` and `120` metrics. Quote the scope, both values and n (shots or minutes for snaps). These observations cannot establish a tick-rate effect. Keep the 62 separate weapon rows out of this comparison.
- `lag_test` (Lightning Gun hitreg and movement):
  - `suite` (`name`, `secs`, run counts), `sources[key]` (`suite`, `runs`, `from`, `to`, optional `previous` = a newer version is being measured, the numbers are still the previous version's).
  - `metrics[m]` for `m` in `dmg`, `ghost`, `snaps`: `label`, `unit`, `definition`, `common_scenarios`.
  - `ranking[]`: `place`, `tier`, `netcode`, `name`, `score`, `complete`, `lag_complete`, `metrics[m]` = `{value, range95: [lo, hi], n, points, best, tied}`. **In schema 2, `place`, `tier` and `score` are the default preset's full composite (all five metrics), not a lag-only score.** `metrics` hold the lag-only values.
  - `weights` = the default preset's weights (kept from schema 1). `runs_fields` (description) and `runs[]` (per-run rows: `aim`, `netem`, `tick`, `shots`, `unreg_pct`, `head_lost_pct`, `ghost_pct`, `snaps`, ...).
- `weapons`: `generated`, `suite`, `runs`, `netcodes` (key → name), `metrics` (id → `label`, `better`, `desc`, `unit`), `cell_format`, `gate`, `lag_test_marks`, and `tests[]`:
  - `id`, `group`, `name`, `weapon`, `weapon_name`, `aim`, `net`, `shooter`, `target`, `tick`, `main_metrics`, `registration`, `approx`, `runs` (key → runs), `warnings`, `marks` (metric → key → mark).
  - `values` (key → metric → `[value, range95_lo, range95_hi, n(, minutes)]`, `null` = not available).
  - Optional, omitted when empty (use `.get()`): `insufficient` (key → metrics below the gate), `no_range95` (key → metrics with enough data but no range), `few` (metric → why the test has no verdict).
  - `gate`: a ranked cell gets marks only with n ≥ `min_n` and a 95 % range. `/min` cells instead need `min_minutes` of exposure, because their n is the event count and 0 events can be a real result. Metrics with `better: null` are descriptive, never gated or marked.

Per-metric table for the current lineup, with 95 % range and n, plus the tier under each preset:

```bash
NB=$(mktemp); curl -sSf https://therealunreal.net/netcode/netbench.json -o "$NB"
python3 - "$NB" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
assert d.get("schema_version") == 2, f"schema {d.get('schema_version')}: re-check the skill's field list"
print("NetBench, exported", d["exported"], "| scoring", d["scoring"]["version"])
meta = {n["key"]: n for n in d["netcodes"]}
rank = {p: {r["netcode"]: r for r in rows} for p, rows in d["rankings"].items()}
src = d["lag_test"]["sources"]
for key, n in meta.items():
    M = d["metrics_by_netcode"].get(key, {})
    cells = []
    for m in ("dmg", "net", "ghost", "snaps", "trust"):
        x = M.get(m) or {}
        if x.get("value") is None or not x.get("complete", True):
            cells.append(f"{m}=n/a")
            continue
        if m == "trust":  # quote trust as points (100 = no excess over the historical Stock references), like the page
            lo, hi = x.get("points_range") or (float("nan"), float("nan"))
            cells.append(f"trust_pts={x['points']:.1f}[{lo:.1f}-{hi:.1f}]")
            continue
        lo, hi = x.get("range95") or (float("nan"), float("nan"))
        cells.append(f"{m}={x['value']:.2f}[{lo:.2f}-{hi:.2f}]" + (f" n={x['n']:.0f}" if x.get("n") else ""))
    tiers = " ".join(f"{p}:{r[key]['tier']}" for p, r in rank.items() if key in r)
    s = src.get(key, {})
    print(f"{n['name']:20s} | {n['principle'][:40]:40s} | {' '.join(cells)} | {tiers}"
          f" | lag {s.get('suite')} {s.get('from')}-{s.get('to')}{' (previous version)' if s.get('previous') else ''}")
EOF
```

One weapon metric across netcodes, only cells that pass the gate:

```bash
python3 - "$NB" "hit.unreg_pct" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1])); metric = sys.argv[2]
W = d["weapons"]; current = {n["key"] for n in d["netcodes"]}
print("NetBench, exported", d["exported"], "| weapons generated", W["generated"])
for t in W["tests"]:
    for key, vals in t["values"].items():
        if key not in current:
            continue  # retired key
        c = vals.get(metric)
        if not c or c[0] is None or c[1] is None or c[2] is None:
            continue  # no value, or no 95 % range
        if metric in t.get("insufficient", {}).get(key, []):
            continue  # below the gate (n, or exposure for /min)
        mark = t["marks"].get(metric, {}).get(key, "")
        mins = f" ({c[4]:.1f} min)" if len(c) > 4 and c[4] is not None else ""  # /min cells: n = events
        print(f"{t['group']:16s} {t['name'][:45]:45s} {W['netcodes'].get(key, key):22s} {c[0]:7.2f} [{c[1]}-{c[2]}] n={c[3]}{mins} {mark}")
EOF
```

Client trust (lying-client) rates for the current lineup, with pending tests:

```bash
python3 - "$NB" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
C = d["client_trust"]; meta = {n["key"]: n["name"] for n in d["netcodes"]}
print("Fixed Stock references", {t: x["stock_rate"] for t, x in C["tests"].items()})
for key, name in meta.items():
    tests = C["netcodes"].get(key, {})
    row = {t: f"{x['rate']}% {x['ci']} paired={x['shots']} attempts={x.get('attempts') or '?'} local_pct={x.get('ver')}"
           for t, x in tests.items() if t != "pending" and (x.get("shots") or 0) >= 30}
    pend = {t: p["label"] for t, p in (tests.get("pending") or {}).items()}
    print(name, row, f"PENDING {pend}" if pend else "")
EOF
```

## 2. What is measured

1. **Lag test (`lag_test`, metrics `dmg`, `ghost`, `snaps`)**: Lightning Gun only. Body and head shots under clean, jittered and lossy networks, still and moving shooter, scripted and live targets: **damage lost** (unregistered hits plus headshots scored as body hits), **ghost hits** (honest near misses beside the target that the server counted) and **snaps / min** (position corrections of a dodging target, i.e. smoothness).
2. **Network (`net`)**: the same damage-lost measurement under inbound / asymmetric jitter and at ~100 / ~150 ms ping.
3. **Weapons (`weapons`)**: every weapon and fire mode (hitscan, projectiles, splash, knockback, shield angle, translocator). Reported per test with marks; not folded into the composite score.
4. **Client trust (`client_trust`, metric `trust`)**: a lying client spoofs the target's position during the fire call, and lets the unmodified netcode process the shot. Tests include `head` (aim at the body, claim a headshot), `high` (aim above a walking target), `body` (aim beside a strafing target), `wall` (target behind world geometry). The rate counts server registrations during spoof attempts. Movement and timing can also produce registrations on Stock. From t24, lateral trials balance both sides and hold aim until the server counts the shot. Gaps describe client aim. Report any cell `warning` about rising registration with distance.

## 3. Classify netcodes by `principle`

Read each netcode's `principle` (and `desc`) from `netbench.json` → `netcodes[]` and group by it; do not keep your own list. The mechanisms behind the principles:

- **No compensation** (Stock): the server checks the shot against the live position.
- **Server rewind**: the server rewinds the target to the shot time and checks there. With a **±time search** (UTComp 1.8c, WSUTComp, NetcodePlus): when the shooter's client saw a hit the first check missed, the server searches neighbouring times, so a client claim widens the check. Without it (TUS modes): one check.
- **Hybrid** (UTComp v20 2.1.1): the Lightning Gun and Shock primary keep the 1.8b-K4 search within ±(40 ms + 2 ticks) on client hit and miss claims. Both ignore `MaxHitscanRewind` and rely on the 350 ms pawn history. Other hitscan weapons, including Super Shock, use strict single-snapshot rewind capped at `MaxHitscanRewind`. The lag and trust scores measure the Lightning Gun path.
- **Client-assisted rewind** (HexedNET, MiAHexedNET): the client sends its own position, aim and hit with each shot; the server matches it within a tolerance.
- **Server rewind + tolerance** (TRUnet): a shot the client saw counts within a bounded head/body distance.
- **Client hit registration** (F51 HitReg): the client's claim decides the hit; the server sanity-checks it.

On every server-side netcode, UE2.5's dedicated server forces its own animation pose for headshot checks, so honest headshots drop under jitter however good the rewind is.

## 4. Rules and caveats

1. **Quote metrics with their 95 % range and n first; places and scores second.** The composite is fixed-anchor points weighted by a preset: `editorial` (the default, an opinion; `scoring.spec.presets.editorial.why` gives the reasons) or `equal`. If asked for a ranking, give the per-metric values, then the **tier** under both presets, name the preset, and say which way its weights lean. Quote tiers, not bare places: tiers group scores by overlap with the tier leader. Treat `score_range95` and trust ranges as sensitivity estimates without guaranteed joint 95% coverage. ut-admin can weight differently from the public export.
2. **Marks**: `win` = clearly best, `tie` = tied for best (range overlaps the best), `behind` / `worst` = measurably behind the best, `lean-best` / `lean-worst` = best / worst value **within noise**. Never report `lean-*` as a real difference.
3. **Don't quote cells below the gate.** Weapon cells: skip anything in `tests[].insufficient`, and don't attach marks to `no_range95` cells (`weapons.gate`). Trust tests: skip `shots` < 30 and any test under `pending`. A netcode with `score: null` is unranked, not last: say which metric is missing and why.
4. **Ghost hits ≠ fake hits.** Ghost rates depend on synthetic 2–30 UU misses and cannot predict real player miss frequency. Ghost hits happen to honest clients; fake hits need a lying client.
5. **Only Lightning Gun tests feed the trust score.** Read `client_trust.other_weapons` for Shock primary and Classic Sniper. On v20 2.1.1 these measure client-assisted and strict validation respectively. Only rows from bench `min_bench` or newer count: lateral `body` requires t24 server confirmation and balanced gaps, the `high` test needs bench t23 (the target no longer jumps), and older rows are listed under `pending`, not in `rate`. Compare with `client_trust.netcodes.stock[t].rate` for the current control. Scoring uses `client_trust.tests[t].stock_rate`, a fixed historical reference. Report local verification and pairing coverage when available.
6. **The AntiTCC framing applies only to servers that run AntiTCC.** On a server with no client-side anti-cheat, the scripted test still cannot estimate how often cheating occurs in play.
7. **TUS rows are TUS formulas rebuilt on WSUTComp+, not the TUS package.** Report them as "TUS formula on WSUTComp", never as measurements of TUS itself.
8. **Bench conditions**: `client_fps_cap` is requested. Quote `lag_client_fps_observed` for actual FPS. Use `network_inputs` for individual network cells. Each standard high-ping profile has one join. Its shot interval omits between-join variation. Read settings from `bench` (game build, map, tick, netspeed, players, `max_hitscan_rewind[key]`, bench package per test family). The core lag test runs at about 17–60 ms; the ~100 / ~150 ms high-ping runs feed `net`, not `dmg`. Keep 90 Hz and 120 Hz apart when you aggregate `lag_test.runs` yourself (`tick` field; `std1` and `std1-120` are separate suites). Scoring 1.4.0 and later use the fixed 90 Hz core scenarios in `lag_test.ranked_lag` and count each physical attempt once. Older versions can include common 120 Hz scenarios and count damage units as n. UTComp v20's `MaxHitscanRewind` caps only its strict weapons; its Lightning Gun and Shock primary ignore it (§3). `MaxSavedMoves` is a client-side movement setting, unrelated to hit registration. The ±time search window scales with tick, and caps and history matter at higher ping, so **re-measure before predicting a different config** (other tick, rewind cap, ping, a full server).
9. **Check `lag_test.sources[key]`**: suite, run count and date of each netcode's numbers; `previous` means a newer version is being measured.
10. **Old docs are history.** `docs/trunet/*` and `docs/research/netbench-2026-10-23-night.md` are October 2026 snapshots (older bench and netcode versions); never quote their numbers as current.

## 5. Use it for / don't use it for

| Use it for | Don't use it for |
|---|---|
| UE2.5 hit-registration mechanisms: server headshot pose, believed-hit search, rewind quantization, extrapolation | Trust verdicts from a test listed under `pending`, or from retired keys not in `netcodes[]` |
| Directional honest-hitreg comparisons within the bench conditions (§4.8) | Bare places or scores without the preset and tier; rankings compared across surfaces (page, JSON and ut-admin can weight differently) |
| The F51 HitReg client-trust result (independently corroborated) | Ghost hits as evidence that a netcode can be exploited (§4.4) |
| Client-trust comparisons against Stock's own rate, per test | Predictions for another tick, rewind cap, ping range or a loaded server without re-measuring |
| Weapon findings with large n and tight ranges | Weapon cells below the gate (`insufficient`) or trust rows with shots < 30 |

## 6. Comparing two netcodes

1. Fetch live data; check `schema_version`; state `exported`, `scoring.version` and each netcode's `lag_test.sources` entry (suite, date, `previous`).
2. Name each netcode's `principle` and the mechanism that explains the difference (§3).
3. Lag test and network: damage lost (split into unreg and dropped headshots from `runs` if needed), `net` (inbound and high-ping components), ghost hits, snaps / min, each with its range (and n where given; `net` has none); compare the two netcodes’ intervals directly. Report overlap as inconclusive.
4. Weapons: require both cells to pass the gate. Compare their ranges directly on the same metric and scenario. Marks describe each entry relative to the leader. A tie versus behind does not establish a difference between the two entries.
5. Client trust: `head`, `high`, `body`, `wall` rates with range, shots and Stock's rate, any `pending` test, plus the caveats in §4.5–4.6.
6. Composite, if asked: both presets' `tier` and `score_range95`, naming the preset.
7. State the bench conditions (§4.8) and what would need re-measuring for the asker's config.

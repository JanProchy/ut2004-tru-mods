<p align="center">
  <img src="docs/assets/tru-emblem.png" alt="The Real Unreal emblem" width="76" height="76">
</p>

<h1 align="center">ut2004-tru-mods</h1>

<p align="center">
  UT2004 server packages, the <b>TRUnet</b> netcode, and the <b>NetBench</b> automated benchmark suite<br>
  from <a href="https://therealunreal.net/"><b>The Real Unreal</b></a> (EU TAM / AM / iTAM, Duel &amp; TDM servers).
</p>

<p align="center">
  <a href="https://therealunreal.net/netcode/"><img src="https://img.shields.io/badge/Live_Benchmark-therealunreal.net%2Fnetcode-ef4444?style=flat-square" alt="Live Benchmark"></a>
  <a href="https://therealunreal.net/netcode/netbench.json"><img src="https://img.shields.io/badge/Raw_Data-netbench.json-38bdf8?style=flat-square" alt="Raw JSON Data"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-22c55e?style=flat-square" alt="GPL-3.0 License"></a>
  <img src="https://img.shields.io/badge/UT2004-OldUnreal_3369%2F3374-a855f7?style=flat-square" alt="UT2004 OldUnreal">
</p>

---

## Live Benchmark Results

Compare **13 UT2004 netcodes** across identical automated scenarios, random seeds, and `tc netem` network profiles at **[therealunreal.net/netcode/](https://therealunreal.net/netcode/)**:

- **Hitreg & Move**: 76 four-minute scenarios per netcode (body unregs, dropped headshots, damage lost, honest near-miss ghost hits, and movement smoothness in snaps/min; 90 Hz + 120 Hz core comparison).
- **Weapons**: 62 four-minute scenarios covering **all 22 UT2004 weapon fire modes** (hitscan, projectiles, splash, Shock combos, knockback/self-knockback delay, Shield Gun angle, Translocator teleport delay).
- **Client trust**: netcode-agnostic lying-client stress test measuring server-side validation bounds (`fake headshots`, `fake hits above/beside target`, `wallbang LOS`) if client-side anti-cheat (AntiTCC) is bypassed.

Machine-readable exports are updated automatically alongside the site: [`netbench.json`](https://therealunreal.net/netcode/netbench.json) · [`netbench.md`](https://therealunreal.net/netcode/netbench.md).

---

## How TRUnet decides hits

**TRUnet** is built on [WSUTComp V34](https://github.com/zenakuten/WSUTComp)'s NewNet server rewind with client-gated, server-bounded improvements:

- **Adaptive headshot tolerance** across the ±time search window (`1.45×` head radius grounded, `1.90×` airborne/dodging on Lightning Gun & Classic Sniper) to recover headshots lost to UE2.5's simplified server pose estimate.
- **Tight line-of-sight body near-miss tolerance** (`2 UU` grounded, `4 UU` airborne on Lightning Gun, Classic Sniper & Shock primary), guarded by `FastTrace` and teleport checks.
- **Rewound projectile `ProcessTouch`** on Link plasma, Bio, Flak alt, and Rocket pawn hits.
- **Per-shot server telemetry (`TRUNET`)** logging every tolerance-assisted hit for auditability.

[Read the player guide](https://therealunreal.net/trunet/) or follow [the complete TRUnet patch](mod/patches/wsutcomp/0002-trunet.patch) against WSUTComp V34. In `NewNet_SniperFire.uc`, start at `TRUIsHeadShot`. A fresh body report for the same target can veto a server headshot. The extra tolerance applies only when the client reports a headshot. The server still checks the shot. Classic Sniper shares the tolerance but has no body-report veto.

The [previous patch series](https://github.com/JanProchy/ut2004-tru-mods/tree/220552a/mod/patches/wsutcomp) remains available for historical builds.

---

## Repository Layout

| Path | Description |
|---|---|
| [`mod/`](mod/README.md) | WS3SPN / WSUTComp fork as a patch series on upstream tags (`V34`): **TRUTAM** (TAM/AM/Freon) and **TRUUTComp** (**TRUnet**), plus isolated build & deploy scripts |
| [`mod/patches/wsutcomp/`](mod/patches/wsutcomp/) | TRUnet and separate UI patches on WSUTComp V34: `TRUNET` shot telemetry, adaptive head & tight body tolerance, rewound projectile hits, UTComp settings import |
| [`mod/patches/ws3spn/`](mod/patches/ws3spn/) | TAM fixes & features: admin menu save, skin/rank titles, camper kick fix, bots, force-res, Elo, Speed/Berserk combo fix |
| [`mod/itam/`](mod/itam/README.md) | **TRUiTAM**: instagib Team ArenaMaster with multiple lives per round |
| [`mod/welcome/`](mod/welcome/README.md) | **TRUWelcome**: join overlay with emblem, server/map info, and jingle |
| [`mod/browser/`](mod/browser/README.md) | **TRUBrowser**: server-only package listing TAM servers in the Deathmatch browser tab |
| [`mod/compimport/`](mod/compimport/README.md) | **TRUCompImport**: first-run import of brightskins, forced models, and coloured names from other UTComp installs |
| [`mod/duel/`](mod/duel/README.md) | Duel (1v1) map-vote entry for a shared TAM server |
| [`tools/netbench/`](tools/netbench/README.md) | **NetBench**: automated 13-netcode benchmark harness (`TRUNetBench` mutator, headless Docker clients, `tc netem`, `suite.py`, `analyze.py`, `wmetrics.py`) |
| [`tools/client-shots/`](tools/client-shots/README.md) | Headless UT2004 client in Docker for automated screenshots and online tests |
| [`skills/netbench-results/`](skills/netbench-results/SKILL.md) | **AI Agent Skill** teaching coding agents how to fetch and interpret NetBench results |
| [`docs/trunet/`](docs/trunet/README.md) | Research write-up: UE2.5 hitscan registration, NetBench methodology, TRUnet evolution, and client trust |
| [`docs/netbench-showcase.html`](docs/netbench-showcase.html) | Interactive showcase source published at [therealunreal.net/netcode/](https://therealunreal.net/netcode/) |

---

## AI Agent Skill (`netbench-results`)

Building or tuning a UT2004 netcode with an AI coding assistant (Claude Code, Codex, Cursor, Antigravity, GitHub Copilot)? Install the included [`skills/netbench-results/SKILL.md`](skills/netbench-results/SKILL.md) skill so your agent knows how to pull live `netbench.json` / `netbench.md` data, respect 95% confidence intervals, distinguish honest ghost hits from lying-client fake hits, and compare netcodes accurately:

```bash
# Example for Claude Code / Agent Skills (~/.claude/skills or ~/.agents/skills)
git clone https://github.com/JanProchy/ut2004-tru-mods.git
ln -s "$(pwd)/ut2004-tru-mods/skills/netbench-results" ~/.agents/skills/netbench-results
```

---

## Building

The build scripts expect a Linux UT2004 server install (`/opt/ut2004`) and compile in isolated copies under `/srv/ut-build-*`, leaving live servers untouched. See [`mod/README.md`](mod/README.md):

```bash
bash mod/build-fork.sh V34 TRUTAM_v14 TRUUTComp_v14    # fetch upstream tag, apply patches, compile
bash mod/deploy-fork.sh TRUTAM_v14 TRUUTComp_v14       # deploy when empty (or --force)
```

---

## Upstream & License

- **WS3SPN** and **WSUTComp** by zenakuten and contributors: [zenakuten/WS3SPN](https://github.com/zenakuten/WS3SPN), [zenakuten/WSUTComp](https://github.com/zenakuten/WSUTComp) (GPL-3.0). This repository stores only patches against upstream tags so every modification is auditable line by line.
- Licensed under **[GPL-3.0](LICENSE)**, same as upstream.

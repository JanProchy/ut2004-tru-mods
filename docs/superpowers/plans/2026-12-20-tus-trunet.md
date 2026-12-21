# TUS TRUnet v15 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make TRUnet v15 the sixth per-player F7 choice without rebuilding TUS.

**Architecture:** Keep TAM-specific classes in TUSNetSelect. Build TUSTruNet independently of TAM and HexedNET; select one weapon implementation at spawn and record targets for all three families.

**Tech Stack:** UnrealScript, Linux OldUnreal 3374 UCC, Bash, Python 3, Git.

**Spec:** [Approved design](../specs/2026-12-20-tus-trunet-design.md)

## Global Constraints

- Never modify or distribute TAMv45_Alpha.u. Use the 19 November build pinned in build.sh.
- Keep four native modes, TUSHexedNET, the existing mutator URL and client preferences.
- Use WSUTComp V34 revision 90597b296288b10123a63e451c4790cbcf5ab500 plus 0002 and 0009, not the experimental bench version.
- Run locally only. The existing mod/tus-hexednet directory is untracked. Preserve it; do not stage the user's baseline or unrelated stream edits. Review changes against a private baseline before any implementation commit.

## Review Focus

1. Delayed or repeated first choice must not replenish ammo.
2. A rocket outliving the firing pawn must retain its original protocol.
3. Two impulses during a move must not double either one.
4. A spectator returning to play must have exactly one choice actor.
5. A missing package must prevent publication, not silently select stock.

---

Run commands from `mod/tus-hexednet` in `ut2004-tru-mods`. Keep the original output untouched:

```bash
export UT2004_HOME="$HOME/.local/share/OldUnreal/UT2004"
tam="$HOME/.ut2004/Cache/2F3D07DF46E65F0487AAF2B907C1D682-1.uxx"
export OUTPUT_DIR="$(mktemp -d)"
sha256sum "$tam"
grep -nE 'dist|OUTPUT_DIR' test/menu.sh
```

Use `${OUTPUT_DIR:-$here/dist}` for test inputs with `here` the absolute mod directory. Keep test installs private and remove only the run's own temporary install after reading failures.

### Task 1: Prove the movement boundary before porting weapons

**Files:** Modify `test/F7Test.uc`, `test/menu.sh`, `selector/MutTUSChoice.uc`, `selector/ChoicePawn.uc`. Create `selector/ChoicePlayer.uc`.

**Interfaces:** `ChoicePlayer extends AMPlayer`; `ChoicePawn.BeginOwnMove()` and `ChoicePawn.EndOwnMove()` bracket server movement.

- [ ] In F7Test log the runtime controller class and number of NetChoice actors owned by each controller after join, spectator return and respawn. Add these checks before cleanup:

```bash
for phase in join return respawn; do
    grep -aq "F7OWNER $phase TUSNetSelect.ChoicePlayer 1$" f7.out
done
```

- [ ] Run `./build.sh "$tam" && ./test/menu.sh "$tam"`; confirm the existing controller fails the new check, not the baseline assertions.
- [ ] Compile a minimal subclass and register it after MutatorIsAllowed succeeds, before login:

```unrealscript
class ChoicePlayer extends AMPlayer;
```

```unrealscript
Level.Game.PlayerControllerClassName = string(class'ChoicePlayer');
Level.Game.PlayerControllerClass = class'ChoicePlayer';
```

- [ ] Check the pinned package's exported movement signatures and flags with UCC. Probe dispatch of `MoveAutonomous` around `Super.MoveAutonomous` on authority, not around an entire multi-move packet. Record paired begin/end events with the pawn and timestamp in the test build. Test a delayed move and a direct move. Confirm a rocket touch reaches the target's velocity change inside those events with a distinguishable projectile source.
- [ ] Rerun the build and menu command. Require one balanced pair per simulated move, the three ownership checks and the old F7 checks. **Stop** if TAM disallows substitution, bypasses the hook or hides the damage source; document the observed class/function and log, not a guessed workaround.

### Task 2: Isolate the v15 weapon core

**Files:** Modify `build.sh`; create `trunet/upstream.rev`, `trunet/build-core.sh`, `trunet/adapter.patch`, `test/core.sh`. Read `../build-fork.sh` and `../patches/wsutcomp/000{2,9}*`.

**Interfaces:** `trunet/build-core.sh WORK` prepares `WORK/TUSTruNet/Classes`; `TUSTruNet.TruHistory` owns server history and `TUSTruNet.TruClock` supplies per-owner timing. Neither imports TAM.

- [ ] Run `bash test/core.sh` against the baseline output and confirm the missing package fails:

```bash
set -eu
test -s "$OUTPUT_DIR/TUSTruNet.u"
if grep -aEq 'TAMv45_Alpha|TUSHexedNET|TUSNetSelect' "$OUTPUT_DIR/TUSTruNet.u"; then exit 1; fi
```

- [ ] Fetch the pinned revision into an isolated checkout and apply the two patches in order using the same line-ending normalization as build-fork. Keep an unmodified source archive and license before patching.

```bash
git -C "$src" checkout --detach "$(cat trunet/upstream.rev)"
for patch in ../patches/wsutcomp/0002-*.patch ../patches/wsutcomp/0009-*.patch; do
    git -C "$src" apply --check "$PWD/$patch" && git -C "$src" apply "$PWD/$patch" || exit 1
done
```

- [ ] Trace dependencies starting at `NewNet_*` fire and weapon classes. In adapter.patch extract the `MutUTComp.TimeTravelTrace` history/restore path into TruHistory and the `BS_xPlayer` timing and aim helpers into TruClock. Bind clocks by owning controller, not local player on the server. Keep V34 fire RPCs, v15 validation, retries and projectile catch-up. Exclude game, menu, scoreboard and global replacement classes. Prefix colliding helper names and qualify all weapon literals.
- [ ] Add an isolated `tru.ini` in build.sh using the existing core.ini generator with `EditPackages=TUSTruNet` instead of HexedNET. Compile `core tru bridge` in that order; load both cores before the bridge. Run `./build.sh "$tam" && bash test/core.sh`; require zero warnings and inspect package imports for unwanted dependencies.

### Task 3: Route choices and exercise mixed matches

**Files:** Modify `selector/{NetChoice,MutTUSChoice,ChoicePawn}.uc`, `test/{F7Test.uc,menu.sh}`.

**Interfaces:** `ServerChoose(byte Family)` uses 0=TAM, 1=HexedNET, 2=TRUnet; `string TruWeapon(string InventoryClassName)` maps by stock ancestry. Keep the saved TAM index independent.

- [ ] Drive a second two-client run with `TruTest` selecting 5 and `TusTest` selecting 3. Keep the original HexTest run, changing its expected item count to six. Run the menu test; expect the new checks to fail:

```bash
grep -aq 'F7BOX 6 5' TruTest.log
grep -aq 'F7BOX 6 3' TusTest.log
grep -aq 'F7RESULT TruTest .* TUSTruNet.NewNet_SniperRifle TUSTruNet.NewNet_SniperFire' f7.out
```

- [ ] Append `Box.AddItem("TRUnet");` after TUSHexedNET. Persist `bPreferTru` alongside `bPreferHex`, clearing the other flag on selection. Only forward native indexes 0-3 to TAM's handler. Reject unknown bytes before touching server state:

```unrealscript
if (Family > 2)
{
    Log("Invalid netcode family" @ Family, 'TUSChoice');
    return;
}
```

- [ ] Register `AddToPackageMap("TUSTruNet");` and create history for every pawn and an owner clock per player. Remove stale references on death/logout. In ChoicePawn snapshot the family on spawn; use it for CreateInventory, GiveWeapon and LateChoice. Map most-derived weapon first, leave unsupported classes unchanged. Only the first valid report can swap a living inventory.
- [ ] Run `./build.sh "$tam" && ./test/menu.sh "$tam"` with TRUnet vs TAM and TRUnet vs HexedNET in both shooter roles. Assert the actual classes, one damage event per single LG hit, server report, saved choice after reconnect, restored native choice, and unchanged ammo in both slots after repeating a delayed first report. Exercise old `bPreferHex=True` alone and an invalid byte 255.

### Task 4: Preserve v15 knockback and package the result

**Files:** Modify `selector/{ChoicePlayer,ChoicePawn}.uc`, `trunet/adapter.patch`, `test/{F7Test.uc,menu.sh}`, `build.sh`, `README.md`, `NETBENCH.md`.

**Interfaces:** Use the proven movement boundary from task 1 and the v15 `BeginOwnMove`, `AddVelocity(vector NewVelocity)`, `EndOwnMove` bodies from 0009. Scope impulse recording to the synchronous TRUnet projectile damage call, restoring prior context on return.

- [ ] Before enabling correction run a moving target into a rocket during its own move. Log velocity before impact, after impulse and after movement. Require a case where stock loses the push and the v19 reference keeps it. Do not count a run without an in-move impact as passing.
- [ ] Port 0009's accumulation and final velocity comparison into ChoicePawn. Gate recording, not ordinary damage, by the projectile context. Reset on every movement step. Repeat after shooter death and with a second unrelated push. Compare the projected velocity change with the v19 control and verify native and HexedNET controls remain unchanged.
- [ ] Run the same delayed LG head/body, Shock and projectile cases against TRUUTComp_v19 and the extension. Check server decisions, collision restoration on misses, damage counts and client fire release. Record measured conditions and differences in NETBENCH.md separately from published rankings.
- [ ] Stage both cores, selector, compressed outputs, UCL, pinned source archives, patches, scripts and licenses together. Fail before publication if any required file is missing. Document installation, next-spawn behavior, rollback and the tested TAM hash. Check the archive:

```bash
./build.sh "$tam" && bash test/core.sh && ./test/menu.sh "$tam"
tar -tzf "$OUTPUT_DIR/TUSHexedNET.tar.gz" > "$OUTPUT_DIR/files"
for p in TUSHexedNET TUSTruNet TUSNetSelect; do
    grep -Fxq "$p.u" "$OUTPUT_DIR/files" && grep -Fxq "$p.u.uz2" "$OUTPUT_DIR/files" || exit 1
done
if grep -qi 'TAMv45_Alpha.u' "$OUTPUT_DIR/files"; then exit 1; fi
sha256sum "$tam"
```

- [ ] In a temporary output omit TUSTruNet.u and require packaging to fail. Launch plain ReTAM without the selector, verify the original four entries and compare the original SHA-256. Review the scoped diff before handing off; do not deploy.

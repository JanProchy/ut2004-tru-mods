# TRUnet v15 for TUS TAM

Add TRUnet as a sixth per-player choice in F7 > NetCodeSettings > Netcode Mode.
Keep the four TUS modes and TUSHexedNET. Do not rebuild, patch or redistribute
TAMv45_Alpha.u. Target the 19 November build pinned by mod/tus-hexednet/build.sh.

## Compatibility gate

First prove that the existing selector mutator can install an AMPlayer subclass
and its AMPawn-derived ChoicePawn on a dedicated ReTAM server. Verify the server
can bracket each movement step (including replayed moves) and identify a TRUnet
projectile's impulse during that step. Check that TAM still accepts the controller
on join, respawn and spectating. If these hooks are inaccessible or require a
modified TAM, stop and report the specific blocker. Do not ship a weapons-only
port as v15.

## Packages and shot handling

Build TUSTruNet separately from the pinned WSUTComp V34 sources with the v15
netcode changes (patches 0002 and 0009). Port the required weapon, clock,
position history and collision logic, not the UTComp mutator, UI or game type.
Keep TAM-dependent adapters in TUSNetSelect. Register the additional package
with clients through the selector; include compressed output and corresponding
sources and licenses in the distribution. Fail the build on incompatible inputs.

Track all targets regardless of their own choice. The weapon issued at spawn
determines the shot protocol. Only its netcode processes the shot. Preserve
server validation of client reports, head and body decisions, fire/stop retries
and projectile catch-up. Restore collision state after each rewind.

Apply the v15 velocity correction on the target, only for pushes caused by
TRUnet projectiles during its own move. Attribute by projectile, not the
shooter's current choice or the target's mode. Preserve unrelated pushes and
avoid applying the same impulse twice.

## Selection and checks

Keep TAM's saved 0-3 index separate. Migrate existing HexedNET preferences
without changing the default. Validate the choice on the server. Change weapons
at the next spawn except for the initial late preference, which may swap once
while retaining ammo. Leave weapons without a replacement alone.

Extend the existing two-client menu test to cover all six entries, saved choices,
late joins, mode changes and actual loadouts. Exercise TRUnet against both TUS
and HexedNET in both directions. Compare lagged Lightning Gun body/head shots,
Shock and projectile impacts with TRUUTComp_v19. Measure velocity after a moving
target runs into a rocket, with non-TRUnet shots as controls. Verify no duplicate
damage and unchanged TAM hash. Removing the selector must restore plain ReTAM.

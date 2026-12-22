#!/usr/bin/env python3
"""Generates DM-NetBench.t3d: the NetBench arena.

One flat, open hall, so the bench target never runs into geometry while it strafes. NBMut.PickSpots scores
every pair of PathNodes/PlayerStarts; the nodes here are laid out so the scoring lands on known pairs:

- main line (y=0): an anchor node and nodes at the distances the weapon profiles prefer (700-1600 uu).
  Every such pair has the whole leash free on both sides, so it scores the maximum for normal aims.
- move test (aim=move): a target node 300 uu from the north wall, its shooter node on the same line; only
  the move test rewards a wall beside the target, and the wall cuts the node's open space for every other
  aim, so other tests never pick it.
- lie-wall test: a freestanding wall in the south part with a node 400 uu in front of it and one 400 uu
  behind it (800 uu apart, no line of sight).
Usage: make_t3d.py OUT.t3d                      DM-NetBench (suite std2; its .ut2 never changes)
       make_t3d.py --ride OUT.t3d LIFTBOX.t3d   DM-NetBench2: the same hall plus two sealed rooms far from it
- lift room: a lift (StandOpenTimed, 512 uu in 1 s) beside a ledge, for the aims move-lift and lift-*
- pad room: two jump pads. Each throws the player beside the other one, so running to the nearest pad is a circuit
  of run, launch, flight and landing, for the aim move-pad
Each room has one PathNode, the shooter's. PickSpots needs two that see each other (or two within 1400 uu behind a wall),
so every aim of the hall picks the same spots on both maps. LIFTBOX.t3d is the lift's platform (a static mesh).
build.sh builds DM-NetBench2.ut2 from them (Linux, no UnrealEd window).
"""
import sys

HALL = (-4096, 4096, -3072, 3072, 0, 1536)   # x0 x1 y0 y1 z0 z1
FLOOR_TEX = "ArenaTex.walkway2"
WALL_TEX = "ArenaTex.dirtyblocks3"
CEIL_TEX = "ArenaTex.coalrock"
NODE_Z = 50
ANCHOR_X = -800
DISTS = [700, 800, 900, 1000, 1600]
LIE_WALL = (-1000, 1000, -2264, -2136)        # x0 x1 y0 y1, full height
MOVE_Y = HALL[3] - 300


LIFT_ROOM = (-1600, 1600, -13200, -10800, 0, 1536)
LIFT_AT = (0, -12000)
LIFT_HALF = (160, 160, 8)                     # platform half size
LIFT_TRAVEL = 512
PAD_ROOM = (-1800, 1800, 10800, 13200, 0, 1536)
# pad, where it throws the player
PADS = [((-700, 12200), (400, 12200)), ((700, 11850), (-400, 11850))]


def f(v):
    return "%+013.6f" % v


def vec(v):
    return ",".join(f(c) for c in v)


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def box_polys(x0, x1, y0, y1, z0, z1, tex):
    """Six faces of an axis-aligned box in brush-local coordinates, normals pointing out of the box.
    tex(face) gives the texture of a face: 'floor', 'ceil' or 'wall' (as seen from inside the hall)."""
    faces = {
        "-x": [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
        "+x": [(x1, y1, z0), (x1, y1, z1), (x1, y0, z1), (x1, y0, z0)],
        "-y": [(x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (x0, y0, z0)],
        "+y": [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)],
        "-z": [(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)],
        "+z": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
    }
    out = []
    for name, v in faces.items():
        n = cross(sub(v[1], v[0]), sub(v[2], v[0]))
        l = sum(c * c for c in n) ** 0.5
        n = tuple(c / l for c in n)
        axis = {"x": 0, "y": 1, "z": 2}[name[1]]
        assert abs(n[axis]) > 0.99 and (n[axis] > 0) == (name[0] == "+"), (name, n)
        if axis == 2:
            u, w = (1, 0, 0), (0, -1, 0)
        elif axis == 0:
            u, w = (0, 1, 0), (0, 0, -1)
        else:
            u, w = (1, 0, 0), (0, 0, -1)
        kind = {"-z": "floor", "+z": "ceil"}.get(name, "wall")
        out.append((tex(kind), v[0], n, u, w, v))
    return out


def brush(name, csg, loc, polys):
    s = [f"Begin Actor Class=Brush Name={name}",
         f"    CsgOper={csg}",
         "    MainScale=(SheerAxis=SHEER_ZX)",
         "    PostScale=(SheerAxis=SHEER_ZX)",
         f"    Location=(X={loc[0]:.6f},Y={loc[1]:.6f},Z={loc[2]:.6f})",
         f"    Begin Brush Name=Model_{name}",
         "       Begin PolyList"]
    for tex, origin, n, u, w, verts in polys:
        s += [f"          Begin Polygon Texture={tex} Flags=0",
              f"             Origin   {vec(origin)}",
              f"             Normal   {vec(n)}",
              f"             TextureU {vec(u)}",
              f"             TextureV {vec(w)}"]
        s += [f"             Vertex   {vec(v)}" for v in verts]
        s.append("          End Polygon")
    s += ["       End PolyList", "    End Brush", f"    Brush=Model'MyLevel.Model_{name}'", "End Actor"]
    return s


def actor(cls, name, loc, *props):
    s = [f"Begin Actor Class={cls} Name={name}",
         f"    Location=(X={loc[0]:.6f},Y={loc[1]:.6f},Z={loc[2]:.6f})"]
    s += ["    " + p for p in props]
    s.append("End Actor")
    return s


# How a jump pad looks and sounds, as on DM-Morpheus3: a glowing grid and light streaks rising from a metal base. Nothing
# here collides, so the pads throw as they did without it.
PAD_FX = """\
    Begin Object Class=SpriteEmitter Name=PadGrid{i}
        UseDirectionAs=PTDU_Normal
        UseColorScale=True
        FadeOut=True
        FadeIn=True
        Acceleration=(Z=75.000000)
        ColorScale(0)=(Color=(B=225,G=225,R=225,A=255))
        ColorScale(1)=(RelativeTime=1.000000,Color=(B=183,G=183,R=183,A=50))
        FadeOutStartTime=0.800000
        FadeInEndTime=0.100000
        MaxParticles=6
        StartSizeRange=(X=(Min=35.000000,Max=35.000000),Y=(Min=30.000000,Max=30.000000),Z=(Min=40.000000,Max=40.000000))
        Texture=Texture'EpicParticles.JumpPad.GridPlate'
        LifetimeRange=(Min=1.400000,Max=1.400000)
        WarmupTicksPerSecond=2.000000
        RelativeWarmupTime=2.000000
    End Object
    Emitters(0)=SpriteEmitter'MyLevel.PadGrid{i}'
    Begin Object Class=SpriteEmitter Name=PadStreaks{i}
        UseDirectionAs=PTDU_Right
        UseColorScale=True
        FadeOut=True
        FadeIn=True
        Acceleration=(Z=100.000000)
        ColorScale(0)=(Color=(B=209,G=209,R=209))
        ColorScale(1)=(RelativeTime=1.000000,Color=(B=157,G=157,R=157))
        FadeOutStartTime=0.750000
        FadeInEndTime=0.200000
        MaxParticles=40
        StartLocationRange=(X=(Min=-30.000000,Max=30.000000),Y=(Min=-24.000000,Max=24.000000))
        StartSpinRange=(X=(Min=-0.250000,Max=-0.250000))
        StartSizeRange=(X=(Min=6.000000,Max=6.000000),Y=(Min=4.000000,Max=4.000000))
        Texture=Texture'EpicParticles.Beams.WhiteStreak01aw'
        LifetimeRange=(Min=1.250000,Max=1.500000)
        StartVelocityRange=(Z=(Max=200.000000))
        WarmupTicksPerSecond=2.000000
        RelativeWarmupTime=2.000000
    End Object
    Emitters(1)=SpriteEmitter'MyLevel.PadStreaks{i}'"""


def pad_fx(i, x, y):
    solid = ("bCollideActors=False", "bBlockActors=False", "bBlockKarma=False", "bBlockNonZeroExtentTraces=False",
             "bBlockZeroExtentTraces=False")
    return (actor("StaticMeshActor", f"PadBase{i}", (x, y, 0), "StaticMesh=StaticMesh'XGame_rc.AmmoChargerMesh'", *solid)
            + actor("Emitter", f"PadEmitter{i}", (x, y, 3), *PAD_FX.replace("{i}", str(i)).split("\n")))


def rooms(n):
    """Brushes and actors of the ride rooms; n: the first free Light number."""
    B, A = [], []
    tex = {"floor": FLOOR_TEX, "ceil": CEIL_TEX, "wall": WALL_TEX}
    for name, r in (("Brush3", LIFT_ROOM), ("Brush4", PAD_ROOM)):
        B += brush(name, "CSG_Subtract", (0, 0, 0), box_polys(*r, tex.get))
    lx, ly = LIFT_AT
    top = LIFT_TRAVEL + 2 * LIFT_HALF[2]
    # the ledge the lift leads to, 16 uu beside the platform and out of the shooter's line
    B += brush("Brush5", "CSG_Add", (0, 0, 0), box_polys(lx + 176, lx + 560, ly - 160, ly + 160, 0, top, lambda k: WALL_TEX))
    for i, r in enumerate((LIFT_ROOM, PAD_ROOM), 1):
        x, y = (r[0] + r[1]) / 2, (r[2] + r[3]) / 2
        A += actor("ZoneInfo", f"ZoneInfo{i}", (x, y, 1200), "AmbientBrightness=48", "bSoftKillZ=False")
        for dx in (-900, 900):
            A += actor("Light", f"Light{n}", (x + dx, y, r[5] - 96), "LightBrightness=180.000000",
                       "LightRadius=96.000000", "LightSaturation=255", "bStatic=True")
            n += 1
    A += actor("Mover", "BenchLift", (lx, ly, LIFT_HALF[2]), "DrawType=DT_StaticMesh", "StaticMesh=StaticMesh'MyLevel.LiftBox'",
               f"KeyPos(1)=(Z={LIFT_TRAVEL}.000000)", f"BasePos=(X={lx}.000000,Y={ly}.000000,Z={LIFT_HALF[2]}.000000)",
               "MoveTime=1.000000", "StayOpenTime=1.500000", 'Tag="BenchLift"', 'InitialState="StandOpenTimed"')
    A += actor("LiftCenter", "LiftCenter0", (lx, ly, 2 * LIFT_HALF[2] + 48), 'LiftTag="BenchLift"')
    A += actor("LiftExit", "LiftExit0", (lx - 400, ly, NODE_Z), 'LiftTag="BenchLift"')
    A += actor("LiftExit", "LiftExit1", (lx + 368, ly, top + NODE_Z), 'LiftTag="BenchLift"', "SuggestedKeyFrame=1")
    A += actor("PathNode", "PathNode20", (lx, ly + 1000, NODE_Z))
    for i, ((px, py), (tx, ty)) in enumerate(PADS):
        A += actor("JumpSpot", f"JumpSpot{i}", (tx, ty, NODE_Z))
        A += actor("UTJumpPad", f"UTJumpPad{i}", (px, py, NODE_Z), f'ForcedPaths(0)="JumpSpot{i}"', "JumpZModifier=1.000000",
                   "JumpSound=Sound'wm_sounds.wm_BootJmp'")
        A += pad_fx(i, px, py)
    A += actor("PathNode", "PathNode21", (0, PAD_ROOM[2] + 250, NODE_Z))
    return B, A


def lift_box(out):
    """The platform as a static mesh, centred on its origin. The importer wants the opposite winding of a brush."""
    hx, hy, hz = LIFT_HALF
    s = ["Begin StaticMesh Name=LiftBox",
         f"    Version=2.000000 BoundingBox.Min.X={-hx:.6f} BoundingBox.Min.Y={-hy:.6f} BoundingBox.Min.Z={-hz:.6f}"
         f" BoundingBox.Max.X={hx:.6f} BoundingBox.Max.Y={hy:.6f} BoundingBox.Max.Z={hz:.6f}"]
    for tex, o, n, u, w, v in box_polys(-hx, hx, -hy, hy, -hz, hz, lambda k: FLOOR_TEX):
        uv = [(sum(a * b for a, b in zip(p, u)) / 256, sum(a * b for a, b in zip(p, w)) / 256) for p in v]
        for tri in ((2, 1, 0), (3, 2, 0)):
            s += ["    Begin Triangle", f"        Texture {tex}", "        SmoothingMask 0"]
            s += [f"        Vertex {k} " + " ".join(f"{c:.6f}" for c in (*v[i], *uv[i])) for k, i in enumerate(tri)]
            s.append("    End Triangle")
    s.append("End StaticMesh")
    open(out, "w", newline="\r\n").write("\n".join(s) + "\n")


def main(out, ride=False):
    x0, x1, y0, y1, z0, z1 = HALL
    L = ["Begin Map"]
    # builder brush (the editor expects one first)
    L += brush("Brush0", "CSG_Active", (0, 0, 0), box_polys(-128, 128, -128, 128, -128, 128, lambda k: FLOOR_TEX))
    # the hall: one subtracted box
    hall_tex = {"floor": FLOOR_TEX, "ceil": CEIL_TEX, "wall": WALL_TEX}
    L += brush("Brush1", "CSG_Subtract", (0, 0, 0), box_polys(x0, x1, y0, y1, z0, z1, hall_tex.get))
    # lie-wall: solid wall added back inside the hall
    wx0, wx1, wy0, wy1 = LIE_WALL
    L += brush("Brush2", "CSG_Add", (0, 0, 0), box_polys(wx0, wx1, wy0, wy1, z0, z1, lambda k: WALL_TEX))

    extra, actors = rooms(15) if ride else ([], [])
    L += extra
    L += ["Begin Actor Class=LevelInfo Name=LevelInfo0",
          f'    Title="NetBench Arena{" 2" if ride else ""}"',
          '    Author="TRU NetBench"',
          '    DefaultGameType="XGame.xDeathMatch"',
          "End Actor"]
    L += actor("ZoneInfo", "ZoneInfo0", (0, 0, 600), "AmbientBrightness=48", "bSoftKillZ=False")
    n = 0
    for lx in range(-3072, 3073, 1536):
        for ly in (-2048, 0, 2048):
            L += actor("Light", f"Light{n}", (lx, ly, z1 - 96), "LightBrightness=180.000000", "LightRadius=96.000000",
                       "LightSaturation=255", "bStatic=True")
            n += 1
    # main line
    nodes = [(ANCHOR_X, 0)] + [(ANCHOR_X + d, 0) for d in DISTS]
    # move test: target beside the north wall, its shooter 1600 uu along the wall
    nodes += [(0, MOVE_Y), (-1600, MOVE_Y)]
    # lie-wall: in front of and behind the wall
    wc = (wy0 + wy1) / 2
    nodes += [(0, wc + 400), (0, wc - 400)]
    for i, (nx, ny) in enumerate(nodes):
        L += actor("PathNode", f"PathNode{i}", (nx, ny, NODE_Z))
    # spawns: well inside the hall, away from the special nodes
    for i, (sx, sy) in enumerate([(-3000, -1200), (3000, -1200), (-3000, 1200), (3000, 1200)]):
        L += actor("PlayerStart", f"PlayerStart{i}", (sx, sy, NODE_Z), "Rotation=(Yaw=0)")
    L += actors
    L.append("End Map")
    open(out, "w", newline="\r\n").write("\n".join(L) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--ride":
        main(sys.argv[2], ride=True)
        lift_box(sys.argv[3])
    else:
        main(sys.argv[1])

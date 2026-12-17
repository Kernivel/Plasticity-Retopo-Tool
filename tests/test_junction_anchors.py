"""Run inside Blender: blender --background --python tests/test_junction_anchors.py

A vertex on every junction inside a side.

Two faces meeting along one side of a third leave a B-rep vertex in the
middle of that side. The angle test cannot see it (the side runs straight
through), so the grid used to resample the side evenly and miss it, while the
two neighbours each have a real corner there: the weld split.

`sides.split_at_junctions` cuts the side there, and the default grouping puts
the two pieces back into one group, so the generator and its side count do
not change. Only the vertex is new.
"""
import importlib
import os
import sys

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy
import mathutils

pr = importlib.import_module(os.path.basename(_ADDON_DIR))

FAILURES = []


def check(name, cond, extra=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


try:
    pr.unregister()
except Exception:
    pass
pr.register()

state = bpy.context.scene.plasticity_retop
sides_mod = pr.sides
sidematch = pr.sidematch
patchprep = pr.patchprep

MAIN, LEFT, RIGHT = 11, 22, 33
# MAIN is the square 0..2. LEFT and RIGHT sit under its bottom side and meet
# at (1, 0): a junction on a side that runs dead straight.
FANS = {
    MAIN: [((0, 0), (1, 0), (1, 1)), ((1, 0), (2, 0), (1, 1)),
           ((2, 0), (2, 2), (1, 1)), ((2, 2), (0, 2), (1, 1)),
           ((0, 2), (0, 0), (1, 1))],
    LEFT: [((0, -1), (1, -1), (1, 0)), ((0, -1), (1, 0), (0, 0))],
    RIGHT: [((1, -1), (2, -1), (2, 0)), ((1, -1), (2, 0), (1, 0))],
}


def build_mesh():
    """A triangle soup, every triangle its own vertices, as the bridge writes."""
    verts, tris, groups, face_ids = [], [], [], []
    for face_id, fan in FANS.items():
        loop_start = len(tris) * 3
        for (x0, y0), (x1, y1), (x2, y2) in fan:
            base = len(verts)
            verts.extend([(x0, y0, 0.0), (x1, y1, 0.0), (x2, y2, 0.0)])
            tris.append((base, base + 1, base + 2))
        groups.extend([loop_start, len(fan) * 3])
        face_ids.append(face_id)
    mesh = bpy.data.meshes.new("JunctionAnchors")
    mesh.from_pydata(verts, [], tris)
    mesh.update()
    mesh["groups"] = groups
    mesh["face_ids"] = face_ids
    return mesh


mesh = build_mesh()
JUNCTION = mathutils.Vector((1.0, 0.0, 0.0))


def has_point(points, target):
    return any((p - target).length < 1e-6 for p in points)


# --- off: the old behaviour -------------------------------------------------

plain = patchprep.prepare_patch(mesh, MAIN, 135.0, 0.0, 'ANGLE')
check("without the cut, the square has four sides", len(plain.sides) == 4,
      f"{len(plain.sides)}")
check("and no side ends on the junction",
      not any(has_point([s[0], s[-1]], JUNCTION) for s in plain.sides))

# --- on ------------------------------------------------------------------------

cut = patchprep.prepare_patch(mesh, MAIN, 135.0, 0.0, 'ANGLE', anchor_junctions=True)
check("with it, the bottom side is cut in two", len(cut.sides) == 5, f"{len(cut.sides)}")
check("one piece is marked as joined", cut.loops_joined[0].count(True) == 1,
      f"{cut.loops_joined}")
check("a side starts on the junction",
      any((s[0] - JUNCTION).length < 1e-6 for s in cut.sides))
check("each piece borders one face only",
      sorted(n for n in cut.loops_neighbours[0] if len(n) == 1 and n[0] in (LEFT, RIGHT))
      == [[LEFT], [RIGHT]], f"{cut.loops_neighbours[0]}")

state.side_groups = ""
slots = sidematch.side_slots(cut)
numbers = sidematch.group_numbers(slots, state)
runs = sidematch.group_runs(slots, numbers)
check("the default grouping gives the generator four sides again", len(runs) == 4,
      f"{runs}")
at_fault, message = sidematch.group_problems(slots, numbers)
check("and that grouping is valid", not at_fault, message)

run = next(r for r in runs if len(r) == 2)
subsides = [cut.sides[i] for i in run]
for total in (2, 3, 4, 7):
    counts = patchprep.allocate_group_segments(subsides, total)
    points = patchprep.group_side_points(subsides, counts)
    check(f"span {total}: the joined side keeps a vertex on the junction",
          has_point(points, JUNCTION) and len(points) == total + 1,
          f"{counts}")

# --- what must not change ----------------------------------------------------

both = patchprep.prepare_patch(mesh, MAIN, 135.0, 0.0, 'BOTH', anchor_junctions=True)
check("'Both' already has the junction as a corner: nothing joined",
      not any(both.loops_joined[0]), f"{both.loops_joined}")

ngon = patchprep.prepare_patch(mesh, MAIN, 135.0, 0.0, 'ANGLE', keep_holes=True)
check("off by default, as the n-gon path calls it", not any(ngon.loops_joined[0]))

# --- the pure helpers -----------------------------------------------------------

V = mathutils.Vector
positions = {0: V((0, 0, 0)), 1: V((0.05, 0, 0)), 2: V((1, 0, 0)), 3: V((2, 0, 0)),
             4: V((2, 2, 0)), 5: V((0, 2, 0))}
loop = [0, 1, 2, 3, 4, 5]
# The neighbour changes at 1 (too close to the corner) and at 2.
neighbours = [7, 8, 9, 9, 9, 9]
sides_in = [[0, 1, 2, 3], [3, 4], [4, 5], [5, 0]]
got, joined = sides_mod.split_at_junctions(sides_in, loop, positions, neighbours)
check("a junction within a tenth of the side of its end is skipped",
      got[0] == [0, 1, 2] and got[1] == [2, 3], f"{got}")
check("joined flags line up with the sides", joined == [False, True, False, False, False],
      f"{joined}")

got, joined = sides_mod.split_at_junctions(sides_in, loop, positions, neighbours,
                                           min_length=1.5)
check("and so is one closer than min_length", got == sides_in, f"{got}")

check("default numbers step only on unjoined sides",
      sidematch._default_numbers([False, True, False, False]) == [1, 1, 2, 3])
check("a joined first side wraps round to the last group",
      sidematch._default_numbers([True, False, False, True]) == [2, 1, 2, 2])
check("no joined side is the plain numbering",
      sidematch._default_numbers([False] * 4) == [1, 2, 3, 4])
check("a face framed by four surfaces gets one group per surface",
      sidematch._neighbour_numbers([5, 5, 6, 6, 6, 7, 8, 8]) == [1, 1, 2, 2, 2, 3, 4, 4],
      sidematch._neighbour_numbers([5, 5, 6, 6, 6, 7, 8, 8]))
check("a surface across the loop's start wraps to the last group",
      sidematch._neighbour_numbers([8, 5, 5, 6, 7, 8]) == [4, 1, 1, 2, 3, 4])
check("five surfaces keep the sides",
      sidematch._neighbour_numbers([1, 2, 3, 4, 5]) is None)
check("a side with no neighbour keeps the sides",
      sidematch._neighbour_numbers([1, 1, None, 2, 3]) is None)
check("four sides or fewer are left alone",
      sidematch._neighbour_numbers([1, 1, 2, 3]) is None)

# A pinned piece sets the density of the rest of its group.
pieces = [[V((0, 0, 0)), V((6, 0, 0))], [V((6, 0, 0)), V((10, 0, 0))]]
total = pr.operators._pinned_group_total(pieces, {0: 6})
check("a free piece takes the pinned piece's density, not what is left",
      total == 10, total)
total = pr.operators._pinned_group_total(pieces, {1: 1})
check("and keeps at least one segment", total == 3, total)
sliver = [[V((0, 0, 0)), V((2, 0, 0)), V((4, 0, 0)), V((5.99, 0, 0)), V((6, 0, 0))],
          [V((6, 0, 0)), V((10, 0, 0))]]
total = pr.operators._pinned_group_total(sliver, {0: 4}, {0: sliver[0]})
check("a sliver next to the junction does not count toward the density",
      total == 6, total)

# Smooth: rows bent by unevenly spaced sides come out straighter.
import math  # noqa: E402
geometry = pr.geometry


def arc(a0, a1, shares):
    return [V((math.cos(math.radians(a0 + (a1 - a0) * f)),
               math.sin(math.radians(a0 + (a1 - a0) * f)), 0)) for f in shares]


even = [i / 6 for i in range(7)]
grid = geometry.coons_patch_grid(
    arc(225, 315, [0, 0.3, 0.55, 0.75, 0.85, 0.93, 1.0]),
    arc(315, 405, [0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0]),
    arc(45, 135, even), arc(135, 225, even), 6, 6)
index_of = {}
grid_verts = []
for vi in range(7):
    for ui in range(7):
        index_of[(ui, vi)] = len(grid_verts)
        grid_verts.append(grid[vi][ui].copy())
grid_faces = [(index_of[(u, v)], index_of[(u + 1, v)], index_of[(u + 1, v + 1)],
               index_of[(u, v + 1)]) for v in range(6) for u in range(6)]
rim = [i for (u, v), i in index_of.items() if u in (0, 6) or v in (0, 6)]


class FlatSurface:
    def find_nearest(self, point):
        return V((point.x, point.y, 0.0)), V((0, 0, 1)), 0, 0.0


def bend(points):
    total = 0.0
    for v in range(7):
        for u in range(1, 6):
            total += (points[index_of[(u - 1, v)]] + points[index_of[(u + 1, v)]]
                      - 2 * points[index_of[(u, v)]]).length_squared
    for u in range(7):
        for v in range(1, 6):
            total += (points[index_of[(u, v - 1)]] + points[index_of[(u, v + 1)]]
                      - 2 * points[index_of[(u, v)]]).length_squared
    return total


smoothed = [p.copy() for p in grid_verts]
moved = geometry.smooth_interior_points(smoothed, grid_faces, rim, FlatSurface(), 8)
check("Smooth straightens rows bent by uneven sides",
      moved > 0 and bend(smoothed) < 0.8 * bend(grid_verts),
      f"{bend(grid_verts):.4f} -> {bend(smoothed):.4f}")
check("and never moves the boundary",
      all((smoothed[i] - grid_verts[i]).length < 1e-12 for i in rim))
check("0 passes is off",
      geometry.smooth_interior_points([p.copy() for p in grid_verts], grid_faces, rim,
                                      FlatSurface(), 0) == 0)

# --- A partial match never doubles an end it already reaches ---
V = mathutils.Vector
side_line = [V((x * 0.1, 0.0, 0.0)) for x in range(11)]
# Covers the start and stops short of the end.
pool = [V((0.0, 0.0, 0.0)), V((0.4, 0.0, 0.0)), V((0.8, 0.0, 0.0))]
got, _reason = pr.mesh_build.match_side_to_points(pool, side_line, 0.01, partial=True)
steps = [(b - a).length for a, b in zip(got, got[1:])] if got else []
check("a partial match adds no zero-length segment",
      bool(steps) and min(steps) > 0.05, f"{[round(s, 3) for s in steps]}")
check("and still ends on both corners",
      bool(got) and got[0] == side_line[0] and got[-1] == side_line[-1])

bpy.data.meshes.remove(mesh)

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILED: {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

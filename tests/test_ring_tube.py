"""Run inside Blender: blender --background --python tests/test_ring_tube.py

A tube's rows follow its axis: each row stays perpendicular to the tube.
A flat annulus keeps rows blended from its rims.
"""
import os
import sys
import importlib
import math

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy
import mathutils
from mathutils.bvhtree import BVHTree

pr = importlib.import_module(os.path.basename(_ADDON_DIR))

FAILURES = []


def check(name, cond, extra=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


ring = pr.generators.ring
TUBE_R = 0.5
STEPS_ALONG, STEPS_ROUND = 200, 48


def swept_tube(centre, tangent, length):
    """A tube of radius TUBE_R along a planar centreline in XY."""
    def point(s, v):
        t = tangent(s)
        side = mathutils.Vector((-t.y, t.x, 0.0))
        up = mathutils.Vector((0.0, 0.0, 1.0))
        return centre(s) + TUBE_R * (math.cos(v) * side + math.sin(v) * up)

    verts = [point(length * a / STEPS_ALONG, 2 * math.pi * b / STEPS_ROUND)
             for a in range(STEPS_ALONG + 1) for b in range(STEPS_ROUND)]
    polys = [(a * STEPS_ROUND + b, a * STEPS_ROUND + (b + 1) % STEPS_ROUND,
              (a + 1) * STEPS_ROUND + (b + 1) % STEPS_ROUND,
              (a + 1) * STEPS_ROUND + b)
             for a in range(STEPS_ALONG) for b in range(STEPS_ROUND)]
    return point, BVHTree.FromPolygons(verts, polys)


def rim(point, s, count=96):
    points = [point(s, 2 * math.pi * k / count) for k in range(count)]
    return [points + [points[0]]]


def rows_of(result, across):
    around = len(result.verts) // (across + 1)
    return [result.verts[r * around:(r + 1) * around] for r in range(across + 1)]


# ---------------------------------------------------------------------------
# An S-shaped tube: rims parallel, middle at 30 degrees
# ---------------------------------------------------------------------------
L, H = 8.0, 3.0


def s_centre(s):
    return mathutils.Vector((s, H * (1 - math.cos(math.pi * s / L)) / 2, 0.0))


def s_tangent(s):
    return mathutils.Vector(
        (1.0, H * math.pi / (2 * L) * math.sin(math.pi * s / L), 0.0)).normalized()


s_point, s_bvh = swept_tube(s_centre, s_tangent, L)
ACROSS = 16
result = ring.RingGenerator().generate(
    [rim(s_point, 0.0), rim(s_point, L)],
    {"span_u": 24, "span_v": ACROSS}, bvh=s_bvh)
worst_tilt = 0.0
for row in rows_of(result, ACROSS):
    normal = ring.loop_area_vector(row).normalized()
    middle = sum(row, mathutils.Vector()) / len(row)
    s = min((L * k / 400 for k in range(401)),
            key=lambda s: (s_centre(s) - middle).length)
    cosine = min(1.0, abs(normal.dot(s_tangent(s))))
    worst_tilt = max(worst_tilt, math.degrees(math.acos(cosine)))
check("S-tube rows stay perpendicular to the tube",
      worst_tilt < 2.0, f"worst {worst_tilt:.2f} deg")

off_tube = 0.0
for v in result.verts:
    s = min((L * k / 400 for k in range(401)),
            key=lambda s: (s_centre(s) - v).length)
    off_tube = max(off_tube, abs((s_centre(s) - v).length - TUBE_R))
check("every vertex lies on the tube", off_tube < 2e-2, f"{off_tube:.4f}")

# ---------------------------------------------------------------------------
# A quarter bend: rows evenly stepped round it
# ---------------------------------------------------------------------------
BEND_R = 3.0


def q_centre(s):
    return mathutils.Vector((BEND_R * math.cos(s / BEND_R),
                             BEND_R * math.sin(s / BEND_R), 0.0))


def q_tangent(s):
    return mathutils.Vector((-math.sin(s / BEND_R), math.cos(s / BEND_R), 0.0))


Q_LEN = BEND_R * math.pi / 2
q_point, q_bvh = swept_tube(q_centre, q_tangent, Q_LEN)
ACROSS = 12
result = ring.RingGenerator().generate(
    [rim(q_point, 0.0), rim(q_point, Q_LEN)],
    {"span_u": 24, "span_v": ACROSS}, bvh=q_bvh)
rows = rows_of(result, ACROSS)
worst_step = 1.0
for i in range(len(rows[0])):
    angles = [math.atan2(row[i].y, row[i].x) for row in rows]
    steps = [b - a for a, b in zip(angles, angles[1:])]
    worst_step = max(worst_step, max(steps) / min(steps))
check("quarter-bend rows are evenly stepped",
      worst_step < 1.15, f"ratio {worst_step:.3f}")
check("the rims are kept",
      all(abs(math.atan2(p.y, p.x)) < 1e-6 for p in rows[0])
      and all(abs(math.atan2(p.y, p.x) - math.pi / 2) < 1e-6 for p in rows[-1]))

# ---------------------------------------------------------------------------
# No axis: flat annulus and off-centre hole
# ---------------------------------------------------------------------------


def circle(radius, count, centre=(0.0, 0.0)):
    return [mathutils.Vector((centre[0] + radius * math.cos(2 * math.pi * k / count),
                              centre[1] + radius * math.sin(2 * math.pi * k / count),
                              0.0))
            for k in range(count)]


check("a flat annulus has no tube axis",
      ring.tube_axis(circle(2.0, 64), circle(1.0, 64)) is None)
check("nor does an off-centre hole",
      ring.tube_axis(circle(2.0, 64), circle(0.5, 64, (0.8, 0.3))) is None)
straight = ring.tube_axis(circle(1.0, 64), [p + mathutils.Vector((0, 0, 4))
                                             for p in circle(1.0, 64)])
check("a straight tube's axis is a straight line",
      straight is not None
      and all(abs(p.x) < 1e-6 and abs(p.y) < 1e-6 for p, _t in straight))

print()
if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
else:
    print("=== ALL CHECKS PASSED")
    sys.exit(0)

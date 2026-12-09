"""Run inside Blender: blender --background --python tests/test_parallel_rungs.py

A matched side lends its spacing to the side across from it.
"""
import os
import sys
import importlib

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import mathutils

pr = importlib.import_module(os.path.basename(_ADDON_DIR))
quad = importlib.import_module(os.path.basename(_ADDON_DIR) + ".generators.quad")
wedge = importlib.import_module(os.path.basename(_ADDON_DIR) + ".generators.wedge")
triangle = importlib.import_module(os.path.basename(_ADDON_DIR) + ".generators.triangle")
geometry = pr.geometry

FAILURES = []


def check(name, cond, extra=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


V = mathutils.Vector

# A 4 x 2 rectangle. The bottom is matched, unevenly spaced.
MATCHED_X = [0.0, 0.3, 1.5, 2.0, 4.0]
bottom = [V((x, 0.0, 0.0)) for x in MATCHED_X]
right = [V((4.0, 0.0, 0.0)), V((4.0, 2.0, 0.0))]
top = [V((4.0 - i * 0.25, 2.0, 0.0)) for i in range(17)]
left = [V((0.0, 2.0, 0.0)), V((0.0, 0.0, 0.0))]

result = quad.QuadGenerator().generate([bottom, right, top, left],
                                       {"span_u": 4, "span_v": 2})
nu = 5
skew = max(abs(result.verts[i].x - result.verts[i + 2 * nu].x) for i in range(nu))
check("quad rungs run straight across a matched side", skew < 1e-6, f"{skew:.6f}")
middle = [round(result.verts[i + nu].x, 6) for i in range(nu)]
check("the middle row keeps the matched spacing",
      middle == MATCHED_X, middle)

# Neither side kept: even spacing, as before.
plain = quad.QuadGenerator().generate(
    [[V((0.0, 0.0, 0.0)), V((4.0, 0.0, 0.0))], right, top, left],
    {"span_u": 4, "span_v": 2})
xs = [round(plain.verts[i].x, 6) for i in range(nu)]
check("unmatched sides stay evenly spaced", xs == [0.0, 1.0, 2.0, 3.0, 4.0], xs)

# Both sides kept: neither is moved.
kept_top = [V((x, 2.0, 0.0)) for x in reversed([0.0, 1.0, 1.2, 3.0, 4.0])]
both = quad.QuadGenerator().generate([bottom, right, kept_top, left],
                                     {"span_u": 4, "span_v": 2})
check("two kept sides are both reproduced",
      [round(both.verts[i].x, 6) for i in range(nu)] == MATCHED_X
      and [round(both.verts[i + 2 * nu].x, 6) for i in range(nu)]
      == [0.0, 1.0, 1.2, 3.0, 4.0])

# The helper on its own.
first, second = geometry.resample_opposite_pair(
    bottom, [V((x * 0.5, 1.0, 0.0)) for x in range(9)], 5)
check("the free side copies the kept side's shares",
      [round(p.x, 6) for p in second] == [x / 1.0 for x in MATCHED_X],
      [round(p.x, 6) for p in second])

# Wedge: the two curves face each other.
lower = [V((x, 0.0, 0.0)) for x in MATCHED_X]
upper = [V((4.0 - i * 0.5, 1.0, 0.0)) for i in range(9)]
upper[0] = V((4.0, 0.0, 0.0))
upper[-1] = V((0.0, 0.0, 0.0))
w = wedge.WedgeGenerator().generate([lower, upper], {"span_u": 4, "span_v": 2})
check("wedge generates", len(w.faces) == 8, len(w.faces))

# Triangle: the two sides meeting at the apex face each other.
t = triangle.TriangleGenerator().generate(
    [[V((0.0, 0.0, 0.0)), V((2.0, 0.0, 0.0))],
     [V((2.0, 0.0, 0.0)), V((1.8, 0.4, 0.0)), V((1.0, 2.0, 0.0))],
     [V((1.0, 2.0, 0.0)), V((0.0, 0.0, 0.0))]],
    {"span": 2})
apex_side = [t.verts[i] for i in t.boundary_local_indices]
check("triangle keeps the matched side's middle point",
      any((p - V((1.8, 0.4, 0.0))).length < 1e-6 for p in apex_side))

print()
if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

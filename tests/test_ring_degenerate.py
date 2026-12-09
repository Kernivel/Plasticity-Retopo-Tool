"""Run inside Blender: blender --background --python tests/test_ring_degenerate.py

A ring whose matched rims cannot agree must still generate, and a generator
error during a hover must never end the session.
"""
import os
import sys
import math
import importlib

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy
import mathutils

pr = importlib.import_module(os.path.basename(_ADDON_DIR))
ring = pr.generators.ring

try:
    pr.unregister()
except Exception:
    pass
pr.register()

FAILURES = []


def check(name, cond, extra=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def circle(radius, count):
    points = [mathutils.Vector((radius * math.cos(2 * math.pi * i / count),
                                radius * math.sin(2 * math.pi * i / count), 0.0))
              for i in range(count)]
    return points + [points[0].copy()]


def generates(loops, settings):
    try:
        return ring.RingGenerator().generate(loops, settings)
    except ValueError as exc:
        print("   raised:", exc)
        return None


# Every side pinned, pins not making the total: the pins are dropped whole.
check("all sides pinned short of the total: pins dropped",
      ring.allocate_segments([1.0, 1.0], 6, {0: 2, 1: 2}) == [3, 3],
      ring.allocate_segments([1.0, 1.0], 6, {0: 2, 1: 2}))
check("all sides pinned to the total: pins kept",
      ring.allocate_segments([1.0, 1.0], 4, {0: 1, 1: 3}) == [1, 3],
      ring.allocate_segments([1.0, 1.0], 4, {0: 1, 1: 3}))

# Both rims matched to neighbours with different counts.
result = generates([[circle(2.0, 16)], [circle(1.0, 12)]],
                   {"span_u": 16, "span_v": 2, "locked_loops": [0, 1],
                    "matched_sides": {0: {0: 16}, 1: {0: 12}}})
check("both rims matched with different counts still generates", result is not None)
if result is not None:
    check("and keeps the lead rim's count", len(result.verts) == 16 * 3,
          len(result.verts))

# A matched rim with fewer points than the other loop has sides.
outer = circle(2.0, 16)
result = generates([[outer[:9], outer[8:]], [circle(1.0, 12)]],
                   {"span_u": 4, "span_v": 2, "locked_loops": [1],
                    "matched_sides": {1: {0: 2}}})
check("a matched rim too short for the band still generates", result is not None)

# The safety net: a generator error becomes a refused patch, never an exception.
state = bpy.context.scene.plasticity_retop


class Broken:
    name = "Broken"


def explode():
    raise ValueError("boom")


check("a generator error is caught and returns None",
      pr.operators._generate_safely(state, Broken(), explode) is None)
check("and the panel says why", "boom" in state.generator_note, state.generator_note)

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURE(S):")
    for name in FAILURES:
        print("  -", name)
    sys.exit(1)
print("=== ALL CHECKS PASSED")

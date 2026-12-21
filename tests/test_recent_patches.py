"""Run inside Blender: blender --background --factory-startup --python tests/test_recent_patches.py

Remembering the spans of the last committed patches.

A new patch of about the same size as one of the last five committed starts
with its spans; a quad turned a quarter gets U and V swapped. A patch of
another size keeps its defaults.
"""
import os
import sys
import importlib

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy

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
ops = pr.operators

# Four separate rectangles, so nothing propagates or matches between them:
# (face id, x offset, width along X, height along Y).
RECTS = [(1, 0.0, 4.0, 1.0), (2, 10.0, 1.0, 4.0), (3, 20.0, 4.2, 1.1), (4, 30.0, 10.0, 1.0)]
verts, tris = [], []
for _fid, x, w, h in RECTS:
    base = len(verts)
    verts += [(x, 0.0, 0.0), (x + w, 0.0, 0.0), (x + w, h, 0.0), (x, h, 0.0)]
    tris += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
mesh = bpy.data.meshes.new("Rects")
mesh.from_pydata(verts, [], tris)
mesh.update()
mesh["groups"] = [value for k in range(len(RECTS)) for value in (k * 6, 6)]
mesh["face_ids"] = [fid for fid, *_ in RECTS]
obj = bpy.data.objects.new("Rects", mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj

ops.enter_session_object(bpy.context, obj)
state.ngon_mode = False
state.recent_patches = ""


def along_long_side(face_id):
    """(span along the long dimension, span along the short one)."""
    lengths = ops._last_side_lengths[(obj.name, face_id)]
    u_long = lengths[0] + lengths[2] > lengths[1] + lengths[3]
    return (state.span_u, state.span_v) if u_long else (state.span_v, state.span_u)


ops.set_active_patch(bpy.context, obj, 1)
check("patch 1 is a quad", state.generator_name == "Quad", state.generator_name)
long_side, short_side = along_long_side(1)
if long_side == state.span_u:
    state.span_u, state.span_v = 9, 3
else:
    state.span_u, state.span_v = 3, 9
bpy.ops.retop.commit_patch()
check("the commit is remembered", len(ops._recent_patches(state)) == 1, state.recent_patches)

ops.set_active_patch(bpy.context, obj, 2)
check("a quarter-turned copy gets U and V swapped", along_long_side(2) == (9, 3),
      along_long_side(2))
# Which side a patch starts on is the corner order's: test the swap directly.
spans, note = ops.recall_recent_spans(state, "Quad", [1.0, 4.0, 1.0, 4.0])
check("U and V are swapped when the sides come the other way round",
      spans == {"span_u": 3, "span_v": 9} and "swapped" in note, (spans, note))
bpy.ops.retop.clear_preview()

ops.set_active_patch(bpy.context, obj, 3)
check("a patch a few percent larger takes the spans", along_long_side(3) == (9, 3),
      along_long_side(3))
bpy.ops.retop.clear_preview()

ops.set_active_patch(bpy.context, obj, 4)
check("a patch of another size keeps its defaults", along_long_side(4) != (9, 3),
      along_long_side(4))
check("with no note", state.recent_note == "", state.recent_note)
bpy.ops.retop.clear_preview()

state.reuse_recent_patches = False
ops.set_active_patch(bpy.context, obj, 3)
check("switched off, nothing is reused", along_long_side(3) != (9, 3), along_long_side(3))
bpy.ops.retop.clear_preview()
state.reuse_recent_patches = True

for _ in range(7):
    ops.remember_recent_patch(state, "Quad", [float(_ + 2)] * 4, {"span_u": 2, "span_v": 2})
check("only the last five are kept", len(ops._recent_patches(state)) == ops.RECENT_PATCHES,
      len(ops._recent_patches(state)))

ops.end_session(bpy.context)
pr.unregister()

if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

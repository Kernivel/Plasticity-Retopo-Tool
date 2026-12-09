"""Run inside Blender: blender --background --python tests/test_fingerprint_reuse.py

Reusing a fingerprint, so a large model stays fluid.

The exact fingerprint copies and CRCs every vertex. Draw handlers, hovers and
the session timer ask for it many times a second, so inside
`patch_data.fast_fingerprints()` a recent result is reused. That is only safe
if every way the mesh can change still gets through:

- a count change, always;
- a depsgraph update naming the mesh: Edit Mode, a bridge refresh, a tool;
- undo, redo and load (`touch_all`);
- and, for a write nothing reported, `FINGERPRINT_TTL`.

Outside the block nothing changes: every call is exact.

Also pins the two draw-side caches: the dashed cracks and the arrays the CAD
lines are drawn from.
"""
import os
import sys
import importlib

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy
import bmesh
import mathutils

pr = importlib.import_module(os.path.basename(_ADDON_DIR))
patch_data = pr.patch_data
overlay = pr.overlay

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

verts = [
    (0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (4.0, 3.0, 0.0), (0.0, 3.0, 0.0),
    (0.0, -1.0, 0.0), (4.0, -1.0, 0.0),
]
a0, a1, a2, a3, b0, b1 = range(6)
tris = [(a0, a1, a2), (a0, a2, a3), (b0, b1, a1), (b0, a1, a0)]

mesh = bpy.data.meshes.new("ReuseMesh")
mesh.from_pydata(verts, [], tris)
mesh.update()
mesh["groups"] = [0, 6, 6, 6]
mesh["face_ids"] = [1, 2]
obj = bpy.data.objects.new("ReuseObj", mesh)
bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.update()


def move_silently(index, offset):
    """Move a vertex the way nothing reports: no update, no depsgraph."""
    coords = [0.0] * (3 * len(mesh.vertices))
    mesh.vertices.foreach_get("co", coords)
    coords[3 * index] += offset
    mesh.vertices.foreach_set("co", coords)


def fast():
    with patch_data.fast_fingerprints():
        return patch_data.geometry_fingerprint(mesh)


# --- outside the block: always exact ----------------------------------------
before = patch_data.geometry_fingerprint(mesh)
move_silently(a2, 0.5)
check("outside the block every call is exact",
      patch_data.geometry_fingerprint(mesh) != before)

# --- inside: reused, until something says the mesh changed --------------------
seen = fast()
move_silently(a2, 0.5)
check("inside the block a recent fingerprint is reused", fast() == seen)

patch_data.touch(mesh.name)
check("a touch makes the next one exact", fast() != seen)

seen = fast()
move_silently(a2, 0.5)
ttl = patch_data.FINGERPRINT_TTL
patch_data.FINGERPRINT_TTL = 0.0
check("an unreported write is seen once the memo is too old", fast() != seen)
patch_data.FINGERPRINT_TTL = ttl

seen = fast()
mesh.vertices.add(1)
check("a count change is always seen", fast() != seen)

seen = fast()
move_silently(a2, 0.5)
patch_data.touch_all()
check("undo, redo and load drop every memo", fast() != seen)

seen = fast()
mesh["face_ids"] = [7, 8]
check("a Refresh that only renames faces is seen at once", fast() != seen)
mesh["face_ids"] = [1, 2]

# --- the depsgraph handler ---------------------------------------------------
seen = fast()
mesh.vertices[a2].co.x += 0.5
mesh.update()
bpy.context.view_layer.update()
check("a reported write reaches the memo through the depsgraph", fast() != seen)

# --- Edit Mode: the round trip the session re-reads patches after --------------
# The source can be edited in Edit Mode; leaving it must change what the
# pickers and the timer read, or the session never re-tracks the surfaces.
analysis = None
with patch_data.fast_fingerprints():
    analysis = patch_data.analyse(mesh)
old_x = analysis.positions[a2].x
seen = fast()

bpy.context.view_layer.objects.active = obj
obj.select_set(True)
edit_ok = True
try:
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.verts[a2].co.x += 1.0
    bmesh.update_edit_mesh(mesh)
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()
except RuntimeError as exc:  # no window to enter Edit Mode in
    edit_ok = False
    print("Edit Mode unavailable here:", exc)

if edit_ok:
    after = fast()
    check("leaving Edit Mode changes the reused fingerprint", after != seen)
    with patch_data.fast_fingerprints():
        analysis = patch_data.analyse(mesh)
    check("and the parse the pickers read follows the edit",
          abs(analysis.positions[a2].x - (old_x + 1.0)) < 1e-5,
          (old_x, analysis.positions[a2].x))
    with patch_data.fast_fingerprints():
        signature = pr.mesh_build.source_signature(mesh)
    check("so the session timer's signature sees it too",
          signature == pr.mesh_build.source_signature(mesh))

# --- the dashed cracks: one dashing per crack report ---------------------------
mb = pr.mesh_build
fake = [(1, 2, [mathutils.Vector((0, 0, 0)), mathutils.Vector((1, 0, 0))])]
real_crack_edges = mb.crack_edges
mb.crack_edges = lambda _obj: fake
try:
    first = mb.crack_segments(obj, 0.1)
    check("the dashes are cached", mb.crack_segments(obj, 0.1) is first)
    check("a new dash length re-dashes", mb.crack_segments(obj, 0.2) is not first)
    fake = [(1, 2, [mathutils.Vector((0, 0, 0)), mathutils.Vector((2, 0, 0))])]
    check("a new crack report re-dashes",
          mb.crack_segments(obj, 0.2)[-1].x > 1.0)
finally:
    mb.crack_edges = real_crack_edges

# --- the CAD lines as arrays -------------------------------------------------
points = [mathutils.Vector((1, 2, 3)), mathutils.Vector((-4, 5, 0.5))]
matrix = (mathutils.Matrix.Translation((1, 0, -2))
          @ mathutils.Matrix.Rotation(0.7, 4, 'Z')
          @ mathutils.Matrix.Diagonal((2, 2, 2, 1)))
world = overlay._to_world(points, matrix)
expected = [matrix @ p for p in points]
check("the array path moves points like `matrix @ point`",
      all((mathutils.Vector(tuple(w)) - e).length < 1e-4 for w, e in zip(world, expected)))
check("a cached list is turned into an array once",
      overlay._as_array(points) is overlay._as_array(points))
check("an uncached list is not kept",
      overlay._as_array(points, cache=False) is not overlay._as_array(points, cache=False))
check("an empty list draws nothing", len(overlay._to_world([], matrix)) == 0)


class FakeView:
    view_matrix = mathutils.Matrix.Translation((0, 0, -10))


lifted = overlay._towards_viewer(world, FakeView())
inverse = FakeView.view_matrix.inverted()
towards = inverse.col[2].to_3d().normalized()
origin = inverse.translation
old_way = [p + towards * ((p - origin).length * overlay.DEPTH_NUDGE) for p in expected]
check("the nudge towards the viewer matches the per-point formula",
      all((mathutils.Vector(tuple(n)) - o).length < 1e-4 for n, o in zip(lifted, old_way)))

print()
if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

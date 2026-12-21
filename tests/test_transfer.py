"""Run inside Blender: blender --background --factory-startup --python tests/test_transfer.py

Copying a retopology onto another object of the same shape.

The copy is moved, turned and scaled, and its faces carry other ids. The paste
finds the transform from the shape alone, renames every patch, and puts every
vertex back on the target's surface. A different shape is refused.
"""
import os
import sys
import importlib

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


try:
    pr.unregister()
except Exception:
    pass
pr.register()

state = bpy.context.scene.plasticity_retop
mb = pr.mesh_build

# An irregular hexahedron: no symmetry, one Plasticity face per side.
CORNERS = [(-1.0, -0.7, -0.4), (1.3, -0.6, -0.5), (1.1, 0.8, -0.3), (-0.9, 0.6, -0.6),
           (-0.8, -0.5, 0.5), (1.0, -0.8, 0.7), (1.2, 0.5, 0.4), (-1.1, 0.9, 0.6)]
QUADS = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def plasticity_object(name, corners, first_id, matrix):
    # Triangulated, one group of loops per side, as the bridge writes it.
    tris = []
    for a, b, c, d in QUADS:
        tris += [(a, b, c), (a, c, d)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], tris)
    mesh.update()
    mesh["groups"] = [value for side in range(6) for value in (side * 6, 6)]
    mesh["face_ids"] = [first_id + side for side in range(6)]
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.matrix_world = matrix
    return obj


source = plasticity_object("Part", CORNERS, 10, mathutils.Matrix.Identity(4))
bpy.context.view_layer.objects.active = source
pr.operators.enter_session_object(bpy.context, source)
state.ngon_mode = False
for face_id in range(10, 16):
    pr.operators.set_active_patch(bpy.context, source, face_id)
    state.span_u = 3
    state.span_v = 2
    bpy.ops.retop.commit_patch()
pr.operators.end_session(bpy.context)
source_result = bpy.data.objects[mb.result_object_name_for(source)]
check("the source is retopologised", mb.committed_face_ids(source) == set(range(10, 16)),
      mb.committed_face_ids(source))

# The copy: turned, scaled and moved, partly in its vertices and partly in its
# object transform. Its faces carry other ids.
turn = mathutils.Matrix.Rotation(0.9, 4, mathutils.Vector((0.3, 1.0, 0.2)).normalized())
shape = (mathutils.Matrix.Translation((3.0, -2.0, 1.0)) @ turn
         @ mathutils.Matrix.Scale(0.7, 4))
copy_corners = [tuple(shape @ mathutils.Vector(c)) for c in CORNERS]
placement = (mathutils.Matrix.Translation((-5.0, 4.0, 0.0))
             @ mathutils.Matrix.Rotation(-0.4, 4, 'Z'))
target = plasticity_object("PartCopy", copy_corners, 200, placement)

bpy.ops.object.select_all(action='DESELECT')
source.select_set(True)
bpy.context.view_layer.objects.active = source
bpy.ops.retop.copy_retopology()
check("copy remembers the object", state.clipboard_object == "Part", state.clipboard_object)

source.select_set(False)
target.select_set(True)
bpy.context.view_layer.objects.active = target
check("paste is offered", bpy.ops.retop.paste_retopology.poll())
bpy.ops.retop.paste_retopology()

result = bpy.data.objects.get(mb.result_object_name_for(target))
check("the target has a retopology", result is not None)
check("every patch was renamed onto the copy's ids",
      mb.committed_face_ids(target) == set(range(200, 206)), mb.committed_face_ids(target))
check("same topology", len(result.data.polygons) == len(source_result.data.polygons)
      and len(result.data.vertices) == len(source_result.data.vertices),
      (len(result.data.vertices), len(source_result.data.vertices)))

world = [target.matrix_world @ v.co for v in target.data.vertices]
bvh = BVHTree.FromPolygons(world, [list(p.vertices) for p in target.data.polygons])
worst = max(bvh.find_nearest(result.matrix_world @ v.co)[3] for v in result.data.vertices)
check("every vertex sits on the copy's surface", worst < 1e-5, worst)

table = mb.get_patch_settings_table(result)
check("the patch settings came along", sorted(table) == [str(i) for i in range(200, 206)],
      sorted(table))
vids = {d.value for d in result.data.attributes[mb.SOURCE_VID_ATTR].data} - {mb.NO_SOURCE}
check("corners name the copy's own corners", vids == set(range(8)), sorted(vids))

# A different shape is refused and left alone.
boxy = [(x * 1.0, y * 1.0, z * 1.0) for x, y, z in
        [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
         (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]]
other = plasticity_object("Box", boxy, 300, mathutils.Matrix.Identity(4))
target.select_set(False)
other.select_set(True)
bpy.context.view_layer.objects.active = other
check("a different shape is refused",
      bpy.ops.retop.paste_retopology() == {'CANCELLED'})
check("and gets no retopology",
      bpy.data.objects.get(mb.result_object_name_for(other)) is None
      or not mb.committed_face_ids(other))

pr.unregister()

if FAILURES:
    print(f"=== {len(FAILURES)} CHECK(S) FAILED: {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

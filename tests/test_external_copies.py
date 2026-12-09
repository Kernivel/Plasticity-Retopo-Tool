"""Run inside Blender: blender --background --factory-startup --python tests/test_external_copies.py

Faces copied outside the addon.

An applied Blender modifier (Mirror, Array) or a duplicate copies every face
attribute. The copies carry their original's patch id and corner ids, so the
patch under them reads as never retopped. `reconcile_patch_tracking` notices
the result's own counts moved (`result_signature`) and re-reads every face
with no sample on its own patch (`adopt_untracked_faces(split=True)`). Per
face, since a merged mirror welds each copy to its original.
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
mb = pr.mesh_build

# Patch 7 on +Y, patch 8 its reflection on -Y.
verts = [
    (-2.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 3.0, 0.0), (-2.0, 3.0, 0.0),
    (2.0, -3.0, 0.0), (-2.0, -3.0, 0.0),
]
mesh = bpy.data.meshes.new("CopyMesh")
mesh.from_pydata(verts, [], [(0, 1, 2), (0, 2, 3), (1, 0, 5), (1, 5, 4)])
mesh.update()
mesh["groups"] = [0, 6, 6, 6]
mesh["face_ids"] = [7, 8]

obj = bpy.data.objects.new("CopyObj", mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj

pr.operators.enter_session_object(bpy.context, obj)
state.ngon_mode = False
pr.operators.set_active_patch(bpy.context, obj, 7)
state.span_u = 2
state.span_v = 2
bpy.ops.retop.commit_patch()

result = bpy.data.objects.get(mb.result_object_name_for(obj))
faces_before = len(result.data.polygons)
check("patch 7 is committed", mb.committed_face_ids(obj) == {7},
      mb.committed_face_ids(obj))

# The user's own Mirror, not the addon's, applied by hand.
mod = result.modifiers.new("Mirror", 'MIRROR')
mod.use_axis = (False, True, False)
mod.use_mirror_merge = True
bpy.context.view_layer.objects.active = result
bpy.ops.object.modifier_apply(modifier=mod.name)
check("the geometry doubled", len(result.data.polygons) == faces_before * 2,
      len(result.data.polygons))
check("the copies carry 7 too, so 8 reads as never retopped",
      mb.committed_face_ids(obj) == {7}, mb.committed_face_ids(obj))

# Entering the object reads the copies again.
faces, corners, _composites = mb.reconcile_patch_tracking(bpy.context, obj)
check("the copies were re-read", faces == faces_before, faces)
check("onto the face they sit on", mb.committed_face_ids(obj) == {7, 8},
      mb.committed_face_ids(obj))

vids = {d.value for d in result.data.attributes[mb.SOURCE_VID_ATTR].data}
check("the copied corners name the corners they sit on",
      {4, 5}.issubset(vids), sorted(vids))
check("and no corner is named twice",
      sum(1 for d in result.data.attributes[mb.SOURCE_VID_ATTR].data
          if d.value == 2) == 1)

check("an unchanged result is left alone",
      mb.reconcile_patch_tracking(bpy.context, obj) == (0, 0, 0))

# Re-editing the copy takes out only the copy.
pr.operators.set_active_patch(bpy.context, obj, 8)
check("8 opens as a re-edit", state.editing_committed)
check("and took out only its own faces",
      len(result.data.polygons) == faces_before, len(result.data.polygons))
pr.operators.restore_reedit_removal(bpy.context)
bpy.ops.retop.clear_preview()
check("discarding puts them back",
      len(result.data.polygons) == faces_before * 2, len(result.data.polygons))

# The panel button forces the same re-read, with nothing left to change.
attr = result.data.attributes[mb.PATCH_ID_ATTR]
copies = [i for i, d in enumerate(attr.data) if d.value == 8]
for index in copies:
    attr.data[index].value = 7
result.data.update()
result[mb.RESULT_SIGNATURE_PROP] = mb.result_signature(result.data)
pr.operators.end_session(bpy.context)
bpy.context.view_layer.objects.active = result
check("the button is offered", bpy.ops.retop.reread_patches.poll())
bpy.ops.retop.reread_patches()
check("and it finds the copies even with the counts unchanged",
      mb.committed_face_ids(obj) == {7, 8}, mb.committed_face_ids(obj))

pr.unregister()

print()
if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
else:
    print("=== ALL CHECKS PASSED")
    sys.exit(0)

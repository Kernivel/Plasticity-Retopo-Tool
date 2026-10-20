"""Run inside Blender: blender --background --python tests/test_flatten_details.py

A patch over several surfaces, some of them *details* it passes over.

A plate with a square boss on it: the plate is one surface, the boss's walls a
second, its top a third. Gathered as one patch, the borders between them
dissolve and the outline is the plate's. What changes with the boss flagged as
a detail is what the interior is reprojected onto: a cap across the boss's rim
instead of the boss itself, so the grid runs flat over it.

Every check is made both ways. A grid that comes out flat proves nothing unless
the same grid without the flag climbs onto the boss.
"""
import importlib
import os
import sys

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy
import mathutils

pr = importlib.import_module(os.path.basename(_ADDON_DIR))
patch_data = pr.patch_data
patchprep = pr.patchprep
geometry = pr.geometry
operators = pr.operators
mesh_build = pr.mesh_build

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

PLATE, WALLS, TOP = 10, 21, 20
# Lower than the boss is wide, so a grid point inside the rim is nearest its
# top rather than equally near the top and the walls.
HEIGHT = 0.2

# ---------------------------------------------------------------------------
# A 3x3 plate with the middle cell raised into a boss.
#
# Each surface carries its own copy of the vertices on its border, as the
# bridge writes them. Every polygon faces out of the solid.
# ---------------------------------------------------------------------------
verts = [(float(i), float(j), 0.0) for j in range(4) for i in range(4)]


def g(i, j):
    return j * 4 + i


tris = []
for j in range(3):
    for i in range(3):
        if (i, j) == (1, 1):
            continue
        tris.append((g(i, j), g(i + 1, j), g(i + 1, j + 1)))
        tris.append((g(i, j), g(i + 1, j + 1), g(i, j + 1)))
plate_tris = len(tris)

rim = [(1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0)]
bottom = len(verts)
verts += [(x, y, 0.0) for x, y in rim]
top_of_wall = len(verts)
verts += [(x, y, HEIGHT) for x, y in rim]
for k in range(4):
    b0, b1 = bottom + k, bottom + (k + 1) % 4
    t0, t1 = top_of_wall + k, top_of_wall + (k + 1) % 4
    tris.append((b0, b1, t1))
    tris.append((b0, t1, t0))
wall_tris = len(tris) - plate_tris

cap = len(verts)
verts += [(x, y, HEIGHT) for x, y in rim]
tris.append((cap, cap + 1, cap + 2))
tris.append((cap, cap + 2, cap + 3))

groups = [0, plate_tris * 3, plate_tris * 3, wall_tris * 3,
          (plate_tris + wall_tris) * 3, 6]
face_ids = [PLATE, WALLS, TOP]

mesh = bpy.data.meshes.new("DetailsTestMesh")
mesh.from_pydata(verts, [], tris)
mesh.update()
mesh["groups"] = groups
mesh["face_ids"] = face_ids
obj = bpy.data.objects.new("DetailsTestObj", mesh)
bpy.context.collection.objects.link(obj)

analysis = patch_data.analyse(mesh)
check("three surfaces to start with", sorted(analysis.patches) == [PLATE, TOP, WALLS],
      sorted(analysis.patches))

# ---------------------------------------------------------------------------
# 1. Storage: details are a subset of their composite, and go with it
# ---------------------------------------------------------------------------
composite_id = patch_data.next_composite_id({})
patch_data.write_composites(mesh, {composite_id: [PLATE, WALLS, TOP]},
                            {composite_id: [WALLS, TOP, 99]})
check("a surface outside the composite is not stored as its detail",
      patch_data.read_composite_details(mesh) == {composite_id: [WALLS, TOP]},
      patch_data.read_composite_details(mesh))
analysis = patch_data.analyse(mesh)
check("the analysis carries them",
      analysis.composite_details == {composite_id: {WALLS, TOP}},
      analysis.composite_details)
check("the boss dissolves into one loop round the plate",
      len(analysis.patches[composite_id].boundary_loops) == 1,
      len(analysis.patches[composite_id].boundary_loops))

patch_data.write_composites(mesh, {composite_id: [PLATE, WALLS, TOP]})
check("writing the composites alone keeps the details",
      patch_data.read_composite_details(mesh) == {composite_id: [WALLS, TOP]})

patch_data.write_composites(mesh, {composite_id: [PLATE, WALLS, TOP]}, {})
check("the flag is part of the fingerprint: the cache follows it",
      patch_data.analyse(mesh).composite_details == {},
      patch_data.analyse(mesh).composite_details)

# ---------------------------------------------------------------------------
# 2. What the interior is reprojected onto
# ---------------------------------------------------------------------------
above = mathutils.Vector((1.5, 1.5, 0.4))

followed = patchprep.reprojection_bvh(mesh, composite_id)
hit = followed.find_nearest(above)[0]
check("followed, a point above the boss lands on its top",
      abs(hit.z - HEIGHT) < 1e-6, tuple(hit))
check("and the patch is not flat", not patchprep.patch_is_planar(mesh, composite_id, 5.0))

patch_data.write_composites(mesh, {composite_id: [PLATE, WALLS, TOP]},
                            {composite_id: [WALLS, TOP]})
flattened = patchprep.reprojection_bvh(mesh, composite_id)
hit = flattened.find_nearest(above)[0]
check("flattened, it lands on the plate's level straight below",
      abs(hit.z) < 1e-6 and (hit.xy - above.xy).length < 1e-6, tuple(hit))
check("and the patch reads as flat, so it may take an n-gon",
      patchprep.patch_is_planar(mesh, composite_id, 5.0))

# The cap is not optional: without it the plate has a hole, and find_nearest
# answers with its rim.
detail = patchprep.detail_polygons(mesh, composite_id)
check("the detail polygons are the boss's", len(detail) == wall_tris + 2, len(detail))
kept = [i for i in patch_data.analyse(mesh).patches[composite_id].poly_indices
        if i not in detail]
holed = geometry.build_bvh_for_polygons(mesh, kept)
hit = holed.find_nearest(mathutils.Vector((1.5, 1.4, 0.1)))[0]
check("a plate with a hole in it snaps the same point onto the rim",
      (hit.xy - mathutils.Vector((1.5, 1.4))).length > 0.3, tuple(hit))

# A hole *in* the detail region is kept geometry and must not be capped.
ring = [mathutils.Vector(p) for p in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))]
check("a loop wound with the normal is filled",
      len(geometry.cap_triangles(ring, mathutils.Vector((0, 0, 1)))) == 2)
check("and its winding says which way it faces",
      geometry.loop_area_vector(ring).z > 0.0
      and geometry.loop_area_vector(list(reversed(ring))).z < 0.0)

patch_data.write_composites(mesh, {})
check("dropping the composite drops its details",
      patch_data.read_composite_details(mesh) == {}
      and patch_data.COMPOSITE_DETAILS_PROP not in mesh)

# ---------------------------------------------------------------------------
# 3. The gesture: open the plate, Shift+click the boss in either mode
#
# The boss's top touches only its walls, so in detail mode a click on the top
# brings the walls with it -- both flagged, since both are the detail.
# ---------------------------------------------------------------------------
state = bpy.context.scene.plasticity_retop
bpy.context.view_layer.objects.active = obj
operators.enter_session_object(bpy.context, obj)
state.reproject = True
state.ngon_mode = False
state.surface_detail_mode = False
operators.set_active_patch(bpy.context, obj, PLATE)
state.session_phase = 'ADJUST'

state.surface_detail_mode = True
plan = operators.plan_surface_edit(state, obj, TOP)
check("in detail mode, the top brings the walls between",
      plan.kind == 'DETAIL' and plan.touched == [WALLS, TOP], (plan.kind, plan.touched))
ok, message = operators.edit_patch_surface(bpy.context, obj, TOP)
check("and both are flagged", ok and patch_data.analyse(mesh).composite_details.get(
    state.active_face_id) == {WALLS, TOP}, (message, patch_data.analyse(mesh).composite_details))


def preview_max_z():
    preview = bpy.data.objects.get(mesh_build.PREVIEW_OBJ_NAME)
    if preview is None or not preview.data.vertices:
        return None
    return max(v.co.z for v in preview.data.vertices)


spans = {"span_u": 4, "span_v": 4, "span": 4}
operators._generate_for_face(bpy.context, obj, state.active_face_id, spans)
check("the grid runs flat over the boss", preview_max_z() is not None
      and preview_max_z() < 1e-4, preview_max_z())

state.surface_detail_mode = False
operators.edit_patch_surface(bpy.context, obj, TOP)
operators.edit_patch_surface(bpy.context, obj, WALLS)
check("Shift+click in the other mode switches a surface instead of dropping it",
      patch_data.analyse(mesh).composite_details.get(state.active_face_id, set()) == set()
      and operators.patch_surface_list(obj, state.active_face_id) == [PLATE, WALLS, TOP],
      operators.patch_surface_list(obj, state.active_face_id))
operators._generate_for_face(bpy.context, obj, state.active_face_id, spans)
check("followed again, the same grid climbs onto it",
      preview_max_z() is not None and preview_max_z() > HEIGHT - 1e-4, preview_max_z())

state.surface_detail_mode = True
operators.edit_patch_surface(bpy.context, obj, WALLS)
operators.edit_patch_surface(bpy.context, obj, TOP)
state.surface_detail_mode = False
ok, message = operators.edit_patch_surface(bpy.context, obj, PLATE)
check("the one followed surface can't be flattened away or dropped", not ok, message)
state.surface_detail_mode = True
ok, message = operators.edit_patch_surface(bpy.context, obj, PLATE)
check("nor switched to a detail", not ok, message)

if bpy.ops.retop.clear_preview.poll():
    bpy.ops.retop.clear_preview()
check("discarding the patch takes its details off the mesh too",
      patch_data.read_composite_details(mesh) == {} and patch_data.read_composites(mesh) == {})

state.surface_detail_mode = False
operators.end_session(bpy.context)

if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

"""Run inside Blender: blender --background --python tests/test_patch_surfaces.py

One patch built from several Plasticity surfaces.

One CAD face is one patch, and that is the input contract -- but a model is cut
into faces by the modelling history, not by what wants a single grid across it.
A boss with two fillet rings around it is five surfaces one sheet of retopology
should cross.

What this pins is that the assembly happens at the *parse*: `build_patches` is
handed a remapped polygon->face-id map, the borders between the surfaces cancel
in `compute_boundary_loops` by the same rule a face's own triangulation edges
do, and everything downstream keeps seeing one patch with one id. So the checks
below are mostly about the boundary that comes back, and about the two ways the
gesture is refused -- surfaces that do not touch, and a composite naming
surfaces the mesh no longer has.

Each of them asserts the single-surface behaviour too. A test that only said
"the combined rectangle has four sides" would pass just as well on a build
where gathering surfaces did nothing at all.
"""
import importlib
import inspect
import os
import sys

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy

pr = importlib.import_module(os.path.basename(_ADDON_DIR))
patch_data = pr.patch_data
patchprep = pr.patchprep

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


# ---------------------------------------------------------------------------
# A flat strip of three square surfaces side by side, plus one detached square.
#
# Flat and square on purpose: a rectangle's corner set is not in question, so
# anything the side count says afterwards is about the assembly and not about
# the corner detection.
# ---------------------------------------------------------------------------
verts = [(x, y, 0.0) for y in (0.0, 1.0) for x in (0.0, 1.0, 2.0, 3.0)]
verts += [(x, y, 0.0) for y in (0.0, 1.0) for x in (10.0, 11.0)]


def v(i, j):
    return j * 4 + i


tris = []
groups = []
face_ids = []
for k, face_id in enumerate((10, 11, 12)):
    groups.extend([len(tris) * 3, 6])
    face_ids.append(face_id)
    tris.append((v(k, 0), v(k + 1, 0), v(k + 1, 1)))
    tris.append((v(k, 0), v(k + 1, 1), v(k, 1)))

groups.extend([len(tris) * 3, 6])
face_ids.append(20)
tris.append((8, 9, 11))
tris.append((8, 11, 10))

mesh = bpy.data.meshes.new("SurfacesTestMesh")
mesh.from_pydata(verts, [], tris)
mesh.update()
mesh["groups"] = groups
mesh["face_ids"] = face_ids

obj = bpy.data.objects.new("SurfacesTestObj", mesh)
bpy.context.collection.objects.link(obj)


def loop_of(face_id):
    patch = patch_data.analyse(mesh).patches.get(face_id)
    return patch.boundary_loops[0] if patch and patch.boundary_loops else []


def side_count(face_id):
    prepared = patchprep.prepare_patch(mesh, face_id, 45.0, 0.0, 'ANGLE')
    return len(prepared.sides) if prepared else 0


# ---------------------------------------------------------------------------
# 1. One patch per surface, and the border between two of them is real
# ---------------------------------------------------------------------------
analysis = patch_data.analyse(mesh)
check("four patches to start with", sorted(analysis.patches) == [10, 11, 12, 20],
      f"got {sorted(analysis.patches)}")
check("none of them covers more than one surface", analysis.composites == {})
check("each surface is its own square", len(loop_of(10)) == 4 and len(loop_of(11)) == 4,
      f"got {len(loop_of(10))} / {len(loop_of(11))}")
check("and they know they border each other",
      patch_data.patch_neighbour_ids(analysis.patches[10]) == {11},
      f"got {patch_data.patch_neighbour_ids(analysis.patches[10])}")


# ---------------------------------------------------------------------------
# 2. Two surfaces, one patch: the border between them is gone
#
# Six boundary vertices, not eight: the two the surfaces shared are still on
# the outline (a rectangle twice as long has a vertex mid-side), but the
# *segment* between them is not a boundary any more -- it has a polygon on both
# sides, both of them this patch's, so it cancels.
# ---------------------------------------------------------------------------
composite_id = patch_data.next_composite_id({})
patch_data.write_composites(mesh, {composite_id: [10, 11]})

analysis = patch_data.analyse(mesh)
check("the cache noticed without being told",
      sorted(analysis.patches) == sorted([composite_id, 12, 20]),
      f"got {sorted(analysis.patches)}")
check("the analysis says which surfaces it covers",
      analysis.composites == {composite_id: [10, 11]})
check("one boundary loop, six vertices round the pair", len(loop_of(composite_id)) == 6,
      f"got {len(loop_of(composite_id))}")
check("it borders the third surface, not the two it is made of",
      patch_data.patch_neighbour_ids(analysis.patches[composite_id]) == {12},
      f"got {patch_data.patch_neighbour_ids(analysis.patches[composite_id])}")
check("both surfaces' polygons went into it",
      len(analysis.patches[composite_id].poly_indices) == 4,
      f"got {len(analysis.patches[composite_id].poly_indices)}")
check("and it is still a quad, so it still gets a grid",
      side_count(composite_id) == 4, f"got {side_count(composite_id)}")


# ---------------------------------------------------------------------------
# 3. One that cannot be applied is reported, never silently dropped
#
# A re-export renumbers every face id, so this is the state a patch recorded
# before one ends up in -- and one that quietly stops applying looks exactly
# like an addon that forgot it.
# ---------------------------------------------------------------------------
patch_data.write_composites(mesh, {composite_id: [10, 11], -2000: [12, 999]})
analysis = patch_data.analyse(mesh)
check("a patch naming a surface the mesh does not have is dropped",
      analysis.dropped_composites == [-2000], f"got {analysis.dropped_composites}")
check("and the one beside it still applies", composite_id in analysis.composites)
check("the named surface is a patch of its own again", 12 in analysis.patches)


# ---------------------------------------------------------------------------
# 4. Splitting puts it back exactly
# ---------------------------------------------------------------------------
patch_data.write_composites(mesh, {})
analysis = patch_data.analyse(mesh)
check("split back into the surfaces it was built from",
      sorted(analysis.patches) == [10, 11, 12, 20], f"got {sorted(analysis.patches)}")
check("and the border between them is a boundary again", len(loop_of(10)) == 4)
check("the property is gone rather than left empty",
      mesh.get(patch_data.COMPOSITE_PROP) is None)


# ---------------------------------------------------------------------------
# 5. Surfaces are added to the open patch
#
# A surface is opened first, and Shift+click then grows it: the first surface
# is the reference the others are added to. A surface that does not touch the
# patch pulls in the few between them; one that no short chain reaches is
# refused, as is dropping a surface that holds the patch together.
#
# Every edit is live on the mesh -- `analyse` reads the mesh and nothing else,
# so there is no ad-hoc composite -- which is what makes the two tables below
# worth asserting together: the surfaces stay in the mesh's own ids while
# `analyse` no longer has them.
# ---------------------------------------------------------------------------
operators = pr.operators
state = bpy.context.scene.plasticity_retop
bpy.context.view_layer.objects.active = obj
operators.enter_session_object(bpy.context, obj)
state.ngon_mode = False
state.surface_detail_mode = False


def open_patch(face_id):
    generator, _sides, _propagated = operators.set_active_patch(bpy.context, obj, face_id)
    state.session_phase = 'ADJUST'
    return generator


def discard():
    if bpy.ops.retop.clear_preview.poll():
        bpy.ops.retop.clear_preview()
    state.session_phase = 'PATCH'


check("the reference surface opens on its own", open_patch(10) is not None)
check("nothing is written for it", patch_data.read_composites(mesh) == {})

ok, message = operators.edit_patch_surface(bpy.context, obj, 20)
check("a detached surface is refused", not ok, message)
check("and the patch is untouched", state.active_face_id == 10
      and patch_data.read_composites(mesh) == {})

ok, _message = operators.edit_patch_surface(bpy.context, obj, 11)
first_id = state.active_face_id
check("a neighbour is added", ok and first_id <= patch_data.COMPOSITE_ID_BASE, first_id)
check("the open patch is the two of them, on the mesh already",
      patch_data.read_composites(mesh) == {first_id: [10, 11]},
      patch_data.read_composites(mesh))
check("it has both surfaces' polygons",
      len(patch_data.analyse(mesh).patches[first_id].poly_indices) == 4)
check("the surfaces themselves are gone from that analysis",
      10 not in patch_data.analyse(mesh).patches)
check("but not from the one describing the model",
      10 in patch_data.analyse_surfaces(mesh).patches)
check("the preview follows", pr.mesh_build.has_preview() and state.num_sides == 4,
      state.num_sides)

ok, _message = operators.edit_patch_surface(bpy.context, obj, 11)
check("Shift+click on one of its surfaces drops it",
      ok and state.active_face_id == 10 and patch_data.read_composites(mesh) == {},
      (state.active_face_id, patch_data.read_composites(mesh)))

plan = operators.plan_surface_edit(state, obj, 12)
check("a surface one step away brings the one between with it",
      plan.kind == 'ADD' and plan.touched == [11, 12], (plan.kind, plan.touched))
ok, _message = operators.edit_patch_surface(bpy.context, obj, 12)
third_id = state.active_face_id
check("so the whole strip is one patch",
      ok and patch_data.read_composites(mesh).get(third_id) == [10, 11, 12],
      patch_data.read_composites(mesh))
check("under a composite id of its own", third_id <= patch_data.COMPOSITE_ID_BASE, third_id)
check("and after the click the tint says what the next one would do",
      state.surface_hover_face_id == 12 and state.surface_hover_kind == 'DROP',
      (state.surface_hover_face_id, state.surface_hover_kind))

ok, message = operators.edit_patch_surface(bpy.context, obj, 11)
check("the middle one cannot go: it holds the patch together", not ok, message)
ok, _message = operators.edit_patch_surface(bpy.context, obj, 12)
check("the end one can", ok and patch_data.read_composites(mesh).get(
    state.active_face_id) == [10, 11])

# Every way out but a commit puts the mesh back: a composite left behind comes
# back as a patch nobody built.
discard()
check("discarding the patch takes its surfaces back off the mesh",
      patch_data.read_composites(mesh) == {} and not state.surface_edit_origin,
      patch_data.read_composites(mesh))
check("and the surfaces are patches again",
      sorted(patch_data.analyse(mesh).patches) == [10, 11, 12, 20])


# ---------------------------------------------------------------------------
# 5b. The CAD structure still describes the model
#
# The B-rep edges between the surfaces do not stop existing because a patch
# was laid across them.
# ---------------------------------------------------------------------------
edges_before = len(pr.cad_display.edge_segments(mesh))
verts_before = len(pr.cad_display.brep_vertices(mesh))
check("the model has edges to draw", edges_before > 0, edges_before)

open_patch(10)
operators.edit_patch_surface(bpy.context, obj, 11)
check("a patch over two surfaces keeps every CAD edge",
      len(pr.cad_display.edge_segments(mesh)) == edges_before,
      f"{len(pr.cad_display.edge_segments(mesh))} vs {edges_before}")
check("and every B-rep vertex",
      len(pr.cad_display.brep_vertices(mesh)) == verts_before,
      f"{len(pr.cad_display.brep_vertices(mesh))} vs {verts_before}")
check("while the patch's own outline is the outline of the pair",
      len(pr.cad_display.edge_segments(mesh, state.active_face_id)) < edges_before)


# ---------------------------------------------------------------------------
# 5c. The overlay draws the open patch and the surface under Shift
#
# The draw handlers are the one code Blender alone invokes. The assertion is
# that the callback gets all the way down to the GPU call, which headless
# Blender has none of.
# ---------------------------------------------------------------------------
overlay = pr.overlay
triangles = pr.cad_display.patch_triangles(mesh, state.active_face_id)
check("the fill is every polygon of the patch, fanned", len(triangles) == 12,
      f"got {len(triangles)}")
check("and it is cached on the mesh like everything a draw handler reads",
      pr.cad_display.patch_triangles(mesh, state.active_face_id) is triangles)

# The surface under the cursor is looked up among the mesh's **own** surfaces:
# a composite has swallowed the patch's, so reading the patches would stop
# lighting them up at the moment the gesture is in use.
check("a surface inside the patch still has a fill of its own",
      len(pr.cad_display.patch_triangles(mesh, 10, surfaces=True)) == 6)
check("which reading the patches would not have found",
      pr.cad_display.patch_triangles(mesh, 10) == [])

overlay.enable()
for kind, take in (('ADD', [12]), ('DROP', [11]), ('REFUSED', [20])):
    state.surface_hover_face_id = take[0]
    state.surface_hover_take = patch_data.format_surface_selection(take)
    state.surface_hover_kind = kind
    state.surface_hover_note = "note"
    for draw in (overlay._draw_lines, overlay._draw):
        try:
            draw()
            reached = "no error"
        except SystemError as exc:
            reached = "gpu" if "background mode" in str(exc) else repr(exc)
        except Exception as exc:  # noqa: BLE001
            reached = repr(exc)
        check(f"{kind}: {draw.__name__} reaches the GPU call and no further",
              reached in ("gpu", "no error"), reached)
overlay.disable()
check("a surface to add is the patch's blue, lighter",
      overlay.SURFACE_CANDIDATE_COLOR[:3] == overlay.SURFACE_FILL_COLOR[:3]
      and overlay.SURFACE_CANDIDATE_COLOR[3] < overlay.SURFACE_FILL_COLOR[3])

# Holding Shift over a surface draws the preview as wire, so the tint shows.
preview = lambda: bpy.data.objects.get(pr.mesh_build.PREVIEW_OBJ_NAME)
pr.mesh_build.refresh_preview_appearance(bpy.context)
check("Shift over a surface: the preview is wire",
      preview().display_type == 'WIRE' and not preview().show_in_front,
      (preview().display_type, preview().show_in_front))
operators.clear_surface_hover(state)
pr.mesh_build.refresh_preview_appearance(bpy.context)
check("released: solid again", preview().display_type == 'TEXTURED')
state.surface_hover_face_id = 12
state.session_phase = 'PATCH'
check("and nothing outside ADJUST counts as picking",
      not pr.mesh_build.surface_pick_open(state))
state.session_phase = 'ADJUST'
operators.clear_surface_hover(state)

hints = dict(overlay.keybinds_for(state))
check("the adjust hints name the gesture -- it is behind a modifier",
      "Add / drop surface" in hints.values(), hints)
state.session_phase = 'PATCH'
hints = dict(overlay.keybinds_for(state))
check("picking a surface no longer offers it",
      "Add / drop surface" not in hints.values(), hints)
state.session_phase = 'ADJUST'


# ---------------------------------------------------------------------------
# 5d. The click takes what the tint showed, and a quick one still counts
#
# The click used to raycast again, and a second click in quick succession
# arrives as DOUBLE_CLICK, which nothing here answered.
# ---------------------------------------------------------------------------
state.surface_hover_face_id = 12
overlay.cursor_window = None  # no raycast possible: the recorded surface decides
check("the click adds the surface the hover recorded",
      bpy.ops.retop.toggle_surface() == {'FINISHED'}
      and patch_data.read_composites(mesh).get(state.active_face_id) == [10, 11, 12],
      patch_data.read_composites(mesh))


class _Event:
    type = 'LEFTMOUSE'
    value = 'DOUBLE_CLICK'
    shift = True
    ctrl = alt = oskey = False


check("a double click is a press", pr.keymap.is_press(_Event()))
check("and reaches the Shift+click binding",
      "add_surface" in pr.keymap.session_actions_for(_Event()),
      pr.keymap.session_actions_for(_Event()))
discard()


# ---------------------------------------------------------------------------
# 6. A multi-surface patch commits, reopens, grows, and discards back
#
# The riskiest part of assembling at the parse: the id is *negative*, and it
# lands in `PATCH_ID_ATTR` on every committed face.
# ---------------------------------------------------------------------------
open_patch(10)
operators.edit_patch_surface(bpy.context, obj, 11)
composite_id = state.active_face_id
check("it generates as a quad", state.num_sides == 4, state.num_sides)
check("and it is not a re-edit -- nothing was ever committed here",
      not state.editing_committed)

state.span_u = 2
state.span_v = 2
bpy.ops.retop.commit_patch()
check("committing keeps it on the mesh",
      patch_data.read_composites(mesh) == {composite_id: [10, 11]}
      and not state.surface_edit_origin)

result = bpy.data.objects.get(pr.mesh_build.result_object_name_for(obj))


def stamped():
    layer = result.data.attributes[pr.mesh_build.PATCH_ID_ATTR].data
    return {layer[i].value for i in range(len(result.data.polygons))}


check("every committed face names the one patch", stamped() == {composite_id}, stamped())

open_patch(composite_id)
check("re-picking it reopens the same patch", state.editing_committed)
check("and takes its faces back out", state.reedit_removed_faces > 0)

ok, _message = operators.edit_patch_surface(bpy.context, obj, 12)
grown_id = state.active_face_id
check("a re-edit can grow", ok and grown_id != composite_id, grown_id)
check("and stays a re-edit", state.editing_committed)
discard()
check("discarding it puts the patch back as it was committed",
      patch_data.read_composites(mesh) == {composite_id: [10, 11]}
      and stamped() == {composite_id},
      (patch_data.read_composites(mesh), stamped()))

open_patch(composite_id)
operators.edit_patch_surface(bpy.context, obj, 12)
grown_id = state.active_face_id
bpy.ops.retop.commit_patch()
check("committing the grown one replaces it",
      patch_data.read_composites(mesh) == {grown_id: [10, 11, 12]}
      and stamped() == {grown_id},
      (patch_data.read_composites(mesh), stamped()))
check("and the patch it replaced forgets its settings",
      pr.mesh_build.lookup_patch_settings(obj, composite_id) is None)

done, message = operators.split_composite(bpy.context, obj, grown_id)
check("a committed patch refuses to split", not done, message)


# ---------------------------------------------------------------------------
# 7. Deleting it takes the patch apart as well as emptying it
#
# Nothing carries the id after the faces go; a composite left behind is an
# area that is still one patch with nothing in it.
# ---------------------------------------------------------------------------
open_patch(grown_id)
bpy.ops.retop.delete_patch()
check("the patch's faces are gone",
      len(result.data.polygons) == 0, len(result.data.polygons))
check("and so is the patch itself", patch_data.read_composites(mesh) == {},
      patch_data.read_composites(mesh))
check("its surfaces are patches of their own again",
      sorted(patch_data.analyse(mesh).patches) == [10, 11, 12, 20],
      sorted(patch_data.analyse(mesh).patches))


# ---------------------------------------------------------------------------
# 8. Esc backs out of a grown patch without taking the session with it
#
# `retop.back` clears the preview only when its poll passes -- an operator whose
# poll fails *raises*, out of the modal -- and restores the surfaces either way.
# ---------------------------------------------------------------------------
state.session_active = True
open_patch(10)
operators.edit_patch_surface(bpy.context, obj, 11)
pr.mesh_build.clear_preview_object()
check("with the preview gone, Esc still backs out", bpy.ops.retop.back() == {'FINISHED'})
check("taking the patch off the mesh with it",
      patch_data.read_composites(mesh) == {} and state.session_phase == 'PATCH',
      patch_data.read_composites(mesh))
check("and leaving the session running", state.session_active)

# Leaving the object, or the session, with a grown patch open does the same.
open_patch(10)
operators.edit_patch_surface(bpy.context, obj, 11)
pr.operators.end_session(bpy.context)
check("ending the session takes it off the mesh too",
      patch_data.read_composites(mesh) == {}, patch_data.read_composites(mesh))


print()
if FAILURES:
    print(f"=== {len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
print("=== ALL CHECKS PASSED")

"""Run inside Blender: blender --background --python tests/test_quick_commit.py

Two shortcuts of the patch-picking phase:

  - a right-click commits the hovered patch as previewed (`retop.quick_commit`);
  - a source mesh changed under the session (a Plasticity Refresh) is caught
    up with, without restarting the session (`_watch_source`).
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
session = pr.operators.RETOP_OT_session
mb = pr.mesh_build

# Two squares side by side, each its own face, border vertices duplicated as
# the bridge emits them.
verts = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0),
         (2, 0, 0), (4, 0, 0), (4, 2, 0), (2, 2, 0)]
tris = [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)]
mesh = bpy.data.meshes.new("QuickMesh")
mesh.from_pydata([tuple(map(float, v)) for v in verts], [], tris)
mesh.update()
mesh["groups"] = [0, 6, 6, 6]
mesh["face_ids"] = [5, 6]

obj = bpy.data.objects.new("QuickObj", mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj


class FakeModal:
    """The real methods on a stand-in: a modal needs an event loop."""

    _hover_obj = None
    _hover_face_id = None
    _hover_generator_name = None
    _hover_num_sides = None
    _hover_num_loops = 1
    _hover_spans = None
    _hover_committed = False
    _hover_ngon = False
    _watched_source = None
    _last_phase = ""
    _cursor_in_viewport = None
    _PHASE_CURSOR = session._PHASE_CURSOR

    def __init__(self):
        self.reports = []

    def report(self, _level, message):
        self.reports.append(message)

    def _apply_phase_ui(self, context):
        pass


for _name in ("_set_hover", "_clear_hover", "_open_hover", "_commit", "_set_typed",
              "_quick_commit_hover", "_watch_source", "_catch_up_with_source"):
    setattr(FakeModal, _name, getattr(session, _name))


def result_ids():
    result = bpy.data.objects.get(mb.result_object_name_for(obj))
    if result is None or mb.PATCH_ID_ATTR not in result.data.attributes:
        return []
    layer = result.data.attributes[mb.PATCH_ID_ATTR]
    return [item.value for item in layer.data]


pr.operators.enter_session_object(bpy.context, obj)
fake = FakeModal()

# ===========================================================================
# Right-click on a hovered patch
# ===========================================================================
check("the hover builds a preview", fake._set_hover(bpy.context, obj, 5))
check("a hover is not an open patch, so Commit refuses it",
      not bpy.ops.retop.commit_patch.poll())
check("the quick commit is offered over a hovered patch",
      bpy.ops.retop.quick_commit.poll())

fake._quick_commit_hover(bpy.context)
ids = result_ids()
check("the hovered patch is committed", ids and set(ids) == {5}, str(ids))
check("and the session is back to picking",
      state.session_phase == 'PATCH' and state.active_face_id == -1,
      f"{state.session_phase} {state.active_face_id}")
check("with no hover left behind", fake._hover_face_id is None)
check("the panel count follows", state.committed_patch_count == 1,
      state.committed_patch_count)

check("nothing hovered: the quick commit is not offered",
      not bpy.ops.retop.quick_commit.poll())

faces_before = len(ids)
fake._set_hover(bpy.context, obj, 5)
fake.reports.clear()
fake._quick_commit_hover(bpy.context)
check("a committed patch is never re-committed by it",
      len(result_ids()) == faces_before, len(result_ids()))
check("and it says why", any("re-edit" in m for m in fake.reports), fake.reports)
fake._clear_hover(bpy.context)

# ===========================================================================
# The source changes under the session
# ===========================================================================
fake._watch_source(bpy.context)
check("the first look only records the source", fake._watched_source is not None)
fake.reports.clear()
fake._watch_source(bpy.context)
check("an unchanged source does nothing", not fake.reports, fake.reports)

# A Refresh that renames every face and moves no vertex.
mesh["face_ids"] = [50, 60]
fake._watch_source(bpy.context)
check("a renamed source is noticed", any("re-read" in m for m in fake.reports),
      fake.reports)
check("and the committed patch follows its new name",
      set(result_ids()) == {50}, str(set(result_ids())))
check("it is still counted as committed", state.committed_patch_count == 1,
      state.committed_patch_count)

# The same, with a patch open.
pr.operators.set_active_patch(bpy.context, obj, 60)
state.session_phase = 'ADJUST'
fake._watched_source = None
fake._watch_source(bpy.context)
mesh["face_ids"] = [500, 600]
fake._watch_source(bpy.context)
check("an open patch is discarded, since its id may be gone",
      state.session_phase == 'PATCH' and state.active_face_id == -1,
      f"{state.session_phase} {state.active_face_id}")
check("and the preview with it", not mb.has_preview())
check("while the committed one follows again", set(result_ids()) == {500},
      str(set(result_ids())))

pr.operators.end_session(bpy.context)

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURE(S):")
    for name in FAILURES:
        print("  -", name)
    sys.exit(1)
print("ALL PASSED")

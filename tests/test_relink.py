"""Run inside Blender: blender --background --factory-startup --python tests/test_relink.py

A retopology follows its source when the bridge renames or recreates it.

Several Plasticity objects may share one name, so the bridge's objects are
told apart by Blender's `.001`, and a Refresh can hand those out in another
order. With "Only visible", a hidden object is deleted and later recreated.
`relink.relink_results` renames the results from the Plasticity id.
"""
import importlib
import os
import sys

_ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(_ADDON_DIR))

import bpy

pr = importlib.import_module(os.path.basename(_ADDON_DIR))
mb = pr.mesh_build
relink = pr.relink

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
context = bpy.context
state = context.scene.plasticity_retop


def plane(name, x, size=1.0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, 0, 0), (x + size, 0, 0), (x + size, size, 0), (x, size, 0)],
                     [], [(0, 1, 2), (0, 2, 3)])
    mesh.update()
    return mesh


def source(name, pid, x):
    mesh = plane(name, x)
    mesh["groups"] = [0, 6]
    mesh["face_ids"] = [7]
    obj = bpy.data.objects.new(name, mesh)
    obj["plasticity_id"] = pid
    obj["plasticity_filename"] = "part.plasticity"
    context.collection.objects.link(obj)
    return obj


def result(name, x):
    obj = bpy.data.objects.new(name, plane(name, x))
    mb.get_or_create_collection(context).objects.link(obj)
    return obj


def swap_names(a, b):
    first, second = a.name, b.name
    a.name = "~tmp"
    b.name = first
    a.name = second


def linked(res, src):
    return mb.source_object_for_result(res) is src


# --- the first pass stamps what is already right ----------------------------
a, b, c = source("Screw", 1, 0), source("Screw.001", 2, 10), source("Screw.002", 3, 20)
ra, rb, rc = result("Screw_Retop", 0), result("Screw.001_Retop", 10), result("Screw.002_Retop", 20)
context.view_layer.update()
check("a correct file is left alone", relink.relink_results(context) == [])
check("every result is stamped", [r.get(mb.SOURCE_KEY_PROP) for r in (ra, rb, rc)]
      == ["part.plasticity:1", "part.plasticity:2", "part.plasticity:3"])

# --- two objects swap names -------------------------------------------------
state.session_object_name = "Screw"
state.source_object_name = "Screw"
state.reedit_result_object = "Screw_Retop"
swap_names(a, b)
check("the swap really mislinks", linked(ra, b) and linked(rb, a))
relink.relink_results(context)
check("both results follow their object", linked(ra, a) and linked(rb, b), f"{ra.name} {rb.name}")
check("the session follows too", state.session_object_name == a.name
      and state.source_object_name == a.name and state.reedit_result_object == ra.name)
state.session_object_name = state.source_object_name = state.reedit_result_object = ""

# --- "Only visible": deleted, another object takes the name, recreated ------
name = a.name
bpy.data.objects.remove(a)
b.name = name
relink.relink_results(context)
check("the remaining object keeps its own result", linked(rb, b), rb.name)
check("the waiting result does not take over another object",
      mb.source_object_for_result(ra) is None, ra.name)
check("the waiting result is reported", ra in mb.orphan_result_objects(context))
a = source("Screw", 1, 0)
relink.relink_results(context)
check("it is linked again when its object comes back", linked(ra, a), f"{ra.name} {a.name}")
check("nothing is reported any more", mb.orphan_result_objects(context) == [])

# --- waiting, and its name now belongs to an object with no retopology ------
name = c.name
bpy.data.objects.remove(c)
other = source(name, 9, 50)
relink.relink_results(context)
check("an unrelated object is not given the waiting result",
      mb.source_object_for_result(rc) is None, rc.name)
bpy.data.objects.remove(other)
c = source("Screw", 3, 20)
relink.relink_results(context)
check("it comes back under the new name", linked(rc, c), rc.name)

# --- a new Plasticity id for the same body ----------------------------------
name = c.name
bpy.data.objects.remove(c)
c = source(name + " bis", 30, 20)
relink.relink_results(context)
check("a body that changed id is found by its position", linked(rc, c), rc.name)
check("and stamped with the new id", rc[mb.SOURCE_KEY_PROP] == "part.plasticity:30")

# --- a result duplicated by hand onto a look-alike ---------------------------
d = source("Rail", 4, 100)
copy = rc.copy()
copy.data = rc.data.copy()
copy.data.transform(__import__("mathutils").Matrix.Translation((80, 0, 0)))
copy.data.vertices.add(1)
copy.data.vertices[-1].co = (500, 0, 0)
mb.get_or_create_collection(context).objects.link(copy)
context.view_layer.update()
relink.relink_results(context)
check("the original keeps its source", linked(rc, c), rc.name)
check("the copy takes the object it sits on, stray vertex or not", linked(copy, d), copy.name)

# --- nothing plausible -------------------------------------------------------
lost = result("Gone_Retop", 1000)
context.view_layer.update()
relink.relink_results(context)
check("a result with no source nearby keeps its name", lost.name == "Gone_Retop")

# --- renaming is stable, and free when nothing moved --------------------------
check("a forced second pass renames nothing", relink.relink_results(context, force=True) == [])

# --- the button ---------------------------------------------------------------
swap_names(c, d)
bpy.ops.retop.relink_results()
check("the button relinks", linked(rc, c) and linked(copy, d))

# --- empty leftovers -----------------------------------------------------------
empty = bpy.data.objects.new("Rail.001_Retop", bpy.data.meshes.new("Rail.001_Retop"))
mb.get_or_create_collection(context).objects.link(empty)
fresh = bpy.data.objects.new("Screw.009_Retop", bpy.data.meshes.new("Screw.009_Retop"))
mb.get_or_create_collection(context).objects.link(fresh)
kept = source("Screw.009", 12, 300)
before = set(o.name for o in mb.all_result_objects())
bpy.ops.retop.remove_empty_results()
check("only the empty result with no source is removed",
      before - set(o.name for o in mb.all_result_objects()) == {"Rail.001_Retop"})
check("an orphan with faces is kept", "Gone_Retop" in bpy.data.objects)

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURE(S): {FAILURES}")
    sys.exit(1)
print("ALL PASSED")

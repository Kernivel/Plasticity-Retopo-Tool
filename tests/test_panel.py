"""Run inside Blender: blender --background --factory-startup --python tests/test_panel.py

Draws every tab of the N-panel through a stub layout.

Blender only calls `VIEW3D_PT_retop.draw` with a real viewport, so a renamed
property, a bad icon or a removed helper is otherwise found by the user. The
stub checks each property and icon name; it does not check the look.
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
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


try:
    pr.unregister()
except Exception:
    pass
pr.register()

ICONS = {item.identifier for item in
         bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items}
BAD = []


def _icon(icon):
    if icon not in ICONS:
        BAD.append(f"icon {icon}")


class _Stub:
    """Answers every UILayout call the panel makes."""

    def __init__(self):
        self.enabled = True
        self.alert = False
        self.active = True
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.ui_units_x = 0.0

    def box(self):
        return _Stub()

    def column(self, align=False):
        return _Stub()

    def row(self, align=False):
        return _Stub()

    def split(self, factor=0.0, align=False):
        return _Stub()

    def grid_flow(self, **kwargs):
        return _Stub()

    def separator(self, **kwargs):
        return None

    def label(self, text="", icon='NONE'):
        _icon(icon)

    def prop(self, data, name, icon='NONE', **kwargs):
        _icon(icon)
        if name not in data.bl_rna.properties:
            BAD.append(f"property {name}")

    def operator(self, idname, icon='NONE', **kwargs):
        _icon(icon)
        if idname.split(".")[1] not in dir(bpy.ops.retop):
            BAD.append(f"operator {idname}")
        return _Stub()


class _Panel:
    layout = None


state = bpy.context.scene.plasticity_retop
tabs = [item.identifier for item in state.bl_rna.properties["ui_tab"].enum_items]
check("Settings is the last tab", tabs[-1] == 'SETTINGS', tabs)
check("Patch is the first tab", tabs[0] == 'PATCH', tabs)
check("the old Keybinds, System and Picker tabs are gone",
      not {'KEYS', 'SYSTEM', 'PICKER'} & set(tabs), tabs)

# Every section open, so every branch draws.
for name in state.bl_rna.properties.keys():
    if name.startswith("show_") and state.bl_rna.properties[name].type == 'BOOLEAN':
        setattr(state, name, True)

_real_developer_mode = pr.prefs.developer_mode
for developer in (False, True):
    pr.prefs.developer_mode = lambda developer=developer: developer
    pr.ui.prefs.developer_mode = pr.prefs.developer_mode
    for face_id in (-1, 3):
        state.active_face_id = face_id
        for tab in tabs:
            state.ui_tab = tab
            panel = _Panel()
            panel.layout = _Stub()
            BAD.clear()
            try:
                pr.ui.VIEW3D_PT_retop.draw(panel, bpy.context)
                ok, detail = not BAD, ", ".join(BAD)
            except Exception as exc:  # noqa: BLE001 -- reporting it is the test
                ok, detail = False, repr(exc)
            check(f"tab {tab} draws (developer={developer}, patch={face_id})",
                  ok, detail)
pr.prefs.developer_mode = _real_developer_mode
pr.ui.prefs.developer_mode = _real_developer_mode
state.active_face_id = -1
state.ui_tab = 'PATCH'

check("colours carry their alpha",
      len(state.preview_color) == 4 and len(state.result_color) == 4)

pr.unregister()

if FAILURES:
    print(f"\n=== {len(FAILURES)} FAILURE(S)")
    for f in FAILURES:
        print("  -", f)
    sys.exit(1)
print("\n=== ALL CHECKS PASSED")

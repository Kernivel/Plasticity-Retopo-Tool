import textwrap
from typing import TYPE_CHECKING

import bpy

from . import bridge
from . import cad_display
from . import constants
from . import keymap
from . import mesh_build
from . import operators
from . import overlay
from . import patch_data
from . import prefs
from . import sidematch
from . import version

if TYPE_CHECKING:
    from . import state as state_mod

# A square icon reads as a checkbox.
NGON_ICON = 'MESH_CIRCLE'
# Width of a colour swatch, in UI units.
SWATCH_UNITS = 1.6


def _section(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    prop_name: str,
    label: str,
    icon: str = 'NONE',
) -> bpy.types.UILayout | None:
    """Collapsible section header. Returns the body layout when open, else None."""
    box = layout.box()
    header = box.row(align=True)
    header.prop(
        state, prop_name, text="", emboss=False,
        icon='TRIA_DOWN' if getattr(state, prop_name) else 'TRIA_RIGHT',
    )
    header.label(text=label, icon=icon)
    return box if getattr(state, prop_name) else None


def _draw_session(
    layout: bpy.types.UILayout,
    context: bpy.types.Context,
    state: "state_mod.RetopPatchState",
) -> None:
    """Session control: start/stop, current phase, and where commits land."""
    box = layout.box()
    stale = state.session_active and not operators.session_is_running()

    if stale:
        # The scene says "in session" but no modal is listening.
        col = box.column()
        col.alert = True
        col.label(text="Session interrupted", icon='ERROR')
        col.label(text="The viewport is not listening anymore.")
        box.operator("retop.end_session", text="Reset Session State", icon='X')
        box.operator("retop.session", text="Start Retop Session", icon='PLAY')
        return

    if not state.session_active:
        if context.mode != 'OBJECT':
            # Say why the button is greyed out.
            col = box.column(align=True)
            col.label(text=f"Leave {context.mode.replace('_', ' ').title()} to start",
                      icon='INFO')
        box.operator("retop.session", text="Start Retop Session", icon='PLAY')
        box.label(text="Click an object, then its surfaces", icon='INFO')
        return

    if state.session_phase == 'TWEAK':
        # Before the mode check below: here the session put Blender in Edit Mode.
        col = box.column(align=True)
        col.label(text="Hand-editing", icon='EDITMODE_HLT')
        col.label(text=f"In: {state.session_object_name}")
        col.label(text="K knife · Ctrl+R loop · J connect · G move")
        box.operator("retop.end_tweak",
                     text=f"Back to Retop ({keymap.describe('end_tweak')})",
                     icon='LOOP_BACK')
        _draw_tweak_settings(box.column(align=True), state)
        return

    if context.mode != 'OBJECT':
        # The modal passes every event through outside Object Mode.
        paused = box.column(align=True)
        paused.label(text=f"Paused — Blender is in {context.mode.replace('_', ' ').title()}",
                     icon='INFO')
        paused.label(text="Back in Object Mode, pick an object again.")
        box.operator("retop.end_session", text="Stop Session", icon='X')
        return

    phase = state.session_phase
    if phase == 'OBJECT':
        box.label(text="Pick an object", icon='EYEDROPPER')
        box.label(text="Click a Plasticity object in the viewport")
        # Hand-edits the selected object's retopology. Greyed out by its poll,
        # never hidden.
        box.operator("retop.tweak_mesh",
                     text=f"Hand-Edit Selected ({keymap.describe('hand_edit')})",
                     icon='EDITMODE_HLT')
    elif phase == 'PATCH':
        box.label(text="Pick a surface", icon='RESTRICT_SELECT_OFF')
        # Never offered in ADJUST: a re-edit's faces are out of the result mesh.
        box.operator("retop.tweak_mesh",
                     text=f"Hand-Edit Mesh ({keymap.describe('hand_edit')})",
                     icon='EDITMODE_HLT')
        box.label(text=f"In: {state.session_object_name}")
        session_obj = bpy.data.objects.get(state.session_object_name)
        if session_obj is not None:
            # Which mesh commits land in, and what is already in it.
            result = bpy.data.objects.get(mesh_build.result_object_name_for(session_obj))
            if result is not None:
                done = state.committed_patch_count
                box.label(text=f"→ {result.name}: {len(result.data.polygons)} faces, "
                               f"{done} patch(es)", icon='OUTLINER_OB_MESH')
    else:
        box.label(text="Adjust & commit", icon='TOOL_SETTINGS')
        box.label(text=f"In: {state.session_object_name}")
        _draw_composite_patch(box, state)
    box.operator("retop.end_session", text="Stop Session", icon='X')


def _draw_composite_patch(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """The surfaces the patch being adjusted covers, how to add more, and the
    way back out of several.

    The gesture is advertised before any is added: a modified click is hard to
    discover.
    """
    obj = bpy.data.objects.get(state.source_object_name or state.session_object_name)
    surfaces = operators.composite_surfaces(obj, state.active_face_id)
    layout.prop(state, "surface_detail_mode",
                text=f"Flatten Details ({keymap.describe('detail_mode')})",
                icon='MOD_SMOOTH')
    if not surfaces:
        layout.label(text=f"{keymap.describe('add_surface')}: add surfaces to this patch")
        return
    composite = layout.column(align=True)
    flattened = len(operators.composite_details(obj, state.active_face_id))
    composite.label(text=(f"One patch over {len(surfaces)} surfaces, {flattened} flattened"
                          if flattened else f"One patch over {len(surfaces)} surfaces"),
                    icon='SELECT_EXTEND')
    composite.operator("retop.split_patch", text="Split Into Surfaces",
                       icon='MOD_EXPLODE')


def _draw_warnings(
    layout: bpy.types.UILayout,
    context: bpy.types.Context,
    obj: bpy.types.Object | None,
) -> None:
    """Conditions that make retopology silently wrong. Drawn on every tab: they
    only ever appear when something is actually broken.
    """
    # A result mesh whose source object is gone cannot be re-edited.
    orphans = mesh_build.orphan_result_objects(context)
    if orphans:
        warn = layout.box().column(align=True)
        warn.alert = True
        warn.label(text="Retopology with no source object", icon='ERROR')
        for orphan in orphans[:4]:
            warn.label(text=orphan.name)
        for line in _wrapped("Its object is hidden or deleted in Plasticity. It links "
                             "again when a Refresh brings the object back."):
            warn.label(text=line)
        warn.operator("retop.relink_results", icon='LINKED')

    # In a hand-edit the active object is the result mesh on purpose.
    if context.scene.plasticity_retop.session_phase == 'TWEAK':
        return

    if obj is not None and obj.type == 'MESH' and obj.data.get("face_ids"):
        _draw_group_integrity(layout, obj)
        _draw_dropped_composites(layout, obj)

    if obj is None or obj.type != 'MESH' or obj.data.get("face_ids"):
        return

    # A result mesh selected: offer a session on its source.
    source = mesh_build.source_object_for_result(obj)
    if source is not None:
        info = layout.box().column(align=True)
        info.label(text=f"Retopology of '{source.name}'", icon='OUTLINER_OB_MESH')
        info.operator("retop.session", text=f"Retop {source.name}", icon='PLAY')
        return

    if obj in mesh_build.empty_result_objects():
        info = layout.box().column(align=True)
        info.label(text=f"'{obj.name}' is empty", icon='INFO')
        for line in _wrapped("It holds no retopology and belongs to no object. "
                             "It can be removed."):
            info.label(text=line)
        info.operator("retop.remove_empty_results", icon='TRASH')
        return

    # No patch data on the mesh: it cannot be retopped.
    warn = layout.box().column()
    warn.alert = True
    warn.label(text=f"'{obj.name}' has no Plasticity face data", icon='ERROR')
    warn.label(text="Re-import it through the bridge.")


def _draw_dropped_composites(
    layout: bpy.types.UILayout, obj: bpy.types.Object
) -> None:
    """Say so when a patch built from several surfaces no longer applies here.

    Only what `mesh_build.reanchor_composites` could not find again reaches
    this panel.
    """
    dropped = patch_data.analyse(obj.data).dropped_composites
    if not dropped:
        return
    warn = layout.box().column(align=True)
    warn.alert = True
    warn.label(text=f"{len(dropped)} multi-surface patch(es) no longer apply",
               icon='ERROR')
    for line in _wrapped("Their surfaces could not be found on this mesh any more: "
                         "the part's faces were split, merged or removed since. "
                         "Starting a session on it retries; otherwise pick them "
                         "again."):
        warn.label(text=line)


def _wrapped(text: str, width: int = 46) -> list[str]:
    """`text` broken into panel-width lines.

    A `label` does not wrap.
    """
    return textwrap.wrap(text, width) or [text]


def _draw_group_integrity(
    layout: bpy.types.UILayout, obj: bpy.types.Object
) -> None:
    """Say so when `groups`/`face_ids` no longer describe the mesh they are on.

    Shown to everyone, only when something is wrong: `polygon_face_ids` would
    silently assign polygons to the wrong faces.
    Usual cause: the mesh was triangulated, decimated, joined or had a modifier
    applied after import.
    """
    report = cad_display.integrity(obj.data)
    if report.ok:
        return

    warn = layout.box().column(align=True)
    warn.alert = True
    warn.label(text="Patch data does not match this mesh", icon='ERROR')
    for problem in report.problems[:3]:
        warn.label(text=problem)
    if len(report.problems) > 3:
        warn.label(text=f"...and {len(report.problems) - 3} more")
    warn.label(text="Re-import it, or undo what changed the mesh.")
    warn.operator("retop.print_patch_data", icon='CONSOLE')


def _draw_active_patch(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """The picked patch and its spans. Drawn above the tabs, so switching tabs
    never hides the span controls.
    """
    box = layout.box()
    if state.generator_name == constants.RING:
        box.label(text=f"Face {state.active_face_id} — Ring "
                       f"(2 loops, {state.num_sides} corners)")
    else:
        box.label(text=f"Face {state.active_face_id} — {state.generator_name} "
                       f"({state.num_sides} sides)")

    if state.generator_note:
        box.label(text=state.generator_note, icon='INFO')
    if state.recent_note:
        box.label(text=state.recent_note.capitalize(), icon='RECOVER_LAST')

    if state.corner_warning:
        warn = box.column(align=True)
        warn.alert = True
        warn.label(text="Corner detection is unsure here", icon='ERROR')
        warn.label(text=state.corner_warning)

    # Shown whether or not the group editor is open.
    if state.group_warning:
        warn = box.column(align=True)
        warn.alert = True
        warn.label(text="Side groups can't be built", icon='ERROR')
        for line in _wrapped(state.group_warning):
            warn.label(text=line)

    if state.num_loops > 2 and state.generator_name != constants.NGON:
        # Several holes: a span generator covers them over; the n-gon fill
        # keeps them.
        warn = box.column(align=True)
        warn.alert = True
        warn.label(text=f"{state.num_loops} boundary loops — holes ignored", icon='ERROR')
        warn.label(text=f"Press {keymap.describe('ngon_mode')} to fill it as an n-gon, "
                        "holes and all."
                   if state.ngon_available
                   else f"N-gon would take them, but: {state.ngon_unavailable_reason}")

    if state.editing_committed:
        # The old patch is already out of the result mesh; Discard puts it back.
        info = box.column(align=True)
        info.label(text="Re-editing a committed patch", icon='FILE_REFRESH')
        if state.reedit_removed_faces:
            info.label(text=f"Old patch removed ({state.reedit_removed_faces} faces)")
            info.label(text="Discard restores it. Neighbours keep their spans.")
            delete = box.row(align=True)
            delete.alert = True
            delete.operator("retop.delete_patch",
                            text=f"Delete Patch ({keymap.describe('delete_patch')})",
                            icon='TRASH')
        else:
            # Nothing was removed: committing would overlap the old geometry.
            info.alert = True
            info.label(text="Could not find its old faces to remove", icon='ERROR')
            info.label(text="Committing will overlap the existing surface.")

    _draw_match_block(box, state)

    # N-gon is a mode, so it gets its own toggle.
    mode_row = box.row(align=True)
    mode_row.enabled = state.ngon_available or state.ngon_mode
    # Greyed out, the button says why.
    ngon_text = (f"N-gon ({keymap.describe('ngon_mode')})" if state.ngon_available
                 else f"N-gon: {state.ngon_unavailable_reason}")
    mode_row.prop(state, "ngon_mode", text=ngon_text, toggle=True, icon=NGON_ICON)

    if state.ngon_mode and state.ngon_available:
        # Only `ngon_angle`, the n-gon's resolution. Display settings stay in
        # the settings tab.
        box.prop(state, "ngon_angle")
        hint = box.column(align=True)
        hint.label(text=f"{overlay._pair_label('span_more', 'span_less')} over a side: "
                        "set its vertices", icon='INFO')
        if state.ngon_group_counts:
            hint.operator("retop.reset_ngon_counts", icon='LOOP_BACK')
        if state.num_loops > 1:
            holes = state.num_loops - 1
            box.label(text=f"{holes} hole{'s' if holes > 1 else ''} bridged "
                           f"({state.num_loops} n-gons)", icon='MESH_TORUS')
        row = box.row(align=True)
        row.operator("retop.commit_patch",
                     text="Replace" if state.editing_committed else "Commit",
                     icon='CHECKMARK')
        row.operator("retop.clear_preview", text="Discard", icon='X')
        return

    col = box.column(align=True)
    if state.generator_name in constants.TWO_SPAN_GENERATORS:
        u_label, v_label = constants.span_labels(state.generator_name)
        col.prop(state, "span_u", text=u_label)
        col.prop(state, "span_v", text=v_label)
        row = box.row(align=True)
        row.label(text=f"{overlay._pair_label('span_more', 'span_less')} adjusts:")
        row.prop(state, "span_axis", expand=True)
    else:
        col.prop(state, "span")

    box.prop(state, "reproject")
    relax = box.row()
    # Relaxation needs reprojection: greyed out without it.
    relax.enabled = state.reproject
    relax.prop(state, "relax_iterations")
    smooth = box.row()
    smooth.enabled = state.reproject
    smooth.prop(state, "smooth_iterations")
    if state.generator_name == constants.RING and not state.ngon_mode:
        axis = box.column(align=True)
        axis.label(text=f"Align Ring ({keymap.describe('ring_axis')} then X/Y/Z)")
        axis.row(align=True).prop(state, "ring_axis", expand=True)
        if state.ring_axis_note:
            axis.label(text=state.ring_axis_note,
                       icon=('CHECKMARK' if state.ring_axis_ok
                             else 'INFO' if state.ring_axis == 'OFF' else 'ERROR'))

    row = box.row(align=True)
    row.operator("retop.commit_patch",
                 text="Replace" if state.editing_committed else "Commit",
                 icon='CHECKMARK')
    row.operator("retop.clear_preview", text="Discard", icon='X')


def _draw_match_block(
    box: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """Matching a committed neighbour's density along a shared side."""
    references = sidematch.active_sides()
    available = [reference for reference in references if reference.available]
    applied = [reference for reference in references if reference.applied]
    # The red ones: a committed patch across them, and no weld to it.
    cracks = [reference for reference in available if not reference.applied]

    row = box.row(align=True)
    row.operator("retop.toggle_match_mode",
                 text=f"Side Highlight ({keymap.describe('match_mode')})",
                 icon='SNAP_EDGE', depress=state.match_mode)
    if not references:
        return

    # Matched sides first, then the unmatched ones that will crack.
    box.label(text=f"{len(applied)} of {len(references)} sides matched",
              icon='CHECKMARK' if applied else 'INFO')
    if cracks:
        alert = box.column(align=True)
        alert.alert = True
        alert.label(text=f"{len(cracks)} side(s) border a committed patch unmatched",
                    icon='ERROR')

    hovered = None
    if 0 <= state.hovered_side < len(references):
        hovered = references[state.hovered_side]
    if hovered is not None:
        # The same wording as the viewport tooltip (`sidematch.status_of`).
        title, detail = sidematch.status_of(
            hovered, sidematch.side_override_map(state).get(hovered.index))
        note = box.column(align=True)
        # Red only where the viewport is red: available but not applied.
        note.alert = hovered.available and not hovered.applied
        note.label(text=title,
                   icon='CHECKMARK' if hovered.applied else 'INFO')
        note.label(text=detail)

    if not available and not applied:
        box.label(text="No side borders a committed patch", icon='INFO')
    elif state.match_mode:
        box.label(text="Click a side to match it", icon='EYEDROPPER')

    pinned = _pinned_sides(state)
    if pinned:
        box.label(text=f"{len(pinned)} side(s) matched by hand", icon='CHECKMARK')
    released = _released_sides(state)
    if released:
        box.label(text=f"{len(released)} side(s) released by hand", icon='X')

    if state.match_conflicts and state.generator_name != constants.NGON:
        # A grid has one span per direction: only one match per axis wins.
        note = box.column(align=True)
        note.alert = True
        note.label(text=f"{state.match_conflicts} side(s) outvoted", icon='ERROR')
        note.label(text="A grid has one span per direction.")


def _pinned_sides(state: "state_mod.RetopPatchState") -> list[int]:
    """Flat side indices the user has matched by hand on this patch.

    Excludes the released ones (PIN_EXCLUDED), which are stored the same way.
    """
    return sorted(index for index, kind in sidematch.side_override_map(state).items()
                  if kind != sidematch.PIN_EXCLUDED)


def _released_sides(state: "state_mod.RetopPatchState") -> list[int]:
    return sorted(index for index, kind in sidematch.side_override_map(state).items()
                  if kind == sidematch.PIN_EXCLUDED)


def _draw_tweak_settings(
    body: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """How the hand-edit round trip sets Blender's tool settings up.

    Read on the way in: a change mid-edit applies from the next trip.
    """
    body.separator()
    body.label(text="Hand-Edit Setup", icon='SNAP_VERTEX')
    body.prop(state, "tweak_apply_setup")
    # Greyed out while the setup is off.
    options = body.column(align=True)
    options.active = state.tweak_apply_setup
    options.prop(state, "tweak_auto_merge")
    options.prop(state, "tweak_merge_distance")
    options.prop(state, "tweak_snap_surface")
    # Not in the snapshot: applies at once.
    options.separator()
    if mesh_build.retopology_overlay_supported():
        options.prop(state, "tweak_retopology_overlay")
    front = options.row()
    front.active = not (state.tweak_retopology_overlay
                        and mesh_build.retopology_overlay_supported())
    front.prop(state, "tweak_draw_in_front")
    options.prop(state, "tweak_backface_wire")


def _draw_tab_patch(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body = _section(layout, state, "show_patch_settings",
                    "Patch Settings", icon='MOD_MESHDEFORM')
    if body:
        _draw_patch_settings(body.column(), state)

    body = _section(layout, state, "show_matching_settings",
                    "Neighbour Matching", icon='SNAP_EDGE')
    if body:
        col = body.column()
        col.prop(state, "auto_match_neighbours")
        col.prop(state, "match_margin")
        col.prop(state, "reuse_recent_patches")

    body = _section(layout, state, "show_ngon_settings", "N-gon Mode", icon=NGON_ICON)
    if body:
        _draw_ngon_settings(body.column(), state)


def _draw_patch_settings(
    body: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body.label(text="Starting Resolution")
    body.row(align=True).prop(state, "resolution", expand=True)
    body.separator()
    body.label(text="Corners")
    # The corner method is a developer setting: the defaults are the measured
    # best. See "Corners come from two tests" in CLAUDE.md.
    if prefs.developer_mode():
        col = body.column(align=True)
        col.label(text="Grid generators:")
        col.row(align=True).prop(state, "corner_method_spans", expand=True)
        col.label(text="N-gon mode:")
        col.row(align=True).prop(state, "corner_method_ngon", expand=True)
    elif (state.corner_method_spans != 'ANGLE'
            or state.corner_method_ngon != 'BOTH'):
        # Hidden, so offer a way back from a stored non-default.
        warn = body.column(align=True)
        warn.alert = True
        warn.label(text="Corner detection is not on its defaults", icon='ERROR')
        warn.operator("retop.reset_corner_methods", icon='LOOP_BACK')
    # Always live: every method can fall back to the angle test.
    col = body.column(align=True)
    col.prop(state, "corner_angle_threshold")
    col.prop(state, "small_side_tolerance")
    body.prop(state, "anchor_junctions")
    row = body.row(align=True)
    row.prop(state, "show_groups", toggle=True)
    row.prop(state, "show_flow", toggle=True)
    body.prop(state, "boundary_weld_distance")


def _draw_ngon_settings(
    body: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body.prop(state, "ngon_mode", text="Start Patches as N-gons")
    col = body.column(align=True)
    col.prop(state, "ngon_angle")
    col.prop(state, "ngon_planar_tolerance")
    row = body.row(align=True)
    row.prop(state, "ngon_show_verts", text="Vertex Dots")
    sub = row.row(align=True)
    sub.enabled = state.ngon_show_verts
    sub.prop(state, "ngon_vert_size", text="Size")


def _swatch(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    prop_name: str,
    label: str,
) -> None:
    """A small colour square with its name."""
    cell = layout.row(align=True)
    square = cell.row(align=True)
    square.ui_units_x = SWATCH_UNITS
    square.prop(state, prop_name, text="")
    cell.label(text=label)


def _draw_palette(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """Every colour of the addon, as one palette."""
    grid = layout.grid_flow(row_major=True, columns=2, even_columns=True,
                            even_rows=False, align=False)
    _swatch(grid, state, "preview_color", "Preview")
    _swatch(grid, state, "result_color", "Result")
    _swatch(grid, state, "cad_edge_color", "CAD Edges")
    _swatch(grid, state, "flow_color", "Surface Flow")
    _swatch(grid, state, "crack_color", "Cracks")


def _toggle_with_value(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    toggle: str,
    value: str,
    value_text: str,
) -> None:
    """A checkbox and the value it enables, on one row."""
    split = layout.split(factor=0.5, align=True)
    split.prop(state, toggle)
    sub = split.row(align=True)
    sub.enabled = getattr(state, toggle)
    sub.prop(state, value, text=value_text, slider=True)


def _surface_offset_text(state: "state_mod.RetopPatchState") -> str:
    """The lift of the current object, in scene units, or "" if none."""
    try:
        name = state.source_object_name or state.session_object_name
        source = bpy.data.objects.get(name) if name else None
        if source is None:
            return ""
        lift = mesh_build.result_lift(bpy.context, source)
        units = bpy.context.scene.unit_settings
        return bpy.utils.units.to_string(
            units.system, 'LENGTH', lift * units.scale_length, precision=3)
    except Exception:
        # Never raise inside a panel draw.
        return ""


def _draw_tab_display(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body = _section(layout, state, "show_appearance",
                    "Appearance", icon='SHADING_RENDERED')
    if body:
        _draw_palette(body, state)
        body.separator()
        row = body.row(align=True)
        row.prop(state, "result_offset_factor", text="Surface Offset")
        lift = _surface_offset_text(state)
        if lift:
            row.label(text=lift)
        col = body.column(align=True)
        col.prop(state, "result_see_through", text="Draw Retopo In Front")
        _toggle_with_value(col, state, "result_show_wire",
                           "result_wire_opacity", "Opacity")
        _toggle_with_value(col, state, "highlight_all_results",
                           "inactive_result_alpha", "Alpha")
        col = body.column(align=True)
        col.prop(state, "overlay_scale", text="Hint Size")
        col.prop(state, "bubble_scale", text="Bubble Size")
        col.prop(state, "guide_opacity", text="Bubble & Arrow Opacity")

    _draw_cad_display(layout, state)


def _draw_cad_display(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """The Plasticity structure drawn over the source surface.

    Its colours live in the Appearance palette.
    """
    box = _section(layout, state, "show_cad_structure",
                   "Plasticity Structure", icon='MOD_WIREFRAME')
    if box is None:
        return
    box = box.column()

    _toggle_with_value(box, state, "show_cad_edges", "cad_edge_width", "Width")
    sub = box.row()
    sub.enabled = state.show_cad_edges
    sub.prop(state, "show_brep_vertices")
    _toggle_with_value(box, state, "show_surface_flow", "flow_density", "Density")
    box.prop(state, "show_cracks")
    box.prop(state, "cad_display_xray")
    box.row(align=True).prop(state, "cad_display_scope", expand=True)


def _draw_mirror(
    layout: bpy.types.UILayout,
    context: bpy.types.Context,
    state: "state_mod.RetopPatchState",
) -> None:
    """Symmetry on the committed mesh.

    The axes are read off the object's Mirror modifier, for the object the
    session or the selection resolves to.
    """
    body = layout.box().column()
    body.label(text=f"Mirror ({keymap.describe('mirror')})", icon='MOD_MIRROR')

    _source, result = mesh_build.mirror_target(context)
    if result is None:
        body.label(text="Nothing committed to mirror yet", icon='INFO')
        return

    axes = mesh_build.mirror_axes(result)
    row = body.row(align=True)
    for axis, enabled in zip(mesh_build.MIRROR_AXES, axes):
        # Operator buttons show state by being pressed.
        row.operator("retop.mirror_axis", text=axis, depress=enabled).axis = axis

    if not any(axes):
        return

    body.prop(state, "mirror_clip")
    body.prop(state, "mirror_merge_distance")
    body.operator("retop.apply_mirror", text="Apply Mirror", icon='CHECKMARK')


def _draw_tab_output(
    layout: bpy.types.UILayout,
    context: bpy.types.Context,
    state: "state_mod.RetopPatchState",
) -> None:
    _draw_mirror(layout, context, state)

    body = layout.box().column()
    body.label(text="Result Mesh", icon='OUTLINER_OB_MESH')
    body.prop(state, "result_shade_smooth")
    sub_sharp = body.column(align=True)
    sub_sharp.enabled = state.result_shade_smooth
    sub_sharp.prop(state, "sharp_edge_angle")
    sub_sharp.operator("retop.reset_sharp_edges", icon='LOOP_BACK')
    body.prop(state, "mirror_source_collections")
    body.operator("retop.reread_patches", icon='FILE_REFRESH')
    body.operator("retop.relink_results", icon='LINKED')
    row = body.row(align=True)
    row.operator("retop.copy_retopology", text="Copy", icon='COPYDOWN')
    row.operator("retop.paste_retopology", text="Paste", icon='PASTEDOWN')
    if state.clipboard_object:
        body.label(text=f"Copied: {state.clipboard_object}")


def _draw_tab_settings(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    obj: bpy.types.Object | None,
) -> None:
    """Keybinds, picking and the addon itself."""
    body = layout.box().column()
    body.label(text="Keybinds", icon='EVENT_A')
    body.operator("retop.open_keymap_prefs", text="Edit Keybinds…",
                  icon='PREFERENCES')
    body.prop(state, "local_view_include_retop",
              text=f"Keep Retopo in Isolate ({keymap.describe('local_view')})")

    body = _section(layout, state, "show_picking", "Picking",
                    icon='RESTRICT_SELECT_OFF')
    if body:
        col = body.column(align=True)
        col.label(text="Change only if hovering misbehaves.", icon='INFO')
        col.label(text="0 = automatic.")
        col = body.column(align=True)
        col.prop(state, "pick_depth_tolerance")
        col.prop(state, "pick_max_distance")

    body = layout.box().column()
    body.label(text=f"Version {version.ADDON_VERSION} · build {version.BUILD_ID}",
               icon='INFO')
    # Never Blender's Reload Scripts: it half-fails.
    if prefs.developer_mode():
        body.operator("retop.reload_addon", text="Reload Addon Only",
                      icon='FILE_REFRESH')
        _draw_patch_debug(layout, state, obj)


def _draw_patch_debug(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    obj: bpy.types.Object | None,
) -> None:
    """The raw bridge numbers, for when a patch is not the face you expected.

    Behind Developer Mode. The integrity warning is drawn for everyone, with
    the other warnings.
    """
    body = _section(layout, state, "show_patch_data", "Patch Data", icon='MESH_DATA')
    if body is None:
        return
    body = body.column()

    if obj is None or obj.type != 'MESH' or not obj.data.get("face_ids"):
        body.label(text="Select a Plasticity mesh", icon='INFO')
        return

    body.prop(state, "debug_patch_ids")
    sub = body.column(align=True)
    sub.enabled = state.debug_patch_ids
    sub.prop(state, "debug_patch_scope")
    sub.prop(state, "debug_patch_detail")
    cull = sub.row()
    # The hovered patch is always in front: culling does not apply.
    cull.enabled = state.debug_patch_scope != 'HOVER'
    cull.prop(state, "debug_patch_cull")

    report = cad_display.integrity(obj.data)
    body.separator()
    body.label(text=obj.name, icon='OUTLINER_OB_MESH')
    body.label(text=f"{len(report.entries)} patches · {report.loop_total} loops")

    # Whether the export was triangulated. Reported, never required.
    sizes = sorted(report.polygon_sizes.items())
    if report.triangulated:
        body.label(text="Triangulated", icon='MESH_DATA')
    else:
        body.label(text="Not triangulated: "
                        + ", ".join(f"{n}-gon x{count}" for n, count in sizes),
                   icon='INFO')

    body.separator()
    if not state.debug_patch_ids:
        body.label(text="Switch it on to read a patch", icon='INFO')
    elif state.debug_patch_scope == 'HOVER':
        _draw_patch_debug_hover(body)
    elif state.debug_patch_scope == 'SELECTED':
        _draw_patch_debug_selected(body, obj, report)
    else:
        body.label(text=f"Labelling all {len(report.entries)} patches")

    body.separator()
    body.operator("retop.print_patch_data", icon='CONSOLE')


def _draw_patch_debug_hover(layout: bpy.types.UILayout) -> None:
    """The patch under the cursor, named here as well as over the surface.

    Adds the object's name, which the terse viewport label leaves out.
    """
    hovered = overlay.debug_hover
    if hovered is None:
        layout.label(text="Point at a patch in the viewport",
                     icon='RESTRICT_SELECT_ON')
        layout.label(text="Object Mode or Edit Mode -- either.")
        return

    name, face_id = hovered
    hovered_obj = bpy.data.objects.get(name)
    if hovered_obj is None or hovered_obj.type != 'MESH':
        return  # gone since the last mouse move

    table = layout.box().column(align=True)
    table.label(text=hovered_obj.name, icon='OUTLINER_OB_MESH')
    entry = next((e for e in cad_display.integrity(hovered_obj.data).entries
                  if e.face_id == face_id), None)
    if entry is None:
        # No group names this face id (`_draw_group_integrity` explains).
        table.label(text=f"#{face_id}: no group for it", icon='ERROR')
        return
    table.label(text=f"#{entry.face_id}")
    table.label(text=f"loop {entry.loop_start}+{entry.loop_count}")
    table.label(text=f"{entry.poly_count} polygons")


def _draw_patch_debug_selected(
    layout: bpy.types.UILayout,
    obj: bpy.types.Object,
    report: "patch_data.GroupReport",
) -> None:
    wanted = cad_display.selected_face_ids(obj.data)
    selected = [entry for entry in report.entries if entry.face_id in wanted]
    if not selected:
        # Selection reaches the mesh only on leaving Edit Mode.
        layout.label(text="No patch selected", icon='RESTRICT_SELECT_ON')
        layout.label(text="Select in Object Mode, or use Hover.")
        return
    layout.label(text=f"Selected ({len(selected)}):")
    table = layout.box().column(align=True)
    for entry in selected[:8]:
        table.label(text=f"#{entry.face_id} · loop {entry.loop_start}"
                         f"+{entry.loop_count} · {entry.poly_count} poly")
    if len(selected) > 8:
        table.label(text=f"...and {len(selected) - 8} more")


def _draw_tab_bridge(
    layout: bpy.types.UILayout,
    context: bpy.types.Context,
) -> None:
    """The Plasticity bridge's own panel, drawn here.

    Delegated, never rebuilt (`bridge.draw_bridge_panel`). This addon only adds
    the version note. Facet settings are not checked: both exports work.
    """
    body = layout.box().column()
    body.label(text="Plasticity Bridge", icon='EVENT_P')

    status = bridge.status()
    if not status.installed:
        body.separator()
        col = body.column(align=True)
        for line in _wrapped(
            "The Plasticity bridge addon was not found. It is what imports the "
            "meshes this addon retopologizes -- install and enable it, and its "
            "panel appears here."
        ):
            col.label(text=line)
        col.label(text="github.com/nkallen/plasticity-blender-addon", icon='URL')
        return

    note = bridge.version_note()
    if note:
        warn = body.box().column(align=True)
        # Informs, never alerts: untested is not broken.
        warn.label(text="Bridge version", icon='INFO')
        for line in _wrapped(note):
            warn.label(text=line)

    if getattr(context.scene, "prop_plasticity_list_only_visible", False):
        warn = body.box().column(align=True)
        warn.label(text="Only visible is on", icon='INFO')
        for line in _wrapped("Refresh removes the objects hidden in Plasticity. Their "
                             "retopology stays and links again when they come back."):
            warn.label(text=line)

    body.separator()
    failed = bridge.draw_bridge_panel(body, context)
    if failed:
        alert = body.box().column(align=True)
        alert.alert = True
        for line in _wrapped(failed):
            alert.label(text=line)
        alert.label(text=f"Retop is tested against bridge "
                         f"{bridge.version_string(bridge.TESTED_VERSION)}.")


class VIEW3D_PT_retop(bpy.types.Panel):
    bl_label = "Retop"
    bl_idname = "VIEW3D_PT_retop"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Retop"

    def draw(self, context: bpy.types.Context) -> None:
        # Drawing only reads: a recent fingerprint will do.
        with patch_data.fast_fingerprints():
            VIEW3D_PT_retop._draw_panel(self, context)

    def _draw_panel(self, context: bpy.types.Context) -> None:
        layout = self.layout
        state = context.scene.plasticity_retop
        obj = context.active_object

        # Developer Mode: shows whether a deploy took.
        developer = prefs.developer_mode()
        if developer:
            layout.label(text=f"v{version.ADDON_VERSION}  ·  build {version.BUILD_ID}",
                         icon='EXPERIMENTAL')

        # An installed zip cannot be stale.
        stale = version.stale_load() if developer else None
        if stale:
            warn = layout.box().column(align=True)
            warn.alert = True
            warn.label(text="Running older code than is deployed", icon='ERROR')
            warn.label(text=f"On disk: v{stale[0]} · build {stale[1]}")
            warn.operator("retop.reload_addon", text="Reload Addon Only",
                          icon='FILE_REFRESH')
            warn.label(text="If this stays, restart Blender.")

        # --- always on: what the session is doing right now ---
        _draw_session(layout, context, state)
        _draw_warnings(layout, context, obj)
        # The active patch stays above the tabs.
        if state.active_face_id != -1:
            _draw_active_patch(layout, state)

        # --- settings, one tab at a time ---
        layout.separator()
        row = layout.row(align=True)
        row.scale_x = 1.4
        row.scale_y = 1.4
        row.prop(state, "ui_tab", expand=True, icon_only=True)

        tab = state.ui_tab
        if tab == 'DISPLAY':
            _draw_tab_display(layout, state)
        elif tab == 'OUTPUT':
            _draw_tab_output(layout, context, state)
        elif tab == 'BRIDGE':
            _draw_tab_bridge(layout, context)
        elif tab == 'SETTINGS':
            _draw_tab_settings(layout, state, obj)
        else:
            # Also an unknown value from an old file.
            _draw_tab_patch(layout, state)


CLASSES = (VIEW3D_PT_retop,)


def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)


# Teardown must survive a partial registration: it may be handed classes that
# never registered.
def _drop(cls) -> None:
    try:
        bpy.utils.unregister_class(cls)
    except Exception:
        pass


def unregister() -> None:
    for cls in reversed(CLASSES):
        _drop(cls)

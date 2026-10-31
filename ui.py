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
                if done:
                    box.label(text="Click a done patch to re-edit it", icon='FILE_REFRESH')
        box.label(text=f"{keymap.describe('back')}: leave this object")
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
            missing = orphan.name[:-len(mesh_build.RESULT_NAME_SUFFIX)]
            warn.label(text=f"{orphan.name} — '{missing}' is gone")
        warn.label(text="Rename it to <YourObject>_Retop to re-edit it.")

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
    mode_row.prop(state, "ngon_mode", text=f"N-gon ({keymap.describe('ngon_mode')})",
                  toggle=True, icon='MESH_PLANE')
    if not state.ngon_available:
        note = box.column(align=True)
        note.label(text=f"N-gon unavailable: {state.ngon_unavailable_reason}", icon='INFO')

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


def _draw_matching_settings(
    body: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body.prop(state, "auto_match_neighbours")
    body.prop(state, "match_margin")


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
    # Not part of the tool-settings snapshot: takes effect at once.
    options.separator()
    options.prop(state, "tweak_draw_in_front")


def _draw_tab_patch(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body = _section(layout, state, "show_patch_settings",
                    "Patch Settings", icon='MOD_MESHDEFORM')
    if body:
        _draw_patch_settings(body.column(), state)

    body = _section(layout, state, "show_ngon_settings", "N-gon Mode", icon='MESH_PLANE')
    if body:
        _draw_ngon_settings(body.column(), state)


def _draw_patch_settings(
    body: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body.label(text="Starting Resolution")
    body.row(align=True).prop(state, "resolution", expand=True)
    body.separator()
    body.label(text="Corner Detection")
    # The corner method is a developer setting: the defaults are the measured
    # best. See "Corners come from two tests" in CLAUDE.md.
    if prefs.developer_mode():
        col = body.column(align=True)
        col.label(text="Grid generators:")
        col.row(align=True).prop(state, "corner_method_spans", expand=True)
        col.separator()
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
    body.prop(state, "corner_angle_threshold")
    body.prop(state, "small_side_tolerance")
    body.prop(state, "boundary_weld_distance")


def _draw_ngon_settings(
    body: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body.prop(state, "ngon_mode", text="N-gon by default")
    body.prop(state, "ngon_angle")
    body.prop(state, "ngon_planar_tolerance")
    body.separator()
    body.prop(state, "ngon_show_verts")
    sub_dots = body.column()
    sub_dots.enabled = state.ngon_show_verts
    sub_dots.prop(state, "ngon_vert_size")


def _draw_tab_picker(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    body = layout.box().column()
    body.label(text="Picker Settings", icon='RESTRICT_SELECT_OFF')
    body.separator()
    body.prop(state, "length_unit")
    body.separator()
    body.label(text="Matching", icon='SNAP_EDGE')
    _draw_matching_settings(body, state)
    body.separator()
    body.prop(state, "pick_depth_tolerance")
    body.prop(state, "pick_max_distance")
    # Here, with matching: hand-editing is its manual half.
    _draw_tweak_settings(body, state)


def _draw_tab_display(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    # Preview and result share one offset, so one section.
    body = _section(layout, state, "show_appearance",
                    "Appearance", icon='SHADING_RENDERED')
    if body:
        body.prop(state, "result_offset", text="General Offset")

        body.label(text="Preview geometry", icon='SHADING_RENDERED')
        body.prop(state, "preview_color", text="Color")
        body.prop(state, "preview_alpha", slider=True, text="Alpha")

        body.separator()
        body.label(text="Result geometry", icon='SHADING_SOLID')
        body.prop(state, "result_color", text="Color")
        body.prop(state, "result_alpha", slider=True, text="Alpha")

        body.separator()
        body.prop(state, "result_see_through")
        body.prop(state, "result_show_wire")
        # The opacity drives the viewport's own overlay (no per-object setting).
        sub_wire = body.column()
        sub_wire.enabled = state.result_show_wire
        sub_wire.prop(state, "result_wire_opacity", slider=True)
        body.separator()
        body.prop(state, "highlight_all_results")
        sub = body.row()
        sub.enabled = state.highlight_all_results
        sub.prop(state, "inactive_result_alpha", slider=True)

    _draw_cad_display(layout, state)

    box = layout.box().column()
    box.label(text="Keybind Overlay", icon='EVENT_A')
    box.prop(state, "overlay_scale")

    box = layout.box().column()
    box.label(text=f"Isolate  ( {keymap.describe('local_view')} )", icon='ZOOM_SELECTED')
    box.prop(state, "local_view_include_retop")


def _draw_cad_display(
    layout: bpy.types.UILayout, state: "state_mod.RetopPatchState"
) -> None:
    """The Plasticity structure drawn over the source surface.

    Its own block: it describes the CAD model, not the retopology.
    """
    box = _section(layout, state, "show_cad_structure",
                   "Plasticity Structure", icon='MOD_WIREFRAME')
    if box is None:
        return
    box = box.column()
    box.separator()

    box.prop(state, "show_cad_edges",
             text=f"CAD Edges ({keymap.describe('cad_edges')})", toggle=False)
    sub_edges = box.column(align=True)
    sub_edges.enabled = state.show_cad_edges
    sub_edges.prop(state, "cad_edge_color", text="")
    sub_edges.prop(state, "cad_edge_width")
    sub_edges.prop(state, "show_brep_vertices")

    box.separator()
    box.prop(state, "show_surface_flow",
             text=f"Surface Flow ({keymap.describe('surface_flow')})")
    sub_flow = box.column(align=True)
    sub_flow.enabled = state.show_surface_flow
    sub_flow.prop(state, "flow_color", text="")
    sub_flow.prop(state, "flow_density")
    box.separator()
    box.prop(state, "cad_display_xray")
    box.separator()
    box.label(text="Show for:")
    box.row(align=True).prop(state, "cad_display_scope", expand=True)

    # Here, since cracks are drawn on CAD edges.
    box.separator()
    box.prop(state, "show_cracks")
    sub_cracks = box.column(align=True)
    sub_cracks.enabled = state.show_cracks
    sub_cracks.prop(state, "crack_color", text="")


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
    body.label(text="Mirror", icon='MOD_MIRROR')
    body.separator()

    source, result = mesh_build.mirror_target(context)
    if result is None:
        body.label(text="Nothing committed to mirror yet", icon='INFO')
        if source is not None:
            body.label(text=f"Would apply to: {source.name}")
        return

    body.label(text=f"On: {result.name}")
    axes = mesh_build.mirror_axes(result)
    row = body.row(align=True)
    for axis, enabled in zip(mesh_build.MIRROR_AXES, axes):
        # Operator buttons show state by being pressed.
        row.operator("retop.mirror_axis", text=axis, depress=enabled).axis = axis
    body.label(text=f"{keymap.describe('mirror')}, then X / Y / Z", icon='EVENT_A')

    if not any(axes):
        return

    body.separator()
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
    body.label(text="Shading", icon='SHADING_SOLID')
    body.separator()
    body.prop(state, "result_shade_smooth")
    sub_sharp = body.column()
    sub_sharp.enabled = state.result_shade_smooth
    sub_sharp.prop(state, "sharp_edge_angle")
    sub_sharp.label(text="Sharp edges you set by hand are kept", icon='INFO')
    sub_sharp.operator("retop.reset_sharp_edges", icon='LOOP_BACK')

    body = layout.box().column()
    body.label(text="Patch Tracking", icon='FILE_REFRESH')
    body.separator()
    body.label(text="After an applied modifier or a duplicate", icon='INFO')
    body.operator("retop.reread_patches", icon='FILE_REFRESH')

    body = layout.box().column()
    body.label(text="Collections", icon='OUTLINER_COLLECTION')
    body.separator()
    body.prop(state, "mirror_source_collections")


def _draw_tab_keys(layout: bpy.types.UILayout) -> None:
    """A button opening the keybinds on the addon's preferences page."""
    box = layout.box().column(align=True)
    box.label(text="Keybinds", icon='EVENT_A')
    box.separator()
    box.operator("retop.open_keymap_prefs", text="Edit Keybinds…",
                 icon='PREFERENCES')
    box.label(text="Also: Preferences > Keymap > Add-ons")


def _draw_patch_debug(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    obj: bpy.types.Object | None,
) -> None:
    """The raw bridge numbers, for when a patch is not the face you expected.

    Behind Developer Mode. The integrity warning is drawn for everyone, with
    the other warnings.
    """
    body = layout.box().column()
    body.label(text="Patch Data", icon='MESH_DATA')
    body.separator()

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


def _draw_tab_system(
    layout: bpy.types.UILayout,
    state: "state_mod.RetopPatchState",
    obj: bpy.types.Object | None,
) -> None:
    body = layout.box().column()
    body.label(text="System", icon='PREFERENCES')
    body.separator()
    body.label(text=f"Version {version.ADDON_VERSION}")
    body.label(text=f"Build {version.BUILD_ID}")
    body.separator()
    # The reload button only in Developer Mode. Never offer Blender's global
    # Reload Scripts beside it: it can silently half-fail.
    if not prefs.developer_mode():
        body.label(text="Reload button: Preferences > Add-ons > Developer Mode")
        return
    body.operator("retop.reload_addon", text="Reload Addon Only", icon='FILE_REFRESH')
    _draw_patch_debug(layout, state, obj)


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
        layout = self.layout
        state = context.scene.plasticity_retop
        obj = context.active_object

        # Version on every tab: it shows whether a deploy or reload took.
        layout.label(text=f"v{version.ADDON_VERSION}  ·  build {version.BUILD_ID}",
                     icon='EXPERIMENTAL')

        # Warn when the code in memory is older than the code on disk.
        # Developer Mode only: an installed zip cannot be stale.
        stale = version.stale_load() if prefs.developer_mode() else None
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
        if tab == 'PATCH':
            _draw_tab_patch(layout, state)
        elif tab == 'PICKER':
            _draw_tab_picker(layout, state)
        elif tab == 'DISPLAY':
            _draw_tab_display(layout, state)
        elif tab == 'OUTPUT':
            _draw_tab_output(layout, context, state)
        elif tab == 'KEYS':
            _draw_tab_keys(layout)
        elif tab == 'SYSTEM':
            _draw_tab_system(layout, state, obj)
        elif tab == 'BRIDGE':
            _draw_tab_bridge(layout, context)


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

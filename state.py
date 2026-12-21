from typing import Any

import bpy

# NOTE: never `from __future__ import annotations` in a module that registers
# a Blender class: properties are declared as annotations, and stringifying them
# can silently register nothing. See tests/test_registration.py.


def _live_update(self: "RetopPatchState", context: bpy.types.Context) -> None:
    # Lazy import: operators may not be loaded yet at registration.
    from . import operators
    operators.regenerate_active_preview(context)


def _clear_bubble(self: "RetopPatchState", context: bpy.types.Context) -> None:
    # A hidden bubble can't stay hovered.
    self.hovered_bubble = -1


def _appearance_update(self: "RetopPatchState", context: bpy.types.Context) -> None:
    from . import mesh_build
    mesh_build.refresh_preview_appearance(context)


def _result_appearance_update(
    self: "RetopPatchState", context: bpy.types.Context
) -> None:
    from . import mesh_build
    mesh_build.refresh_result_appearance(context)


def _result_shading_update(
    self: "RetopPatchState", context: bpy.types.Context
) -> None:
    from . import mesh_build
    mesh_build.refresh_result_shading(context)


def _mirror_settings_update(
    self: "RetopPatchState", context: bpy.types.Context
) -> None:
    from . import mesh_build
    mesh_build.apply_mirror_settings(context)


def _wire_opacity_update(
    self: "RetopPatchState", context: bpy.types.Context
) -> None:
    from . import mesh_build
    mesh_build.apply_wireframe_opacity(context)


def _patch_debug_update(
    self: "RetopPatchState", context: bpy.types.Context
) -> None:
    """Start or stop the cursor-following modal, then redraw.

    The start is deferred through a timer: an update callback has a restricted
    context.
    """
    from . import operators
    operators.sync_patch_hover()
    _redraw_update(self, context)


def _redraw_update(self: "RetopPatchState", context: bpy.types.Context) -> None:
    """Tag the 3D views, for a property only a draw handler reads.

    Blender does not redraw the viewport for an addon's own overlay setting.
    """
    for window in getattr(context.window_manager, "windows", ()):
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


class RetopPatchState(bpy.types.PropertyGroup):
    active_face_id: bpy.props.IntProperty(name="Active Face Id", default=-1)
    # Whether Shift+click adds details rather than followed surfaces.
    surface_detail_mode: bpy.props.BoolProperty(
        name="Flatten Details",
        description=("Shift+click adds small details the patch passes over as if they "
                     "were not there, for what a normal map will carry, instead of surfaces "
                     "it follows. Shift+click a surface of the patch to switch it"),
        default=False, update=_redraw_update)
    # The composites before the open patch's first surface edit, as JSON, or "".
    # Every exit but a commit puts them back (`operators.restore_surface_edits`).
    surface_edit_origin: bpy.props.StringProperty(name="Surface Edit Origin", default="")
    # The surface under the cursor while Shift is held, or -1, and what
    # Shift+click would do there (`operators.plan_surface_edit`): the surfaces
    # it touches (JSON list), 'ADD' / 'DETAIL' / 'DROP' / 'REFUSED', and why.
    # Written by the modal, read by the overlay and the click.
    surface_hover_face_id: bpy.props.IntProperty(
        name="Surface Under Cursor", default=-1)
    surface_hover_take: bpy.props.StringProperty(name="Surfaces Under Cursor", default="")
    surface_hover_kind: bpy.props.StringProperty(name="Surface Edit", default="")
    surface_hover_note: bpy.props.StringProperty(name="Surface Edit Note", default="")
    generator_name: bpy.props.StringProperty(name="Generator", default="")
    num_sides: bpy.props.IntProperty(name="Num Sides", default=0)
    # Why the side count should not be trusted, or "" (sides.corners_are_uniform).
    corner_warning: bpy.props.StringProperty(name="Corner Warning", default="")
    # Why the generator differs from what the shape suggests, or "", e.g. a
    # holed face routed to the n-gon fill.
    generator_note: bpy.props.StringProperty(name="Generator Note", default="")
    # What the ring's axis alignment did. Empty for other generators.
    ring_axis_note: bpy.props.StringProperty(name="Ring Axis Note", default="")
    ring_axis_ok: bpy.props.BoolProperty(name="Ring Axis Applied", default=False)
    # Whether N-gon mode can run on the active patch (it needs a flat face), and
    # why not. Read by the panel and the N key.
    ngon_available: bpy.props.BoolProperty(name="N-gon Available", default=True)
    ngon_unavailable_reason: bpy.props.StringProperty(name="Why Not", default="")
    # Boundary loops of the active patch. 2 may be a band; more means holes.
    num_loops: bpy.props.IntProperty(name="Boundary Loops", default=1)
    source_object_name: bpy.props.StringProperty(name="Source Object", default="")
    # The active patch was already committed: its faces were taken out on pick,
    # and the snapshot below puts them back if the re-edit is discarded.
    editing_committed: bpy.props.BoolProperty(name="Re-editing Committed Patch", default=False)
    reedit_removed_faces: bpy.props.IntProperty(name="Faces Removed For Re-edit", default=0)
    # Cached for the panel, which redraws on every mouse move.
    committed_patch_count: bpy.props.IntProperty(name="Committed Patches", default=0)
    reedit_backup_mesh: bpy.props.StringProperty(name="Re-edit Snapshot", default="")
    reedit_result_object: bpy.props.StringProperty(name="Re-edit Result Object", default="")

    span_u: bpy.props.IntProperty(name="Span U", default=4, min=1, soft_max=64, update=_live_update)
    span_v: bpy.props.IntProperty(name="Span V", default=4, min=1, soft_max=64, update=_live_update)
    span: bpy.props.IntProperty(name="Span", default=4, min=1, soft_max=64, update=_live_update)
    span_axis: bpy.props.EnumProperty(
        name="Span Direction",
        items=[
            ('U', "U", "Scroll adjusts the U span"),
            ('V', "V", "Scroll adjusts the V span"),
        ],
        default='U',
        description="Which span the mouse wheel adjusts on a quad patch (Tab switches)",
    )
    # Digits typed so far for direct span entry. On the scene so the operators
    # that clear it can reach it.
    typed_span: bpy.props.StringProperty(name="Typed Span", default="")

    # N-gon mode: one face following the boundary instead of a grid. N toggles.
    ngon_mode: bpy.props.BoolProperty(
        name="N-gon", default=False,
        description="Fill the patch with one n-gon following its boundary instead of a span "
                     "grid. Meant for flat faces, where a grid is only wasted geometry. A face "
                     "with holes is filled as one n-gon per hole plus one",
        update=_live_update,
    )
    ngon_angle: bpy.props.FloatProperty(
        name="N-gon Detail Angle", default=20.0, min=1.0, max=180.0,
        description="How much the boundary has to turn before N-gon mode keeps a vertex there. A "
                     "straight side stays a single edge whatever its length; a curve keeps one "
                     "vertex per this many degrees of arc; and a shallow feature that isn't sharp "
                     "enough to be a patch corner -- a chamfer, a crease -- is kept exactly where "
                     "it is as long as it turns more than this. Lower it to follow finer features",
        update=_live_update,
    )

    ngon_planar_tolerance: bpy.props.FloatProperty(
        name="N-gon Flatness Tolerance", default=5.0, min=0.0, max=90.0,
        description="How far a patch's own polygons may tilt from its average normal (degrees) "
                     "and still count as flat. N-gon mode is offered on flat faces only: a "
                     "single face across a curved surface is a flat lid over it, so a bevel or "
                     "a fillet silently loses its shape. Raise it to allow gently curved faces",
        update=_live_update,
    )
    auto_match_neighbours: bpy.props.BoolProperty(
        name="Match Committed Neighbours", default=True,
        description="Where a side of the patch is shared with a neighbour that has already been "
                     "retopologized, reuse that neighbour's own boundary vertices along it -- "
                     "their count and their exact positions -- so the two boundaries weld "
                     "instead of cracking. Applies to every generator: a grid copying only the "
                     "segment count still lands between the neighbour's vertices whenever the "
                     "neighbour didn't space them evenly. Only exact matches are taken "
                     "automatically; the Match Margin is for the sides you point at. Sides with "
                     "no committed neighbour are unaffected",
        update=_live_update,
    )
    # How many matches were outvoted on the last generation: a grid has one
    # count per direction. The panel reports it.
    match_conflicts: bpy.props.IntProperty(name="Match Conflicts", default=0)
    ngon_show_verts: bpy.props.BoolProperty(
        name="Show N-gon Vertices", default=True,
        description="Draw a dot on every boundary vertex while adjusting an n-gon. A span grid "
                     "shows its own topology through its quads, but an n-gon is a single face, "
                     "so its vertices are the only thing there is to judge -- whether a chamfer "
                     "was picked up, whether a curve is dense enough",
    )
    ngon_vert_size: bpy.props.FloatProperty(
        name="Vertex Dot Size", default=11.0, min=2.0, max=40.0,
        description="Size of the N-gon vertex dots, in pixels",
    )

    resolution: bpy.props.EnumProperty(
        name="Resolution",
        items=[
            ('VERY_LOW', "Very Low", "Quarter of the computed span count", '', 0),
            ('LOW', "Low", "Half the computed span count", '', 1),
            ('MID', "Mid", "The span count computed from the patch itself", '', 2),
            ('HIGH', "High", "Twice the computed span count", '', 3),
            ('EXTREME', "Extreme", "Four times the computed span count", '', 4),
        ],
        default='MID',
        description="Scales the span count a new patch starts at. The generators size a patch "
                     "from its own edge lengths, which is the right shape but not necessarily "
                     "the density you want -- this saves scrolling every patch back down to it. "
                     "It only sets the starting point: a span taken from a committed neighbour "
                     "still wins, or the two would not weld",
        update=_live_update,
    )

    # Two settings, since the modes want opposite things: extra corners turn a
    # grid into an N-Side fan, but cost an n-gon nothing. Behind Developer Mode.
    corner_method_spans: bpy.props.EnumProperty(
        name="Corners (Grid)",
        items=[
            ('ANGLE', "Angle", "Corners where the boundary turns sharper than the threshold "
                               "below. The default for grids: it gives a bevel or a fillet the "
                               "four sides it should have", 'DRIVER_ROTATIONAL_DIFFERENCE', 0),
            ('BOTH', "Both", "Angle corners plus a corner wherever the neighbouring Plasticity "
                             "face changes. Follows the CAD more closely, but every extra corner "
                             "is an extra side, so a curved patch can end up as an N-Side fan",
             'CHECKBOX_HLT', 1),
            ('TOPOLOGY', "Topology", "Corners only where the neighbouring Plasticity face "
                                     "changes. Falls back to the angle test on a boundary that "
                                     "has no such junction", 'MOD_BOOLEAN', 2),
        ],
        default='ANGLE',
        description="How a patch boundary is split into sides for the span-based generators "
                     "(Quad, Triangle, Wedge, N-Side, Ring)",
        update=_live_update,
    )
    corner_method_ngon: bpy.props.EnumProperty(
        name="Corners (N-gon)",
        items=[
            ('BOTH', "Both", "Angle corners plus a corner wherever the neighbouring Plasticity "
                             "face changes. The default for n-gons: extra corners only add "
                             "boundary vertices, and they are what catches a chamfer too gentle "
                             "for the angle test", 'CHECKBOX_HLT', 0),
            ('TOPOLOGY', "Topology", "Corners only where the neighbouring Plasticity face "
                                     "changes. Falls back to the angle test on a boundary that "
                                     "has no such junction", 'MOD_BOOLEAN', 1),
            ('ANGLE', "Angle", "Corners where the boundary turns sharper than the threshold "
                               "below only. Shallow features are swallowed into a side",
             'DRIVER_ROTATIONAL_DIFFERENCE', 2),
        ],
        default='BOTH',
        description="How a patch boundary is split into sides in N-gon mode",
        update=_live_update,
    )

    # Cut a side at each B-rep junction inside it, so a vertex lands there.
    # See "Junctions inside a side" in CLAUDE.md.
    anchor_junctions: bpy.props.BoolProperty(
        name="Vertex on Junctions", default=True,
        description="Put a vertex where another Plasticity edge meets a side, so the "
                    "neighbouring patches can weld to it. The side count does not change",
        update=_live_update,
    )
    corner_angle_threshold: bpy.props.FloatProperty(
        name="Corner Angle Threshold", default=135.0, min=1.0, max=179.0,
        description="Boundary turns sharper than this (degrees) are treated as corners",
        update=_live_update,
    )
    small_side_tolerance: bpy.props.FloatProperty(
        name="Small Side Tolerance", default=0.0, min=0.0, precision=4,
        subtype='DISTANCE',
        description="Merge a boundary side shorter than this into "
                     "the next one, so a sliver left by the tessellation doesn't cost the patch "
                     "a whole extra side. 0 = never merge",
        update=_live_update,
    )
    reproject: bpy.props.BoolProperty(
        name="Reproject", default=True,
        description="Snap interior grid vertices onto the original CAD surface to follow curvature/fillets",
        update=_live_update,
    )
    ring_axis: bpy.props.EnumProperty(
        name="Ring Axis", default='AUTO',
        description="Turn a cornerless ring so a row of its edges lies on a local axis "
                     "plane. Use an even Around count for a clean mirror",
        items=[
            ('OFF', "Off", "Keep the rim's own start"),
            ('AUTO', "Auto", "The axis plane nearest the object origin"),
            ('X', "X", "Edges along the local X axis"),
            ('Y', "Y", "Edges along the local Y axis"),
            ('Z', "Z", "Edges along the local Z axis"),
        ],
        update=_live_update,
    )
    # Unconditional smoothing after Relax. See "Smoothing" in CLAUDE.md.
    smooth_iterations: bpy.props.IntProperty(
        name="Smooth", default=0, min=0, max=30, soft_max=16,
        description="Smooth the interior after Relax: every interior vertex moves towards "
                    "the average of its neighbours, on the CAD surface, boundary fixed. "
                    "Evens out rows that bend or lean when two sides follow different "
                    "neighbours. A move that turns a cell over is refused. 0 disables it",
        update=_live_update,
    )
    relax_iterations: bpy.props.IntProperty(
        name="Relax", default=8, min=0, max=30, soft_max=16,
        description="Even out the interior cells after the grid is built, without moving "
                     "its boundary: each pass pulls every interior vertex towards the average "
                     "of its neighbours and puts it back on the CAD surface. This is what "
                     "un-bunches the cells along a concave edge -- the rim of a hole, a slot's "
                     "flank -- where a grid between opposite sides crowds them. 0 disables it; "
                     "it needs Reproject, since without the surface to land on it would only "
                     "shrink the patch inwards. A cap rather than a dose: each pass only takes "
                     "the moves that improve the worst cell they touch, and the whole thing "
                     "stops as soon as no cell is badly shaped, so a patch that is already "
                     "clean costs one look and comes back untouched",
        update=_live_update,
    )

    # RGBA: the picker carries the alpha.
    preview_color: bpy.props.FloatVectorProperty(
        name="Preview Color", subtype='COLOR', size=4, default=(1.0, 0.45, 0.05, 0.33),
        min=0.0, max=1.0,
        description="Colour and opacity of the preview. In Solid shading, set the "
                     "viewport's colour to Object to see it",
        update=_appearance_update,
    )
    result_color: bpy.props.FloatVectorProperty(
        name="Result Color", subtype='COLOR', size=4, default=(0.15, 0.55, 0.95, 1.0),
        min=0.0, max=1.0,
        description="Colour and opacity of the committed retopology. In Solid shading, set "
                     "the viewport's colour to Object to see it",
        update=_result_appearance_update,
    )
    result_offset_factor: bpy.props.FloatProperty(
        name="Surface Offset", default=1.0, min=0.0, soft_max=10.0, step=10, precision=2,
        description="Lift the retopology off the CAD surface so the two don't z-fight. "
                     "1 is 0.1%% of the model's size, so it drags the same on any model. "
                     "0 turns it off. Viewport only: the stored geometry stays on the surface",
        update=_result_appearance_update,
    )
    result_shade_smooth: bpy.props.BoolProperty(
        name="Shade Smooth", default=True,
        description="Shade the committed retopology smooth and mark its creases sharp, so it "
                     "reads like the Plasticity model it was built from. Creases are the borders "
                     "between two patches that meet at more than the angle below -- a patch is "
                     "one CAD surface, so its own interior is never creased",
        update=_result_shading_update,
    )
    sharp_edge_angle: bpy.props.FloatProperty(
        name="Sharp Edge Angle", default=30.0, min=0.0, max=180.0,
        description="A border between two patches meeting at more than this angle (degrees) is "
                     "marked as a sharp edge. Raise it to keep more borders smooth (a fillet "
                     "running into the face it blends), lower it to crease more of them",
        update=_result_shading_update,
    )
    result_see_through: bpy.props.BoolProperty(
        name="See Retopo Through Meshes", default=True,
        description="Draw the retopology on top of everything else, so it stays visible through "
                     "the CAD surface and anything else in the scene. Off: it is occluded like "
                     "any other object, which is how you check it actually sits on the surface "
                     "rather than floating off it. V toggles it",
        update=_result_appearance_update,
    )
    result_show_wire: bpy.props.BoolProperty(
        name="Show Wireframe", default=True,
        description="Draw the retopology wireframe over its surface while a session is running. "
                     "With smooth shading on, this is what makes the topology readable at all. "
                     "Result meshes no session is working on never show a wireframe either way",
        update=_result_appearance_update,
    )
    result_wire_opacity: bpy.props.FloatProperty(
        name="Wireframe Opacity", default=0.5, min=0.0, max=1.0,
        description="Strength of the wireframe. Blender has no per-object setting for this: it "
                     "drives the 3D viewport's own Wireframe Opacity overlay, so it applies to "
                     "every object showing a wireframe in that viewport",
        update=_wire_opacity_update,
    )
    highlight_all_results: bpy.props.BoolProperty(
        name="Show All Retopo", default=True,
        description="While a session is running, show every retopology mesh in the scene (not just "
                     "the one being worked on), dimmed with the alpha below",
        update=_result_appearance_update,
    )
    inactive_result_alpha: bpy.props.FloatProperty(
        name="Other Retopo Alpha", default=0.25, min=0.0, max=1.0,
        description="Opacity of the retopology meshes that aren't the one currently being worked on",
        update=_result_appearance_update,
    )

    # --- CAD structure display (see cad_display.py) ---------------------------
    show_cad_edges: bpy.props.BoolProperty(
        name="Show CAD Edges", default=False,
        description="Draw the Plasticity edges -- the borders between CAD faces -- over the "
                     "source surface while a session runs. Rebuilt from the face ids the bridge "
                     "writes into the mesh, so it needs no live connection. E toggles it",
    )
    show_brep_vertices: bpy.props.BoolProperty(
        # Off by default: hundreds of dots bury the edges.
        name="Show CAD Vertices", default=False,
        description="Dot every junction where two CAD edges meet -- a genuine B-rep vertex, as "
                     "opposed to the many boundary vertices the mesher put down. Those are the "
                     "points patches weld to each other by. These dots are drawn in screen space "
                     "and always sit on top, even with 'Draw Through the Mesh' off",
    )
    show_surface_flow: bpy.props.BoolProperty(
        name="Show Surface Flow", default=False,
        description="Draw the grid each CAD face would be retopologized into, at a low density. "
                     "Plasticity's own isoparametric curves are not in the bridge data -- the "
                     "protocol carries no surface parameters at all -- so these are derived from "
                     "each face's boundary by the same Coons interpolation the generators use. On "
                     "a fillet or a swept face they land very close to the real isoparms",
    )
    flow_density: bpy.props.IntProperty(
        name="Flow Density", default=3, min=1, max=12,
        description="Lines per direction in the surface flow display",
    )
    cad_display_scope: bpy.props.EnumProperty(
        name="Show For",
        items=[
            ('OBJECT', "Whole Object", "Every CAD face of the object being retopologized", '', 0),
            ('ACTIVE', "Active Patch", "Only the patch under the cursor", '', 1),
        ],
        default='OBJECT',
        description="How much of the CAD structure to draw. The whole object is what makes the "
                     "model's layout readable; one patch is what keeps a dense part legible",
    )
    cad_display_xray: bpy.props.BoolProperty(
        # Off by default: the far side would show through on a curved part.
        name="Draw Through the Mesh", default=False,
        description="Draw the CAD edges and surface flow over everything, including the parts of "
                     "the model in front of them. Off: they are occluded like real geometry, so "
                     "the back of a part stops showing through the front -- which is what makes a "
                     "curved or enclosed shape readable. They are nudged towards the viewer just "
                     "enough not to z-fight with the surface they lie on",
    )
    show_cracks: bpy.props.BoolProperty(
        # On by default, unlike the other overlays: it reports a defect.
        name="Show Cracked Borders", default=True,
        description="Dash the CAD edges where two committed patches were both retopologized but "
                     "did not weld to each other -- the seam left behind when one patch's spans "
                     "are changed after its neighbour was matched to it. Only borders with a "
                     "committed patch on both sides count: one that simply has not been "
                     "retopologized yet is not a crack",
    )
    crack_color: bpy.props.FloatVectorProperty(
        name="Cracked Border Color", subtype='COLOR', size=3, default=(1.0, 0.25, 0.2),
        min=0.0, max=1.0, description="Colour of the cracked-border overlay",
    )
    cad_edge_color: bpy.props.FloatVectorProperty(
        name="CAD Edge Color", subtype='COLOR', size=3, default=(0.1, 0.9, 1.0),
        min=0.0, max=1.0, description="Colour of the Plasticity edge overlay",
    )
    cad_edge_width: bpy.props.FloatProperty(
        name="CAD Edge Width", default=2.0, min=0.5, max=10.0,
        description="Width of the Plasticity edge overlay, in pixels",
    )
    flow_color: bpy.props.FloatVectorProperty(
        name="Surface Flow Color", subtype='COLOR', size=3, default=(0.65, 0.45, 1.0),
        min=0.0, max=1.0, description="Colour of the surface flow overlay",
    )

    match_margin: bpy.props.FloatProperty(
        name="Match Margin", default=2.0, min=0.0, max=25.0, subtype='PERCENTAGE',
        description="How far a committed retopology vertex may sit off a side, as a percentage "
                     "of that side's length, and still be offered as something to match. Raise "
                     "it to reach a neighbour whose edges have drifted from the CAD boundary -- "
                     "a coarse one whose chords cut across a curve, say. Only the sides you "
                     "point at use this margin: automatic matching stays exact, or it would "
                     "reach for whatever happens to be nearby",
        update=_live_update,
    )
    pick_depth_tolerance: bpy.props.FloatProperty(
        name="Hover Hold Depth", default=0.0, min=0.0, soft_max=100.0, precision=4,
        subtype='DISTANCE',
        description="Keep the hovered surface when another one lies this close in front. "
                     "Stops the hover flickering between stacked surfaces. "
                     "0 = automatic, scaled to the view distance",
    )
    pick_max_distance: bpy.props.FloatProperty(
        name="Pick Range", default=0.0, min=0.0, soft_max=100000.0,
        subtype='DISTANCE',
        description="Ignore surfaces farther than this from the view. "
                     "Useful in a large scene. 0 = no limit",
    )

    boundary_weld_distance: bpy.props.FloatProperty(
        name="Boundary Weld Distance", default=1e-4, min=0.0, soft_max=100.0, precision=4,
        subtype='DISTANCE',
        description="Merge distance used to stitch a newly committed "
                     "patch's boundary onto an already-committed neighbor's matching boundary. "
                     "Increase if a shared edge with matching spans still shows as a crack instead "
                     "of fully welding",
    )

    # --- matching a side to a committed neighbour (see sidematch.py) ---
    match_mode: bpy.props.BoolProperty(
        name="Match Neighbour", default=True,
        description="Highlight the sides of the patch being adjusted, so clicking one matches "
                     "its committed neighbour's vertices. On by default: a left click has "
                     "nothing else to do while adjusting, so a click away from any side commits "
                     "and a click on one matches it. M turns the highlighting off",
    )
    # Index into the active patch's flat side list, or -1. Written by the modal,
    # read by the overlay.
    hovered_side: bpy.props.IntProperty(name="Hovered Side", default=-1)
    # The committed patch Ctrl+click would copy a density from, or -1.
    # Written by the modal, read by the overlay.
    copy_hover_face_id: bpy.props.IntProperty(name="Copy Source", default=-1)
    # The patch last copied from, and whether U and V were swapped. Clicking it
    # again swaps them. Per patch: cleared by `set_active_patch`.
    copy_source_face_id: bpy.props.IntProperty(name="Copied From", default=-1)
    copy_source_swapped: bpy.props.BoolProperty(name="Copied Swapped", default=False)
    # {flat side index: PIN_* kind} as JSON: the sides matched or excluded by
    # hand. Cleared whenever the active patch changes.
    side_overrides: bpy.props.StringProperty(name="Side Overrides", default="")

    # --- the corner set of the active patch (Ctrl+click a side to edit it) ---
    #
    # Grouping sides lets e.g. a five-sided face be built as a quad.
    # A sub-state of ADJUST, not a phase: it takes the mouse and the commit keys
    # while open (`operators._in_phase`).
    corner_edit: bpy.props.BoolProperty(name="Editing Corners", default=False)
    # The group numbers, shown and clickable without opening the editor.
    show_groups: bpy.props.BoolProperty(
        name="Side Groups", default=True, update=_clear_bubble,
        description="Show each side's group number while adjusting a patch. Click a "
                    "number to step its group, Ctrl+click to step it back",
    )
    bubble_scale: bpy.props.FloatProperty(
        name="Bubble Size", default=0.75, min=0.4, max=2.0,
        description="Size of the side group bubbles",
    )
    guide_opacity: bpy.props.FloatProperty(
        name="Bubble & Arrow Opacity", default=0.1, min=0.1, max=1.0, subtype='FACTOR',
        description="Opacity of the side group bubbles and the flow arrows. The bubble under the cursor is opaque",
    )
    # Arrows across a quad, between the sides that share a span.
    show_flow: bpy.props.BoolProperty(
        name="Flow Arrows", default=True,
        description="Draw an arrow between opposite sides of a quad patch, with the "
                    "span they share. Edge loops run along these arrows",
    )
    # The side whose group bubble is under the cursor, by flat index, or -1.
    hovered_bubble: bpy.props.IntProperty(name="Hovered Group Bubble", default=-1)
    # {side index: group number} as JSON, only for sides the user changed
    # (`sidematch.group_numbers` fills in the rest). Per patch.
    side_groups: bpy.props.StringProperty(name="Side Groups", default="")
    # The active patch's own junction setting: -1 follows `anchor_junctions`,
    # 0 off, 1 on. Restored from the patch's record (`load_patch_choices`).
    patch_junctions: bpy.props.IntProperty(name="Patch Junctions", default=-1, min=-1, max=1)
    # What is wrong with the current grouping, or "" (sidematch.group_problems).
    group_warning: bpy.props.StringProperty(name="Group Warning", default="")
    # The grouping to put back on Esc.
    side_groups_backup: bpy.props.StringProperty(name="Group Backup", default="")
    # {group key: segments} as JSON, set with Ctrl+wheel over a side in n-gon
    # mode (`sidematch.ngon_group_key`). Per patch.
    ngon_group_counts: bpy.props.StringProperty(
        name="N-gon Side Counts", default="")

    # --- retop session (see operators.RETOP_OT_session) ---
    session_active: bpy.props.BoolProperty(name="Session Active", default=False)
    session_object_name: bpy.props.StringProperty(name="Session Object", default="")
    session_phase: bpy.props.EnumProperty(
        name="Session Phase",
        items=[
            ('OBJECT', "Pick an object", "Waiting for you to click a Plasticity object"),
            ('PATCH', "Pick a surface", "Waiting for you to click a patch on the current object"),
            ('ADJUST', "Adjust & commit", "Tweaking spans on the picked patch"),
            ('TWEAK', "Hand-edit", "Blender's Edit Mode has the result mesh; the session is "
                                    "waiting for Tab to take it back"),
        ],
        default='OBJECT',
    )

    # --- hand-editing the result mesh (see tweak.py) ---
    #
    # The settings the Edit Mode round trip is set up with, and what it needs to
    # undo the setup.
    tweak_apply_setup: bpy.props.BoolProperty(
        name="Set Up Edit Mode", default=True,
        update=_appearance_update,
        description="Change snapping, Auto Merge and In Front when hand-editing. Off: Edit Mode "
                     "opens with your own tool settings untouched, for when another addon "
                     "changes them too",
    )
    tweak_merge_distance: bpy.props.FloatProperty(
        name="Auto-Merge Distance", default=1e-3, min=0.0, soft_max=100.0, precision=4,
        subtype='DISTANCE',
        description="Threshold for Blender's Auto Merge while "
                     "hand-editing: a vertex dropped this close to another is merged into it, so "
                     "closing a seam is a drag rather than a drag followed by Merge by Distance. "
                     "Larger than the Boundary Weld Distance on purpose -- that one closes a gap "
                     "the generators left at float precision, this one has to forgive a hand",
    )
    tweak_auto_merge: bpy.props.BoolProperty(
        name="Auto Merge", default=True,
        description="Turn Blender's Auto Merge on while hand-editing. Off: vertices are only "
                     "merged when you ask (M > By Distance), which is safer on dense retopology "
                     "where the threshold could catch a neighbouring vertex",
    )
    tweak_draw_in_front: bpy.props.BoolProperty(
        name="Draw In Front While Editing", default=True,
        update=_appearance_update,
        description="Draw the retopology over the CAD surface for the length of a hand-edit, so "
                     "the vertices you are moving stay visible where the surface would hide "
                     "them. This is Blender's own In Front flag, not a lift: nothing moves, so "
                     "what you see is still exactly where the topology is. Off: the retopology "
                     "is occluded as usual, which is how you check it sits on the surface",
    )
    tweak_retopology_overlay: bpy.props.BoolProperty(
        name="Retopology Overlay", default=True,
        description="Use Blender's Retopology overlay while hand-editing: see-through faces, "
                     "pushed toward the view by the surface offset. Replaces Draw In Front. "
                     "Needs Blender 3.6 or later",
    )
    tweak_backface_wire: bpy.props.BoolProperty(
        name="Back Faces as Wire", default=True,
        description="Turn on Backface Culling while hand-editing, so a flipped face shows as "
                     "wire only",
    )
    tweak_snap_surface: bpy.props.BoolProperty(
        name="Snap to CAD Surface", default=True,
        description="Add Face Nearest to the vertex snapping while hand-editing, so a vertex you "
                     "drag stays on the Plasticity surface instead of floating off it. Off: only "
                     "vertex snapping, for when you are welding two retopo vertices together and "
                     "the surface is in the way",
    )
    # Tool settings before the round trip, as JSON. On the scene so a reload
    # mid-edit keeps them.
    tweak_saved_tool_settings: bpy.props.StringProperty(
        name="Saved Tool Settings", default="")
    # 3D view overlay and shading before the round trip, as JSON.
    tweak_saved_view_settings: bpy.props.StringProperty(
        name="Saved View Settings", default="")
    tweak_return_object: bpy.props.StringProperty(
        name="Hand-edit Return Object", default="")
    # The object the round trip is about, and the phase it started from.
    tweak_source_object: bpy.props.StringProperty(
        name="Hand-edit Source Object", default="")
    tweak_return_phase: bpy.props.StringProperty(
        name="Hand-edit Return Phase", default="")
    # The object `retop.copy_retopology` remembered.
    clipboard_object: bpy.props.StringProperty(name="Copied Retopology", default="")
    # The last committed patches, as JSON (`operators.remember_recent_patch`).
    recent_patches: bpy.props.StringProperty(name="Recent Patches", default="")
    recent_note: bpy.props.StringProperty(name="Recent Patch Note", default="")
    reuse_recent_patches: bpy.props.BoolProperty(
        name="Reuse Recent Spans", default=True,
        description="Start a new patch with the spans of one of the last five committed, "
                    "when one has about the same size. U and V are swapped when that fits better",
    )

    # --- symmetry (see mesh_build.set_mirror_axes) ---
    #
    # The mirrored axes live on each object's Mirror modifier. These two are
    # how the mirror behaves, for every object.
    mirror_clip: bpy.props.BoolProperty(
        name="Clip at the Plane", default=True,
        description="Stop vertices being dragged across the mirror plane while hand-editing, and "
                     "hold the ones already on it there. Off: a vertex can cross, which shows up "
                     "as the two halves overlapping",
        update=_mirror_settings_update,
    )
    mirror_merge_distance: bpy.props.FloatProperty(
        name="Mirror Merge Distance", default=1e-3, min=0.0, soft_max=100.0, precision=4,
        subtype='DISTANCE',
        description="Merge vertices this close to the mirror plane with their own reflection, so "
                     "the seam down the middle closes instead of being two coincident edges. "
                     "0 turns the merge off entirely",
        update=_mirror_settings_update,
    )

    # --- output organisation ---
    mirror_source_collections: bpy.props.BoolProperty(
        name="Mirror Inbox Collections", default=True,
        description="File each <Object>_Retop mesh under a copy of the collection hierarchy the "
                     "source object has inside Plasticity's Inbox, rebuilt beneath the Retop "
                     "collection. The collections the bridge creates above Inbox are ignored. "
                     "Off: every result mesh sits flat at the top of Retop",
    )

    # --- viewport behaviour ---
    local_view_include_retop: bpy.props.BoolProperty(
        name="Keep Retopo in Isolate", default=True,
        description="When you isolate an object with '/', pull its <Object>_Retop mesh and the "
                     "live preview into the isolated view too. Off: '/' isolates the selection "
                     "on its own, hiding the retopology you're building",
    )

    # --- N-panel tabs, most used first ---
    # Numbers stay stable: a saved file stores them.
    ui_tab: bpy.props.EnumProperty(
        name="Settings Tab",
        items=[
            ('PATCH', "Patch", "Resolution, corners, matching and n-gons",
             'MOD_MESHDEFORM', 0),
            ('DISPLAY', "Display", "Colours and overlays", 'SHADING_RENDERED', 2),
            ('OUTPUT', "Output", "Mirror, shading and collections of the result",
             'OUTLINER_COLLECTION', 3),
            ('BRIDGE', "Bridge", "The Plasticity bridge's own panel", 'EVENT_P', 6),
            ('SETTINGS', "Settings", "Keybinds, picking, version", 'PREFERENCES', 5),
        ],
        default='PATCH',
    )

    overlay_scale: bpy.props.FloatProperty(
        name="Keybind Overlay Size", default=1.0, min=0.5, max=2.5,
        description="Size of the keybind hints drawn at the bottom of the viewport. They are "
                     "drawn in pixels, so they shrink on a 4K screen and crowd a small one",
    )

    # --- patch data debug display (see cad_display.patch_labels) --------------
    #
    # The raw numbers the bridge writes, on screen, to debug the input.
    # Behind Developer Mode.
    debug_patch_ids: bpy.props.BoolProperty(
        name="Show Patch Data", default=False,
        description="Write each patch's Plasticity face id over the surface, with the "
                     "group range the bridge recorded for it. Works with no session running, "
                     "and in Edit Mode: it describes the imported mesh, not the retopology",
        update=_patch_debug_update,
    )
    debug_patch_scope: bpy.props.EnumProperty(
        name="Label",
        items=[
            ('HOVER', "Hover", "The patch under the cursor, in Object or Edit Mode", '', 0),
            ('SELECTED', "Selected", "The patches with a selected polygon (Object Mode: "
                                      "Blender writes selection back to the mesh on leaving "
                                      "Edit Mode)", '', 1),
            ('ALL', "All", "Every patch at once -- a wall of text on a real part", '', 2),
        ],
        # Hover by default: it needs no selection and works in Edit Mode.
        default='HOVER',
        description="Which patches to label",
        update=_patch_debug_update,
    )
    debug_patch_detail: bpy.props.BoolProperty(
        name="Show Loop Range", default=True,
        description="Include loop_start, loop_count and the polygon count under each face id. "
                     "Off: just the id, which is what stays readable with many patches labelled",
        update=_redraw_update,
    )
    debug_patch_cull: bpy.props.BoolProperty(
        name="Front Faces Only", default=True,
        description="Skip the patches facing away from the view. The labels are screen-space "
                     "text with no depth to test, so without this the far side of a closed part "
                     "writes its labels over the near side",
        update=_redraw_update,
    )

    # --- collapsible UI sections (sub-sections inside a tab) ---
    show_patch_settings: bpy.props.BoolProperty(name="Patch Settings", default=True)
    show_matching_settings: bpy.props.BoolProperty(name="Matching", default=False)
    show_ngon_settings: bpy.props.BoolProperty(name="N-gon Mode", default=False)
    # One section for preview and result: they share one offset.
    show_appearance: bpy.props.BoolProperty(name="Appearance", default=True)
    show_cad_structure: bpy.props.BoolProperty(name="Plasticity Structure", default=True)
    show_picking: bpy.props.BoolProperty(name="Picking", default=False)
    show_patch_data: bpy.props.BoolProperty(name="Patch Data", default=False)


# Multipliers for the Resolution preset: powers of two, times 0.75, since the
# computed spans read about a quarter too dense.
RESOLUTION_TRIM = 0.75
RESOLUTION_FACTORS: dict[str, float] = {
    'VERY_LOW': 0.25 * RESOLUTION_TRIM,
    'LOW': 0.5 * RESOLUTION_TRIM,
    'MID': 1.0 * RESOLUTION_TRIM,
    'HIGH': 2.0 * RESOLUTION_TRIM,
    'EXTREME': 4.0 * RESOLUTION_TRIM,
}


def scale_default_spans(
    state: RetopPatchState, defaults: dict[str, Any]
) -> dict[str, Any]:
    """Apply the Resolution preset to a generator's computed spans.

    Only the computed defaults. Propagated and committed spans are applied
    after this and must never be scaled.
    """
    factor = RESOLUTION_FACTORS.get(state.resolution, 1.0)
    if factor == 1.0:
        return defaults
    return {key: max(1, int(round(value * factor))) if isinstance(value, int) else value
            for key, value in defaults.items()}


# Settings stored in Blender units, shown in the scene's units.
DISTANCE_PROPS = (
    "small_side_tolerance",
    "pick_depth_tolerance",
    "pick_max_distance",
    "boundary_weld_distance",
    "tweak_merge_distance",
    "mirror_merge_distance",
)

# Raw values of the removed `length_unit` enum.
_LEGACY_UNIT_SCALE: dict[int, float] = {0: 0.001, 1: 0.01, 2: 1.0, 3: 0.0254, 4: 0.3048}

# Colours that gained an alpha, and the old alpha.
_LEGACY_ALPHA = (
    ("preview_color", "preview_alpha", 0.33),
    ("result_color", "result_alpha", 1.0),
)


def migrate_legacy(state: RetopPatchState) -> bool:
    """Convert settings saved by older versions.

    Writes ID properties directly, so no update callback runs.
    Returns whether anything changed.
    """
    keys = set(state.keys())
    changed = False

    if "length_unit" in keys:
        scale = _LEGACY_UNIT_SCALE.get(int(state["length_unit"]), 1.0)
        if scale != 1.0:
            for name in DISTANCE_PROPS:
                state[name] = float(getattr(state, name)) * scale
        del state["length_unit"]
        changed = True

    for color_name, alpha_name, default_alpha in _LEGACY_ALPHA:
        if color_name in keys and len(state[color_name]) == 3:
            rgb = [float(c) for c in state[color_name]]
            alpha = float(state[alpha_name]) if alpha_name in keys else default_alpha
            del state[color_name]
            state[color_name] = rgb + [alpha]
            changed = True
        if alpha_name in keys:
            del state[alpha_name]
            changed = True

    # The distance `result_offset` became `result_offset_factor`.
    # A distance has no factor without the model, so it is dropped.
    if "result_offset" in keys:
        del state["result_offset"]
        changed = True

    # The Picker and Keybinds tabs merged into Settings.
    if "ui_tab" in keys and int(state["ui_tab"]) in (1, 4):
        state["ui_tab"] = 5
        changed = True
    return changed


def migrate_all_scenes() -> None:
    """Run `migrate_legacy` on every scene. A timer and `load_post` call it."""
    for scene in getattr(bpy.data, "scenes", ()):
        state = getattr(scene, "plasticity_retop", None)
        if state is not None:
            migrate_legacy(state)
    return None


CLASSES = (RetopPatchState,)


def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.plasticity_retop = bpy.props.PointerProperty(type=RetopPatchState)
    # Registration cannot read `bpy.data`: migrate on the next tick.
    if not bpy.app.timers.is_registered(migrate_all_scenes):
        bpy.app.timers.register(migrate_all_scenes, first_interval=0.0)


# Teardown must survive a partial registration: it may be handed classes that
# never registered.
def _drop(cls) -> None:
    try:
        bpy.utils.unregister_class(cls)
    except Exception:
        pass


def unregister() -> None:
    if bpy.app.timers.is_registered(migrate_all_scenes):
        bpy.app.timers.unregister(migrate_all_scenes)
    # The property may never have been attached.
    if hasattr(bpy.types.Scene, "plasticity_retop"):
        del bpy.types.Scene.plasticity_retop
    for cls in reversed(CLASSES):
        _drop(cls)

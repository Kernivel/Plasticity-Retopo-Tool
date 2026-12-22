# Plasticity Retop — working notes

Blender addon: patch-based retopology for CAD meshes imported through the
[plasticity-blender-addon](https://github.com/nkallen/plasticity-blender-addon)
bridge. Inspired by the Maya/Blender "Retop Tool" (Patreon: MayaMatters); an
independent implementation.

This file records the rules the code relies on and why. Each rule names the
test that pins it. Keep entries short: the rule, the reason in a sentence, the
test. No measurements, no history.

## Commands

```bash
python scripts/run_tests.py          # headless test suite (needs Blender only)
python scripts/deploy.py             # copy into Blender's addons folder
python scripts/deploy.py --list      # show detected Blender config dirs

# retopologize every patch of the fixture and measure the result
blender tests/fixtures/TestCases.blend --background --factory-startup --python scripts/benchmark.py
blender tests/fixtures/TestCases.blend --background --factory-startup --python scripts/benchmark.py -- --resolution HIGH --object Cylinder

# why a recovered boundary disagrees with the CAD face
blender YourFile.blend --background --factory-startup --python scripts/diagnose_edges.py
blender YourFile.blend --background --factory-startup --python scripts/diagnose_edges.py -- --object Body --face 1234

# regenerate the two documents derived from the fixture
blender tests/fixtures/TestCases.blend --background --factory-startup --python scripts/gen_results.py       # RESULTS.md
blender tests/fixtures/TestCases.blend --background --factory-startup --python scripts/gen_expectations.py  # the EXPECTED table

python scripts/build_zip.py          # dist/<name>-<version>.zip, what a release ships
python scripts/build_zip.py --check  # only verify the two version literals agree
```

**`--factory-startup` is mandatory on the five `blender` commands.** Without it
other addons load, and one of them saves the fixture over itself (a `.blend1`
appears). The fixture is frozen: `git status` after any run, `git checkout` it
back if it moved.

**`RESULTS.md` and the table in `tests/test_fixtures.py` are generated. Never
hand-edit them.** A re-export of the fixture renumbers every face id, so
regenerate and read the diff. Generator and side count per face should hold.

`tests/fixtures/TestCases.blend` is real bridge output, the one place the input
contract is tested rather than assumed. `tests/fixtures/README.md` says what
each shape covers. **Deviation is measured across face interiors, never at
vertices**: generators reproject vertices onto the surface, so a vertex figure
reads ~0 and proves nothing.

There may be no system Python on Windows. The scripts are stdlib-only, so
Blender's `<Blender>/<ver>/python/bin/python.exe` runs them, or a test file runs
directly: `blender --background --factory-startup --python tests/test_operators.py`.
Blender is found via `--blender`, `$BLENDER`, `PATH`, then usual install paths.
Plasticity is not needed: tests build synthetic meshes with the bridge's
properties.

### Deploying and versions

- **Bump `version.py` (`ADDON_VERSION`, `BUILD_ID`) on every change**, and
  `bl_info["version"]` in `__init__.py` with it. Blender parses `bl_info` as
  source, so nothing can derive one from the other. `build_zip.py --check`
  refuses to build when they disagree, and the release workflow checks the tag
  too.
- **Confirm the panel's version string changed after a deploy.** A deploy that
  never ran looks like a feature that does not work. `version.stale_load()`
  compares memory against `version.py` on disk and the panel shows the mismatch
  in red. Diagnose that before anything else.
- **Reload with the panel's Reload Addon Only**, not Blender's Reload Scripts,
  which half-fails when another addon errors.
- **A deploy turns Developer Mode on.** `deploy.py` writes a `.deployed` stamp;
  `prefs.seed_developer_mode` turns the preference on when the stamp differs
  from `dev_seed_stamp`. `developer_mode()` reads the preference, never the
  marker, so it can still be switched off. The name `.deployed` is spelled in
  two files (`scripts/` is not deployed); `tests/test_deploy_marker.py` compares
  them. It is in `SKIP_DIRS`, so no zip carries it. The first deploy needs a
  restart or re-enable before the button shows.
- **The reload button and the stale-load warning are behind
  `prefs.developer_mode`, off by default.** They mean nothing to a release
  install. `developer_mode()` reads through `keymap.preferences()`, which is
  None headless, so nothing in tests depends on it.
- **A release is a zip built by `scripts/build_zip.py`**: one top-level folder
  named after the package. It imports `deploy.py`'s exclude list instead of
  restating it. `.github/workflows/release.yml` builds it on a `v*` tag.

## Writing the docs (`docs/`)

**Read `DOCS_STYLE.md` before writing or editing a page.** It holds Hugo's
writing style, with before/after examples. It wins over the list below.

MkDocs, `readthedocs` theme. `.github/workflows/docs.yml` publishes on a push
to `main` touching `docs/`, `mkdocs.yml` or `requirements-docs.txt`. A new page
must be added to `nav` in `mkdocs.yml`. Check before pushing:

```bash
<Blender>/<ver>/python/bin/python.exe -m pip install -r requirements-docs.txt
<Blender>/<ver>/python/bin/python.exe -m mkdocs build --strict
```

- **Short paragraphs**, three or four lines, one idea each.
- **Lead with the point.** The first sentence says what is true.
- **Cut the clause after the dash.** If it matters, it is its own sentence.
- **Bullets are for parallel items**, not one sentence chopped up.
- **Not in this file's voice.** The docs say what the addon does, for a user.
  Measurements and rejected alternatives do not belong there.
- **Explain a thing once.** The `how-it-works` pages are a numbered pipeline:
  link to the step that owns a subject.
- **Diagrams are hand-written inline SVG** in `<figure class="diagram"
  markdown="0">`. Palette: blue and purple for the addon's geometry, green and
  orange for the two directions of a fill, red for a corner or B-rep vertex,
  grey for inert. Compute coordinates and open the page: a broken SVG renders
  as nothing and the build does not say so.
- **Plain MkDocs plus admonitions.** Tables, fenced code, `attr_list`,
  `def_list`, `md_in_html` work. Math, Mermaid, content tabs and collapsible
  blocks do not, and build cleanly anyway. Write formulas as inline code.

## Writing code comments and docstrings

Comments say what the code does and what must not be done to it. **The
reasoning belongs in this file.**

- **First line names the job.** Secondary duties go below.
- **Keep the rule, cut its derivation.** Say what to do instead.
- **One sentence, one fact.** Split on semicolons, ` -- ` and "so ...".
- **Point to the owner** instead of re-explaining it.
- **No history**: no "used to", no old behaviour, no fixture numbers.
- **Name identifiers exactly** (`PATCH_ID_ATTR`, `result_lift`). Name the UI
  for a user setting ("configurable in the UI").

## Input data contract

The bridge writes two custom properties on each imported mesh, and nothing
else (no edge data):

- `mesh["groups"]`: flat list of `[loop_start, loop_count]` pairs, polygon order
- `mesh["face_ids"]`: one Plasticity face id per group, same order

One Plasticity face is one **patch**. The bridge is only needed at import
time. It also applies Plasticity's per-loop normals as custom split normals.

**Edge identity is derived from `face_ids`.** Along a patch boundary, each
half-edge's opposite polygon names the neighbouring patch; where that changes
is a B-rep vertex. `patch_data.build_directed_owners` and
`boundary_neighbours_for_loop` recover it, and the topological corner test runs
on it.

**Two faces sharing a CAD edge may tessellate it differently** (T-junctions),
leaving segments with no paired half-edge. Unhandled, each becomes a phantom
B-rep vertex, a wrong side count and a wrong generator.
`patch_data.resolve_neighbours_by_geometry` fills them in, running only on the
segments exact pairing missed. `tests/test_tjunction.py`.

**Each face is tessellated separately, so borders are duplicated.** Topology
work goes through `patch_data.build_weld_map()` (KD-tree merge) first, or no
boundary half-edge finds its opposite. The weld is scoped to
`patch_data.weld_candidates`, the vertices on an edge with fewer than two
polygons. When no edge is shared at all, it returns None and the whole mesh is
welded. `tests/test_unwelded.py`, `tests/test_weld_scope.py`.

**The weld epsilon is `1e-5` absolute, in local units, capped at half of
`shortest_edge`.** Welding across a real edge destroys a triangle, leaves the
directed boundary unbalanced, and the walk returns an open chain read as a loop
(a chord across the face). Copies of a shared vertex sit at distance zero, so
the cap does not stop them merging. Far from the origin, float32 rounding
approaches the epsilon: suspect it first when a patch dices strangely there.

**`compute_boundary_loops` returns only closed loops**, walking a multimap so a
vertex with two outgoing boundary half-edges keeps both.
`tests/test_boundary_walk.py`.

## Architecture

| Module | Role |
|---|---|
| `constants.py` | generator names and sets; imports nothing |
| `patch_data.py` | mesh → patches, weld map, boundary loops, and the per-mesh cache (`analyse`) |
| `sides.py` | corner detection and ranking, loop → sides |
| `geometry.py` | Coons grids, arc-length resampling, BVH, reprojection, relaxation and `cell_quality` |
| `generators/` | one generator per patch type; `find_generator(n_sides)` picks the first match |
| `bridge.py` | detects the Plasticity bridge and draws its panel; registers nothing |
| `cad_display.py` | B-rep edges/vertices, surface flow, debug labels; all cached for the overlay |
| `patchprep.py` | one face → `PreparedPatch`: corners, sides, planarity |
| `sidematch.py` | side references, matching, pins, span collisions, substitution |
| `mesh_build.py` | preview object, commit into `<Source>_Retop`, span registry, tracking, appearance, shading |
| `keymap.py` | keybind declarations and live-item lookup; a leaf |
| `prefs.py` | addon preferences: Blender's own keymap rows |
| `tweak.py` | the Edit Mode round trip |
| `relink.py` | renaming results after their source when a Refresh renames or recreates it |
| `transfer.py` | copying a retopology onto an object of the same shape |
| `operators.py` | the session modal and every operator |
| `overlay.py` | draw handlers: hints, dots, side highlight, CAD lines |
| `state.py` | scene properties; span props regenerate on update |
| `ui.py` | the N-panel |

`patchprep`, `sidematch` and `keymap` are **leaves**: they never import
`operators`, so `overlay` can read them. Anything needing a session or preview
stays in `operators`.

Generator order matters: Wedge (2), Triangle (3), Quad (4), then N-Side (5+).
`generators/ring.py` is outside that list (chosen by two boundary loops), and
so is `generators/ngon.py` (a mode, `state.ngon_mode`).

## Invariants — don't regress these

### Parsing and caching

- **Nothing derived from a mesh is recomputed per hover.**
  `patch_data.analyse` is the single entry point and returns one consistent
  `MeshPatches`. Invalidation is by content: `mesh_fingerprint` CRCs vertex
  coordinates, counts, `face_ids`, `groups` and the composite properties.
  `geometry_fingerprint` is the same without composites. `mesh_build` and
  `cad_display` caches key on the same fingerprints.
- **Read-only callers reuse a recent fingerprint** inside
  `patch_data.fast_fingerprints()`: draw handlers, the panel, the pickers,
  the session timer. Reused while counts match, no depsgraph update named the
  mesh (`_on_depsgraph_update` → `touch`: Edit Mode, bridge refresh), no
  undo/redo/load (`touch_all`), and younger than `FINGERPRINT_TTL`. Never
  around code that writes a mesh; outside it every call is exact. Only the
  coordinate CRC is reused: ids, groups and composites are always read (a
  Refresh can rename faces without moving a vertex).
- **Hover generation stays cheap**: `match_side_to_points` skips pool points
  outside the side's box (and rivals by `_box_distance`) before walking a
  polyline; `patchprep.reprojection_bvh` is cached per (mesh, face id).
  `tests/test_fingerprint_reuse.py`.
- **Draw handlers move points as numpy arrays** (`overlay._to_world`), never
  `matrix @ point` per point. Hover properties are written only on change
  (`operators._set_if_changed`): each write redraws the whole window.
- **Cached tables are shared and read-only.** `generators.base.resolve_side_points`
  copies every point it takes from `positions`, because
  `resample_polyline_by_arclength` returns its input objects when the count
  already matches.
- **A patch can have several boundary loops in random order.** Anything
  reducing to one loop goes through `patch_data.sort_loops_outer_first`.
  `boundary_neighbours` is parallel to the loops: reorder both together.
- **`polygon_face_ids` walks group ranges positionally** and is silently wrong
  once anything re-topologizes the mesh. `patch_data.group_report` detects it;
  `ui._draw_group_integrity` shows it to everyone. A non-triangulated export is
  reported, never a fault. `tests/test_patch_debug.py`.

### Composite patches (several CAD surfaces)

- **A composite is assembled at the parse.** Handing `build_patches` the union
  of several surfaces dissolves the borders between them by the same rule that
  removes triangulation edges. The remap applies to `face_id_of_poly` itself,
  so every reader downstream agrees without knowing ids can be sets.
- **Composite ids are negative**, at or below `COMPOSITE_ID_BASE` (-1000), and
  stored on the mesh (`COMPOSITE_PROP`, JSON). Surfaces are always raw face
  ids; adding one rebuilds the composite flat. A new id is allocated below
  every id a stored composite or result face still carries, including a
  re-edit's snapshot, so none is reissued.
- **Contiguity is checked at each click**, adding and dropping. A pinched or
  disconnected set reads as a band. An edit that cannot generate is put back
  by `apply_surface_edit` and refused.
- **Split is refused while the patch is committed or in a re-edit**
  (`is_patch_committed`).
- **A composite that stopped applying** (face ids renamed) comes back from
  `applicable_composites` as `dropped_composites`, and the panel says so.
- **The model's own edges are not the composite.** `cad_display` reads
  `analyse_surfaces` (no composite) for the whole mesh and `analyse` for one
  face id. The surface picker (`_raycast_patch_ray(surfaces=True)`) and the
  contiguity test read surfaces too.
- **A dissolved feature is draped, not flattened**: reprojection is scoped to
  the patch's polygons (`build_bvh_for_polygons`).
- **Detail surfaces are capped, not followed** (`D`,
  `state.surface_detail_mode`). `patchprep.reprojection_bvh` builds the BVH
  from the other polygons plus a planar cap per rim (`detail_caps`,
  `geometry.cap_triangles`). Leaving the hole uncapped folds the grid onto the
  rim. A detail loop wound against the kept surface is a hole in the detail
  region and is not capped; winding is read against the kept polygons'
  normals. Stored in `COMPOSITE_DETAILS_PROP`, read by `mesh_fingerprint`.
  `patch_is_planar` skips detail polygons. `tests/test_flatten_details.py`.
- `tests/test_patch_surfaces.py` pins the composite rules, each against the
  single-surface case too.

### Neighbours across T-junctions

- **The geometric fallback's tolerance is a share of the model extent**, not of
  the segment: shared borders differ only by float rounding, and a
  segment-scaled tolerance reaches sideways onto separate sheets. The index
  samples every segment at one uniform spacing so the query radius is
  constant. `tests/test_tjunction.py`, `tests/test_match_specificity.py`.

### Corners and sides

- **Two corner tests, per mode.** `detect_corners` (angle) misses gentle
  chamfers; `detect_topological_corners` (neighbour change) misses faces with
  one neighbour. `resolve_corners` arbitrates. `corner_method_spans` defaults
  to `ANGLE` (side count picks the generator, extra corners turn quads into
  N-Sides); `corner_method_ngon` defaults to `BOTH`. `TOPOLOGY` falls back to
  angle when it finds nothing. The rows are behind Developer Mode;
  `RETOP_OT_reset_corner_methods` restores defaults.
- **Too many corners are cut only at a cliff.** `sides.dominant_corners` ranks
  five or more candidates by bend and cuts where the ratio drops by
  `CORNER_CLIFF` (a triangle needs `CORNER_CLIFF_TO_TRIANGLE`). Four is tried
  first. Topological corners are exempt. A uniform boundary
  (`sides.corners_are_uniform`) is reported in `state.corner_warning`, never
  guessed. `tests/test_corners.py`.
- **One corner is topped up to four**, anchored on it
  (`sides.complete_corners`). `tests/test_corner_ranking.py`.
- **Corners are synthesised for single-loop patches only**
  (`resolve_corners(allow_synthesis=len(loops) == 1)`). Invented corners on a
  ring's loops shear the band. `tests/test_ring_chamfer.py`.
- **A cornerless boundary is read for its shape first.** `shape_corners`
  measures turn over a window (`SHAPE_WINDOW`), keeps local maxima separated by
  `SHAPE_SEPARATION`: two ends make a Wedge, three a Triangle, four a Quad.
  Only a uniform boundary (`SHAPE_CONTRAST`) falls back to four by arc length,
  and those corners are flagged **arbitrary**. `tests/test_strip.py`.

### Generators

- **The interior is relaxed after every generator; the boundary never moves.**
  `geometry.relax_interior_points` (`state.relax_iterations`, a cap) pins the
  generator's own `boundary_local_indices`. Every move must improve the worst
  cell it touches (`geometry.cell_quality`: sine of the smallest angle times
  shortest/longest edge, against a reference normal). Every pass reprojects,
  and a step whose projection is longer than the step is refused (it left the
  patch). It does nothing without a BVH. It only touches cells below
  `RELAX_QUALITY_TARGET` (0.5), which keeps it cheap enough for every hover.
  `tests/test_relax.py`.
- **A matched side lends its spacing across.**
  `geometry.resample_opposite_pair` keeps a side already at its count; the
  opposite one copies its arc-length shares, so rungs run straight.
  `coons_patch_grid` takes its parameters from the sides' shares
  (`_grid_params`). Quad, Wedge and Triangle. `tests/test_parallel_rungs.py`.
- **N-Side is one Coons sub-patch per side** around a centre, with spokes to
  each side's midpoint. Sides do not share one span: side `i` carries
  `s[i-1] + s[i+1]`. `nside.spoke_allocation` applies wanted counts in
  `_winning_matches` order and refuses what cannot fit.
  `operators.nside_allocation` feeds both generation and the span registry.
  Unmatched, every side carries an even count (`even_span`). Midpoints are not
  emitted on the boundary (no T-junctions). The centre comes from
  `nside.interior_point`: a triangulation centroid scored by distance to the
  boundary, never the mean of the points. `tests/test_nside_match.py`.
- **Two loops do not mean a band.** `ring.is_band` checks the gap spread
  (`BAND_GAP_SPREAD`) and perimeter ratio (`BAND_PERIMETER_RATIO`). A flat
  non-band goes to the n-gon fill (`generate_holed`) with a
  `state.generator_note`. A committed patch is never rerouted.
  `tests/test_band.py`.
- **A ring's two loops resample to the same count** via `ring.around_count`,
  floored at each loop's side count. The commit re-derives spans per loop with
  the same helper.
- **A band's rungs run straight across.** `ring.phase_align` picks where the
  free loop is sampled from (circular mean of offsets). Only on a cornerless,
  unmatched rim. A phased rim's corner id becomes `ring.NO_CORNER` in place,
  and the rim is reprojected. `tests/test_ring_straightness.py`.
- **A tube's rows follow its axis.** `ring.tube_axis` is a Hermite curve
  between the rim centres, leaving along each rim's normal, tangents scaled to
  the arc. `ring.tube_rows` sweeps each rim's offsets along it (rotation
  transported per sample), blends them, and reprojects. A blend of the rims
  alone keeps every row parallel to them. No axis when the centres coincide or
  a rim does not face the gap (`TUBE_AXIS_MIN_COS`): a flat annulus keeps the
  blend. `tests/test_ring_tube.py`.
- **A cornerless lead rim starts on a local axis plane**
  (`ring.axis_phase`, `span_settings["align_axis"]` from `state.ring_axis`:
  `OFF`, `AUTO`, `X`, `Y`, `Z`). The plane holds the loop centre, its normal
  and one in-plane axis; `AUTO` takes the one whose plane passes nearest the
  object origin, where a mirror sits. Its corner id becomes `ring.NO_CORNER`.
  The rim is not reprojected. Never on a locked or pinned rim.
- **The alignment always reports.** `result.axis_alignment` is
  (axis, reason, guide); `operators._report_ring_axis` writes
  `state.ring_axis_note` / `ring_axis_ok` and `overlay.ring_axis_guide` (a
  line in the axis colour). `R` then `X`/`Y`/`Z`/`A` is
  `RETOP_OT_ring_axis_prompt`, its own modal like the mirror's.
- **A matched rim leads the band.** `span_settings["locked_loops"]` (from
  `sidematch.applied_loops()`) names it; `around` comes from its point count
  and the free loop is phased onto it. Corners of the free loop are looked up
  through the map `align_rings` returns. `tests/test_ring_match.py`.
- **Band orientation follows the outer loop.** Quads are emitted reversed when
  `ring.loop_area_vector` says the outer row runs against its walk order.
  `benchmark.flipped_faces` measures it against the nearest source polygon;
  `tests/test_fixtures.py` asserts zero.
- **A ring's rims are keyed per loop** (`span_u@0`, `span_u@1`); every reader
  goes through `sidematch.span_base`.
- **A multi-side ring rim pins matched sides.** `sidematch.applied_side_counts`
  feeds `ring.allocate_segments(pinned=...)`; a pin set that cannot fit is
  dropped whole. With every side pinned, the pins must make the total exactly,
  or both rims would come out with different counts.
  `tests/test_ring_multiside_match.py`, `tests/test_ring_degenerate.py`.
- **N-gon mode**: one face following the boundary, for flat faces only
  (`operators.ngon_blocker`, `patch_is_planar`, `ngon_planar_tolerance`; it
  writes `ngon_available` / `ngon_unavailable_reason`). The boundary is
  selected by accumulated turn (`ngon.side_points`, `ngon_angle`), never
  resampled. A patch committed as an n-gon reopens as one.
- **Holes in an n-gon**: `k` holes give `k + 1` faces, each hole bridged by two
  edges into the face that contains it (`_containing_face`). Bridges are
  checked by `ngon._bridge_is_clear` (no crossing, midpoint inside); the old
  heuristic is tried first, the search is capped at `MAX_BRIDGE_CANDIDATES`.
  A span generator gets the outer loop alone
  (`patchprep.prepare_patch(keep_holes=...)`), so a flat face with holes is
  routed to the n-gon. `tests/test_multi_hole.py`.

### Welding, propagation, re-edit

- **Corners weld by identity** (`retop_source_vid`); other boundary points
  weld by proximity among boundary-flagged vertices at
  `boundary_weld_distance`. Never an unscoped `remove_doubles`.
- **Span propagation**: the span registry (JSON on the result object) keyed by
  corner-id pairs.
- **Re-editing removes the old faces on pick and can always put them back.**
  Faces carry `retop_patch_face_id`, patches their spans
  (`retop_patch_spans`). Picking a committed patch snapshots the result mesh
  and deletes its faces (`remove_patch_from_result`, `context='FACES'`). Every
  exit except commit goes through `restore_reedit_removal`; commit through
  `keep_reedit_removal`. A new face-id layer stamps `NO_PATCH` on existing
  faces.
- **Everything resolves through `<Source>_Retop`.** `relink.py` keeps those names
  right; `orphan_result_objects` reports a result whose source is away.

### Patch tracking

- **No face-id tag is trusted further than the geometry agrees.** Plasticity
  renames faces on a plain Refresh. `mesh_build.reconcile_patch_tracking` runs
  from `enter_session_object`, `set_active_patch` and the session's source
  watcher. It stores `source_signature` on the result object; when it moves,
  it re-reads every face (`adopt_untracked_faces(full=True)`), corner id and
  registry key (`remap_source_ids`) and composite (`reanchor_composites`).
  Otherwise it only checks untracked or unknown tags.
- **A renamed patch is translated whole.** Its faces vote together (centre ×2,
  corners pulled by `ADOPTION_PULL`); a strict majority names the new id. The
  settings table moves in one step (`_translate_patch_settings`). A known id is
  re-read when under `KNOWN_TAG_MIN_SHARE` of its faces sit on it.
- **Untracked faces**: `NO_PATCH`, and also 0 when the source has no face 0.
  Decided by the surface, else by the tag most edges share
  (`_adopt_from_neighbours`). Below a strict majority a face stays untracked;
  unclaimed faces are never deleted.
- **Corner ids are re-attached by position** (`SOURCE_ID_REMAP_RATIO`); a
  registry key naming no result vertex is dropped.
- **Copies made outside the addon are re-read per face.** An applied modifier
  or a duplicate copies `PATCH_ID_ATTR` and `retop_source_vid`. The result's
  counts (`result_signature`, `RESULT_SIGNATURE_PROP`) say when; then
  `adopt_untracked_faces(split=True)` re-reads every face with no sample on
  its own id, and `reattach_copied_source_ids` gives a copied corner the CAD
  corner it sits on. Per face, never per piece: a merged mirror welds copy and
  original. A re-read face takes no settings record. `retop.reread_patches`
  (Output tab) forces it. `tests/test_external_copies.py`.
- **A composite carries one anchor per surface** (`COMPOSITE_ANCHORS_PROP`).
  It is rewritten only when it comes back with as many surfaces as it had.
  Details survive only when anchors found the surfaces.
- `tests/test_reconcile.py`.

### Following renamed objects (`relink.py`)

The bridge renames objects on every Refresh: bodies sharing a Plasticity name
get their `.001` in arrival order, and "Only visible" deletes the hidden ones,
then recreates them. A name can end up on another object.

- **The Plasticity id is the link, the name follows it.** `SOURCE_KEY_PROP`
  (`filename:plasticity_id`) is stamped by `ensure_result_object` and by every
  pass. `relink_results` renames the results, so every reader keeps resolving
  by name.
- **Order of trust** (`_claims`): the stamp, the name when the geometry agrees
  (`FIT_ON`), the position alone (`FIT_ON` and `FIT_BOX`), the name when the
  geometry is only close (`FIT_LOOSE`). A result matching nothing is left alone.
- **A waiting result never sits on another object's name.** It is renamed with
  a `.001` suffix, keeps its stamp and is reported.
- **It runs from a timer** (`relink.schedule`), after a geometry update of an
  object with a `plasticity_id`, an undo, a load or a registration. It costs
  nothing while no name or id changed (`_seen`). It pushes no undo step: a push
  after an undo would discard the redo.
- **A rename is followed in the scene state** (`_follow_in_state`), the re-edit
  snapshot's target included. `_watch_source` compares ids, not names.
- **An empty result with no source is never renamed or deleted by a pass.** The
  panel says it is empty; `retop.remove_empty_results` deletes them on a click,
  never a mesh with a face.
- A composite is stored on the source mesh, so it is lost when the bridge
  deletes the object.
- `tests/test_relink.py`.

### Datablocks and undo

- **No ID created or freed outside an undo step**, or Ctrl+Z crashes. No ID
  creation from update callbacks, draw handlers or hovers. The preview object
  is created by `enter_session_object` and only has its geometry rewritten
  afterwards; `ensure_materials` runs at the same moment and every
  `refresh_*_appearance` is get-only. Every moment that creates or frees an ID
  or writes the result mesh calls `operators.push_undo`.
- **One undo step per committed patch, pushed by hand.** Commit, delete and
  discard carry `REGISTER` without `UNDO`. A discard that restored nothing
  pushes nothing. `tests/test_undo.py`.
- **The undo handler only writes scene properties.** `_on_undo_redo` sets
  `operators._undo_needs_reconcile`; the modal runs `_reconcile_after_undo` on
  its next event. Undoing past the session start ends the modal with
  `end_session(push=False)`.

### Registration and reload

- **Never `from __future__ import annotations`.** Blender properties are
  annotations. Annotate only methods inside registered classes. A hint-only
  import goes under `TYPE_CHECKING`; `sides`, `patch_data`, `cad_display`
  stay free of Blender imports. `tests/test_registration.py`.
- **A failed registration unwinds what took**, then re-raises.
  `__init__.register` walks `_MODULES`; teardown paths are tolerant.
  `tests/test_registration.py`.
- **Never unregister an operator class inside its own `execute()`**;
  `RETOP_OT_reload_addon` defers to a timer.
- **The reload never hand-lists submodules**; they come from `sys.modules`.
  Unregister happens before the modules reload. App handlers are removed by
  name. Settings survive because Blender keeps them as ID properties.
  `tests/test_reload.py`.
- **Registration must not read `context.scene`** (`_RestrictContext`);
  `_patch_hover_wanted` uses `getattr`.

### Modal and viewport

- **`context.region` / `region_data` are unreliable in a modal.** Use
  `operators.viewport_region()` and window coordinates.
- **The modal passes every event through outside the viewport**, including
  under the N-panel. `point_in_viewport` subtracts every region in
  `OVERLAY_REGION_TYPES` from the WINDOW region (Region Overlap).
  `PANEL_EVENTS`, `tests/test_raycast.py`.
- **The modal cursor is window-wide**: `_update_cursor` drops it outside the
  viewport, before the area check.
- **An orthographic ray starts just before the meshes**
  (`operators._ortho_ray_start`). Blender starts it at the far clip, and the
  look-through step scales with distance, so it would skip a thin surface.
- **Raycasting looks through obstacles**: the addon's own meshes, hidden
  objects, non-Plasticity meshes. The step past a hit scales with distance.
- **A generator error never ends the session.** `_generate_safely` turns a
  `ValueError` into a refused patch with a `state.generator_note`: a hover
  runs generation, and the modal stops on any exception.
  `tests/test_ring_degenerate.py`.
- **Hover hysteresis** keeps the current patch unless a new one is clearly in
  front (`_keeps_current_hover`, `pick_depth_tolerance`).
- **Session state lives in the scene, the modal does not.**
  `operators.session_is_running()` detects a stale session; the panel offers a
  reset.
- **Never `gpu.state.point_size_set`.** Dots are screen-space triangle fans
  (`_discs_around`), `DOT_SEGMENTS` a multiple of four. Bubbles use
  `GROUP_BUBBLE_SEGMENTS` and `_feathered_disc` (a zero-alpha rim through
  `SMOOTH_COLOR`). `tests/test_overlay.py`.
- **Draw handlers are only called by Blender**, so `tests/test_overlay.py`
  installs them and calls every callback in every phase.

### Appearance and shading

- **Creases are patch borders**: `apply_result_shading` marks sharp only
  between different `PATCH_ID_ATTR` values above `sharp_edge_angle`. Re-run
  after every commit and delete.
- **A hand-set sharp edge wins.** The decision goes into `retop_sharp_written`;
  a differing `sharp_edge` is the user's choice, kept in `retop_sharp_user`
  (1 on, 2 off). A missing `sharp_edge` layer means all cleared.
  `reset_sharp_overrides` forgets them. `tests/test_sharp_overrides.py`.
- **No per-object wireframe opacity**: `result_wire_opacity` writes every 3D
  viewport (`apply_wireframe_opacity`), and the panel says so.
  `result_show_wire` applies to in-session result meshes only.
- **`show_in_front` is a setting** (`result_see_through`, `V`). The preview
  follows it too. During `TWEAK` the result draws in front
  (`tweak_draw_in_front`); `enter_tweak` sets the flag directly, and
  `refresh_result_appearance` respects the phase. The Retopology overlay
  (`tweak_retopology_overlay`) replaces it where
  `mesh_build.retopology_overlay_supported()`.
- **Offsets are Displace modifiers, never baked.** One measure,
  `mesh_build.result_lift`, a share of the source's diagonal
  (`result_offset_factor` × `AUTO_OFFSET_RATIO`), never a distance, so a drag
  means the same on any model; the preview takes it times `PREVIEW_LIFT_RATIO`
  (`preview_lift`), strictly more so they never z-fight. The preview carries
  `PREVIEW_SOURCE_PROP`.
- **Result meshes mirror the Inbox hierarchy** under `Retop`
  (`source_collection_path`, `place_result_object`), from
  `ensure_result_object` only. `iter_result_objects` uses `all_objects`.
  `_child_collection` matches by base name. A manually filed result is never
  moved.
- **In `end_session` / `exit_session_object`, clear state first, then refresh
  appearance.**

## The N-panel (`ui.py`)

- **Tabs run most used first; Settings is last.** `state.ui_tab` keeps its
  enum numbers, since a file stores them. An unknown value draws Patch.
  `tests/test_panel.py` draws every tab through a stub that checks property,
  operator and icon names.
- **A setting shown in a contextual block is not repeated in a tab.** The
  hand-edit setup lives in the `TWEAK` session block only.
- **Colours are one palette** (`ui._draw_palette`), small swatches. Preview and
  result are RGBA: read the alpha as `[3]`, the colour as `[:3]`.
- **No square icon beside a label**: it reads as a checkbox. N-gon uses
  `ui.NGON_ICON`.
- **The version tops the panel in Developer Mode only.** The Settings tab
  always shows it.
- **Distances are `subtype='DISTANCE'`, in Blender units**, shown in the
  scene's units. `state.DISTANCE_PROPS` lists them. There is no unit setting.
- **Old files are migrated, never guessed.** `state.migrate_legacy` converts
  the removed `length_unit`, the separate alphas and the merged tabs. It writes
  ID properties directly, so no update callback runs. `load_post` and a
  register timer call it. `tests/test_operators.py`.

## Session model (`RETOP_OT_session`)

`OBJECT` → click a Plasticity object → `PATCH` → click a surface → `ADJUST` →
commit → `PATCH`. Esc steps back one phase; from `OBJECT` it ends the session.
Commit clearing `active_face_id` sends the modal back to `PATCH`. Clicking a
committed patch opens it as a re-edit (`state.editing_committed`).

- **The session starts in Object Mode only** (`RETOP_OT_session.poll`): the
  entry path creates datablocks.
- **Entering selects the resolved source** (`select_only`), so Blender's object
  commands apply to it. `resolve_session_object` maps `<X>_Retop` to `X`.
- **Leaving Object Mode drops to `OBJECT`** (`_leave_for_other_mode`), except
  when the mesh in Edit Mode is the one a re-edit took faces from.
- **The modal catches up with phase changes it did not make**
  (`session_phase != self._last_phase`), clearing the hover only for `PATCH`
  and `OBJECT`.
- **Requests from operators go through the modal.** `retop.back` clears
  `session_active`; `retop.quick_commit` sets `_quick_commit_requested`. Only
  the modal owns the timer, cursor, draw handlers and hover.
- **Right-click in `PATCH` commits the hovered patch as previewed**
  (`_quick_commit_hover`, through `_open_hover`). It refuses a committed patch.
  `commit_patch` polls on `active_face_id != -1`, so the two never collide on
  `RIGHTMOUSE`. `tests/test_quick_commit.py`.
- **A source change mid-session is caught up with.** `_watch_source` runs on
  the 0.1 s timer (a Refresh is clicked in the panel, no viewport event fires),
  compares `source_signature`, and on a change discards an open patch, drops
  the hover and re-runs `reconcile_patch_tracking`. `tests/test_quick_commit.py`.
- **Starting resolution.** `state.resolution` scales `default_spans` via
  `state.scale_default_spans`, with `RESOLUTION_TRIM` (0.75) on each power of
  two. Order: preset, then propagation, then the committed spans. Never below
  1. The n-gon's resolution is `ngon_angle` (Ctrl+wheel, multiplicative).
- **Tab is per phase**: U/V in `ADJUST` (swallowed and reported on single-span
  generators), hand-edit in `PATCH`, the selected object's retopology in
  `OBJECT`.

### Surfaces of one patch

- **`Shift`+click in `ADJUST` adds or drops a surface** (`retop.toggle_surface`,
  `edit_patch_surface`). Shift+click on a surface in the other mode switches it
  between detail and followed. In `PATCH` it is a plain pick.
- **Every edit is live, so every exit but commit puts it back.**
  `apply_surface_edit` regenerates through `_reopen_active_as`. The first edit
  records the composite properties in `state.surface_edit_origin`;
  `restore_reedit_removal` restores them, `keep_reedit_removal` drops the
  record. Split keeps the edit. `clear_preview` polls on the record too.
- **A surface not touching the patch brings the ones between**
  (`_bridge_to`, up to `MAX_BRIDGE_SURFACES`), in the same mode.
- **The click takes what the tint showed.** With Shift held, `plan_surface_edit`
  runs on every move and on the Shift press, into `state.surface_hover_*`;
  `retop.toggle_surface` applies the recorded plan. `DOUBLE_CLICK` counts as a
  press (`keymap.is_press`).
- **Tinted, not outlined**: cyan (`cad_display.patch_triangles`), lighter for
  the candidate, magenta for details, red for a refusal, depth-tested with
  `_towards_viewer`. Candidates are looked up with `surfaces=True`.
- **The preview may not cover the pick**: while `mesh_build.surface_pick_open`,
  it draws as `WIRE` and not in front (`refresh_preview_appearance`).
- **Deleting a composite dissolves it** (`dissolve_composite`).
- **`retop.back` polls `clear_preview` before calling it**, or the failing poll
  raises out of the modal.

### Deleting a patch

`X`, re-edit only (`RETOP_OT_delete_patch` polls on `editing_committed`):
`keep_reedit_removal` with nothing committed in its place.
`forget_patch_settings` clears the patch's record; the span registry is left
alone (it describes a neighbour's shared boundary). Shading is re-applied.
`tests/test_delete_patch.py`.

### Matching a neighbour

Sides are drawn throughout `ADJUST`. `match_mode` (`M`) is a preference.
Left click on a side toggles its match; on nothing it commits. The picker never
takes Esc. Hit-testing is in screen space (`nearest_side_to_cursor`).

- **A match copies vertices, not a count.** `mesh_build.committed_boundary_map`
  gathers committed vertices once per patch; `match_side_to_points` picks the
  ones along a side, requiring both endpoints covered.
- **Two reaches.** `side_match_tolerance` is float slack, used by automatic
  matching (`auto_match_neighbours`, on by default). `margin=True` adds
  `match_margin`, used only for pinned sides. Both are shares of
  `reference_length`, the patch's longest side. Merging duplicates always uses
  the strict tolerance (`merge`).
- **Partial cover is completed only when pinned**
  (`match_side_to_points(partial=True)`, `_complete_open_side`,
  `_complete_closed_side`): the neighbour's vertices where it reaches, its own
  spacing elsewhere. `MAX_MATCHED_SEGMENTS` is a backstop.
  `tests/test_partial_match.py`.
- **An n-gon also matches a row that runs past its corners**
  (`past_corners=True`, `SideReference.corner_points`), unasked: a ring's rim
  rarely has a vertex on the n-gon's corner. Only the two corners are added.
  If a vertex would have to be invented, it is refused. Not for grids, whose
  spans are shared. `tests/test_partial_match.py`.
- **Closed sides**: one endpoint, gaps measured as arc length, coverage judged
  by the largest gap against the others (`CLOSED_SIDE_GAP_RATIO`). The match is
  rotated to the nearest point and the side's corner id dropped
  (`_close_matched_ring`).
- **Arbitrary corners are re-cut onto the neighbour's points**
  (`sidematch._recut_arbitrary_loop`), only for loops flagged arbitrary and only
  with `auto_match_neighbours` on. Side count is kept; corner ids become
  `NO_SOURCE`. `tests/test_disc_match.py`.
- **A neighbour's second row is not the edge**: `rivals` drops candidates
  nearer another side, `_nearest_row` cuts at a gap.
- **A side matches only the faces it borders**: `patchprep.side_neighbours` ∩
  committed patches (`sidematch._match_pool`). `NO_PATCH` faces stay in every
  pool. No committed neighbour means an empty pool, with a reason.
  `tests/test_match_specificity.py`.
- **Exclude the patch being generated**: `build_side_references` takes the
  face id explicitly.
- **One count per span key.** `sidematch.span_key_for` names the span a side
  drives (per side for n-gon and N-Side, per loop for a ring). An n-gon uses
  the flat side index: the position in the loop makes a hole's first side
  collide with the outline's (`tests/test_multi_hole.py`).
  `_winning_matches` keeps a pin over an automatic match, then the denser one.
  Losers keep the CAD boundary; `state.match_conflicts` counts them. Equal
  counts are not a conflict: the loser gets `tied_points` (with `tied_key`)
  and `_with_ties` applies both.
- **An automatic match seeds a span; a pin decides it.** Spans resolve first,
  then `sidematch._honours` drops matches the span can no longer reproduce.
- **Clicking a matched side excludes it** (`PIN_EXCLUDED`); clicking again
  re-matches (`PIN_NEIGHBOUR`). A side with nothing committed across cannot be
  pinned (`adopt_side_reference`). `state.side_overrides` stores the kind,
  never the count, and is cleared per patch.
- **Colours**: green applied, red available but not applied (a future crack),
  grey nothing to match. A hover brightens a side's own colour, never to green.
  `SideReference.applied` / `.available`, `overlay._side_appearance`,
  `sidematch.status_of` for the shared wording.
- **Substitution works for every generator unchanged**:
  `apply_side_matches` replaces the side's polyline, and
  `resample_polyline_by_arclength` keeps points whose count already matches.
  The commit re-runs it before registering.
- `sidematch._active_sides` is rebuilt every generation and empty after a
  reload; the overlay copes.
- `tests/test_match_neighbour.py`.

### Cracks

`mesh_build.crack_edges` reports a CAD edge with a committed patch on both
sides that the result leaves open. Only edges the CAD model says are shared
(`cad_display.shared_edges`). Each open edge is assigned to the one border it
lies along (`_border_along`, probing quarter points, never ends); a border is
cracked when both rows cover `CRACK_COVERAGE`. The CAD edge is drawn dashed.
`tests/test_cracks.py`.

### Recent patches

The last `RECENT_PATCHES` (5) commits are remembered in `state.recent_patches`
(JSON: generator, size, spans) by `remember_recent_patch`. A new patch of the
same generator within `RECENT_SIZE_TOLERANCE` of one starts with its spans
(`recall_recent_spans`, via `_with_recent_spans`). Quad, Triangle and N-Side.

- **Compared on size, never on ids**: a quad on its two mean sides (U, V),
  tried turned a quarter too (U and V swapped); other generators on their
  sorted side lengths. Lengths are in world units, so it works across objects.
- **Order**: resolution, then a recent patch, then propagation, then the
  committed spans, then matches. A committed patch is never overridden.
- **The side lengths of the last generation** are kept in
  `operators._last_side_lengths` for the commit to record.
- `state.reuse_recent_patches` (Neighbour Matching section) turns it off;
  `state.recent_note` tells the panel which entry applied.
- `tests/test_recent_patches.py`.

### Copying density

`Ctrl`+click a committed patch in `ADJUST` copies its spans, only between
patches of the same generator (`copy_spans_from`,
`register_patch_settings` records the generator). Between Quads, clicking again
swaps U and V (`copy_source_face_id`, `copy_source_swapped`, cleared per
patch). The hover outline (`state.copy_hover_face_id`, amber, dimmed when
refused) and `mesh_build.copy_source_status` say what the click would do.
The click reads `overlay.cursor_window`. A modified click is dispatched before
the commit fallback. `tests/test_copy_density.py`.

### Grouping sides

`Ctrl`+click a side opens the corner editor; each side carries a numbered
bubble. Click steps the number, `Ctrl`+click steps back, wrapping at the loop's
side count.

- **Free numbering, reported faults.** `sidematch.group_problems` reports a
  number in two places or a loop with one group. A gap is fine. The offending
  bubbles ring red; `state.group_warning` (`refresh_group_warning`) feeds the
  panel and overlay. Sides are coloured by group number.
- `sidematch.group_numbers` fills defaults per loop; only changes are stored
  (`state.side_groups`). **Default by neighbour first**
  (`_neighbour_numbers`): a loop of more than four sides, every one with a
  neighbour, whose surfaces make 3 or 4 runs gets one group per surface.
  Otherwise one group per side, junction pieces joined. Bubble and hit test share `sidematch.side_midpoint`.
- **The group count picks the generator** (`_side_groups_for`, single-loop
  span patches only).
- **The corner inside a group stays a vertex**:
  `patchprep.allocate_group_segments` splits the span by arc length, at least
  one each; the group's span is floored at its sub-side count.
- **A match inside a group is a pin on the allocation** (`SideReference.grouped`,
  key `sub:{index}`, never `side:`, which an N-Side uses per group position); the span is floored at `sum(pins) + free`, and a pin set
  that cannot fit is dropped whole. The allocation runs once
  (`_group_pins`, `group_counts`).
- **The commit reads the same grouping** and registers one pair per group. The
  grouping is saved in the patch record and restored by `set_active_patch`.
- **N-gon side counts**: Ctrl+wheel over a side sets a count on its run
  (`nudge_ngon_side`, `sidematch.ngon_runs`), stored in
  `state.ngon_group_counts` keyed by side indices (`ngon_group_key`).
  `ngon_forced_segments` feeds generation and `register_spans_for`.
  `load_patch_choices` restores both. `tests/test_ngon_side_counts.py`.
- **An N-Side with groups**: the spoke allocation runs first, per group
  position (`SideReference.group`), and sets each group's total.
- **Bubbles without the editor** (`state.show_groups`, on by default): the
  bubbles show in ADJUST and a click on one steps it (`_modal_bubbles`, which
  takes the event only over a bubble). `toggle_corner` polls on the editor
  or on `show_groups` in ADJUST.
- **Every step regenerates the preview** (`toggle_corner`), editor open or
  not. Enter and Esc still close the editor as before.
- **Flow arrows** (`state.show_flow`): on a quad, one two-headed arrow
  between each pair of opposite sides, labelled with the span they share as
  built. `operators._flow_paths` builds them once per generation from the
  **CAD sides** (copied before any match), never the retopo: the middle
  lines of a 32x32 Coons grid, snapped to the surface and smoothed
  (`_on_surface`). The bodies draw in POST_VIEW like the CAD edges
  (`_draw_flow_lines`); heads and labels in POST_PIXEL.
- `tests/test_corner_edit.py`.

### Junctions inside a side

Two Plasticity edges meeting mid-side (a T on the border) leave a B-rep vertex
the angle test cannot see. The neighbours have a real corner there, so an even
resample missed it and the weld split.

- `sides.split_at_junctions` cuts a side at each junction inside it, unless a
  piece would be under `JUNCTION_MIN_SHARE` (10%) of the side or
  `small_side_tolerance`. Single-loop span patches only, not on arbitrary
  (circle) corners: `_recut_arbitrary_loop` would discard the pieces.
- Each piece after a cut is `joined` (`PreparedPatch.loops_joined`).
  `sidematch.group_numbers` gives it the number of the side before, so the
  side count and the generator do not change. The grouping machinery keeps
  the junction a vertex, and each piece matches its one neighbour.
- `state.anchor_junctions` (panel, default on). `state.patch_junctions` (-1
  follow, 0/1) comes from the patch record (`"junctions"`): a record without
  the key predates the cut and stays off, so a hover shows what was built and
  its grouping indices still hold. `operators.junctions_on`.
- A pinned piece sets its group's density (`_pinned_group_total`): the group's
  span is seeded to the pins plus the free pieces at the matched points' real
  density (a neighbour's sliver at the junction is not counted). Otherwise the
  free piece takes what is left and pinches.
- `tests/test_junction_anchors.py`.

### Smoothing

`state.smooth_iterations` (**Smooth**, default 0) runs
`geometry.smooth_interior_points` after Relax. Relax only touches cells below
`RELAX_QUALITY_TARGET`, so it caps out on rows that lean or wave without being
badly shaped. Smooth moves every interior vertex, reprojected, boundary fixed;
a move that flips a cell or costs its worst cell more than
`SMOOTH_QUALITY_KEEP` is refused. Reparametrising the Coons grid per side
(column from bottom share to top share) was tried and made no difference.

## Keys (`keymap.py`, `prefs.py`)

Every key is a real `KeyMapItem` on a real operator. `keymap.py` declares;
Blender owns editing and saving. `prefs.py` draws the rows on the addon
preferences page (`RETOP_OT_open_keymap_prefs`).

- **`GLOBAL` actions are dispatched by Blender; `SESSION` actions by the
  modal** (`keymap.session_actions_for`), because the modal sits above every
  mode keymap (`X` is `object.delete`, `Tab` is `object.editmode_toggle`).
- **No key is spelled out in `_modal`.** `tests/test_keymap.py` greps for it.
- **The poll holds the phase logic.** Shared keys (three on `Tab`, two on
  `RIGHTMOUSE`) have exclusive polls; `_dispatch_bound` runs the first whose
  poll passes. A refused key in `_MUST_CONSUME` (`delete_patch`, `hand_edit`)
  is still consumed and reported.
- **No addon key is live outside a session.** `_global_keys_live` gates the
  `GLOBAL` polls; `keymap.global_keys_outside_session` (an addon preference)
  opts back in. Panel buttons are unaffected. `tests/test_keymap.py`.
- **Outside the keymap**: digits and Backspace (numeric entry) and the mirror's
  `Alt+X` then axis (a sequence). The left click's commit fallback stays in
  `_modal_match`.
- **`typed_span` lives on the scene**, because operators clear it.
- **The overlay reads live items** (`keymap.describe`), falling back to
  defaults headless. `items_for` drops freed wrappers. `commit` lists all its
  bindings.
- **The registry keys on the action id**, since two actions can share an
  operator (`retop.nudge_span` with `delta`).

## Copying a retopology (`transfer.py`)

`Ctrl+C` on an object remembers it (`state.clipboard_object`); `Ctrl+V` pastes
its retopology onto every selected Plasticity object. Both are `GLOBAL` with
`from_key`: outside a session `invoke` passes the key back to Blender's copy
buffer. Panel buttons in the Output tab. Refused in `ADJUST`.

- **The transform comes from the shape, never the object.** Copies share an
  origin and differ in their vertices. `transfer.register` takes the scale
  from the surface areas, tries every principal-axis frame turned by `TURNS`
  about each axis, and refines the best `REFINED` by a symmetric ICP
  (similarity, no reflection).
- **Every CAD surface gets the same share of samples.** By area, a small
  engraving (a screw's recess) is lost in the tessellation noise of the big
  faces and the turn about the axis comes out wrong.
- **Above `MAX_DEVIATION_RATIO` of the diagonal is refused**: a different
  screw still registers to about 1%.
- **Patches are renamed by an area vote** of moved source polygons
  (`_surface_map`). The source is reconciled first: its tags may be stale.
- **Vertices land on the target exactly.** A corner (`retop_source_vid`) takes
  the target vertex it maps to (`CORNER_REACH`), the rest are projected onto
  their patches, alternating between them on a border (`_snap`).
- **A paste replaces the target's faces with the same ids** and welds like a
  commit. Settings and span registry are carried over, renamed.
- `tests/test_transfer.py`.

## The bridge's panel (`bridge.py`)

The bridge's panel is drawn in a Retop tab so Refresh is at hand.

- **Delegated, never rebuilt**: `bridge.draw_bridge_panel` calls the bridge's
  `PlasticityPanel.draw` through `_PanelProxy`.
- **Never vendored**: it would register the same fixed classes and scene
  properties as the user's copy, and the protocol is negotiated with
  Plasticity itself.
- **The version is reported, never enforced** (`version_note`). Facet settings
  are not checked.
- **The draw cannot raise**: every read is `getattr` with a default, and an
  exception is returned as text. Detection matches `bl_info["name"] ==
  "Plasticity"` and a `plasticity_client` attribute, memoised with a short TTL.
  `tests/test_bridge.py`.

## Symmetry (`mesh_build`, `RETOP_OT_mirror`)

`Alt+X` then `X`/`Y`/`Z`. The axis prompt draws a gizmo under the cursor with
its own handler (`overlay.enable_mirror_gizmo`); every exit goes through
`RETOP_OT_mirror._finish`, and `overlay.disable()` drops it too.

- **A Mirror modifier, never baked**: all bookkeeping reads the base mesh, and
  baked copies would share patch ids.
- **The plane is the source object** (`mod.mirror_object = source_obj`).
- **Axes live on the modifier** (`mirror_axes`); only `mirror_clip` and
  `mirror_merge_distance` are scene settings.
- **Applying stamps `NO_PATCH` on the copies** (`bake_mirror`), told apart by
  face centre; adoption claims them later. Correct only for a symmetric part.
  `tests/test_mirror.py`.
- The session modal requires a bare `X` for delete; the armed prompt cancels on
  anything but an axis and ignores modifier releases.

## Hand-editing the result (`tweak.py`)

`Tab` from `PATCH` or `OBJECT` selects `<Source>_Retop` and enters Edit Mode
(phase `TWEAK`); `_modal_tweak` passes everything through but the closing
`Tab`.

- **Setup**: vertex snapping with `use_snap_self`, auto-merge at
  `tweak_merge_distance`, optional `FACE_NEAREST` (`tweak_snap_surface`). Read
  on entry.
- **`tweak_apply_setup` off skips the whole setup**: no snapshot, no tool
  settings, no In Front. Other addons that edit tool settings in Edit Mode
  then see the user's own values. The repair on return still runs.
- **Repair on return** (`mesh_build.repair_manual_edits`): faces through
  `adopt_untracked_faces`, stray source ids through `clear_stray_source_ids`
  (out of range, duplicate, or farther than `STRAY_SOURCE_ID_RATIO`).
- **Tool settings are restored on every exit** (`restore_tool_settings`, from a
  failed `enter_tweak`, `exit_tweak`, `end_session`). The snapshot is JSON on a
  scene property, keys read through `getattr`/`setattr`.
- **3D view settings ride the same exits.** `apply_view_settings` snapshots
  each 3D view of the screen by area index (`tweak_saved_view_settings`) and
  sets the Retopology overlay, its offset (`result_lift`) and backface culling
  (`tweak_backface_wire`). `restore_tool_settings` calls
  `restore_view_settings` first. No screen, no snapshot.
- **Never from `ADJUST`** (`can_tweak`): Edit Mode would discard the re-edit
  restore.
- **From `OBJECT`**, `_session_source` resolves the selection;
  `tweak_source_object` and `tweak_return_phase` survive the trip.
- **The trip closes however Edit Mode ends**: the `TWEAK` dispatch sits before
  the timer early-out and checks `context.mode`. The modal cursor is restored,
  not set. `tests/test_tweak.py`.

## Seeing the CAD structure (`cad_display.py`)

- **Plasticity edges are exact**: a B-rep edge is a run of boundary segments
  with one neighbour (`_edge_runs`); the lower face id emits a shared edge. A
  free boundary of an open sheet is one run.
- **Surface flow is derived**, not Plasticity's isoparms: the grid each face
  would get, at a low span. The panel says so.
- Everything is cached per `(product, face id)` on the fingerprint; each
  display is one `LINES` batch.
- **`cad_display_xray` is off by default.** Lines are nudged toward the viewer
  (`_towards_viewer`, `DEPTH_NUDGE`) to avoid stippling. B-rep vertex dots
  (`show_brep_vertices`, off by default) are screen-space and always on top.
- `E` toggles edges, `Ctrl+E` flow, in every phase. `tests/test_cad_display.py`.

### Patch debug display

`state.debug_patch_ids` writes each patch's face id and group range over its
surface; `RETOP_OT_print_patch_data` dumps the table. Behind Developer Mode.

- **Its draw handler is installed for the life of the addon**
  (`overlay.enable_patch_debug`) and survives `overlay.disable()`.
- **One patch at a time, the one under the cursor** (`debug_patch_scope`,
  default `HOVER`; `SELECTED` and `ALL` also exist). `RETOP_OT_patch_hover` is
  a pass-through modal writing `overlay.debug_hover`, a module global so the
  file is not marked modified. `operators.sync_patch_hover` starts it from the
  property update, `load_post` and `register` (deferred through a timer).
- **Works in Edit Mode**: `scene.ray_cast` hits the edited cage; labels reflect
  the mesh as of entering Edit Mode.
- `patch_labels` covers the whole mesh; `selected_face_ids` adds
  `_selection_fingerprint`. A label anchors on the polygon nearest the patch
  mean. Back-facing labels are culled (`debug_patch_cull`), except in `HOVER`.
- `tests/test_patch_debug.py`.

## Status

Implemented: Quad, Triangle, Wedge, N-Side, Ring, N-gon (with any number of
holes), interior relaxation, both corner tests, span propagation, per-patch
UVs, welding, shading with sharp patch borders, collection mirroring, re-edit
and delete, neighbour matching (automatic and pinned, partial, closed rims,
multi-side rings, several on one N-Side), crack report, copying density, side
grouping, composite patches with detail flattening, quick commit, source
watcher, CAD overlays, patch debug display, hand-edit round trip, symmetry,
real keymap items, the bridge panel, copying a retopology onto a look-alike.

Not yet: box-selecting surfaces; Ring corner matching and span propagation into
a ring (loops paired by arc length, so a very different hole distorts the
band); a span grid across a face with several holes; Quad Fill with loop cuts;
per-side N-Side spans in the panel and manual corner placement; quad families.

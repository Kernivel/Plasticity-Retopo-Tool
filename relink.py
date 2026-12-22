"""Keep every `<Source>_Retop` named after its source when the bridge renames
or recreates objects.

Each result is stamped with its source's Plasticity id, and `relink_results`
renames the results from it. See "Following renamed objects" in CLAUDE.md.
"""

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import mesh_build

# Vertices of a result measured against a candidate source.
FIT_SAMPLES = 200
# Median distance to the surface, as a share of the source's diagonal: a result
# lying on a source, and a result still plausibly made from the source it names.
FIT_ON = 0.002
FIT_LOOSE = 0.05
# Largest gap between the two bounding boxes, same unit, for a source found by
# position alone.
FIT_BOX = 0.1

# The names last seen, so an unchanged file costs nothing.
_seen: tuple | None = None


def _points(mesh: bpy.types.Mesh, used: np.ndarray | None = None) -> np.ndarray:
    """The finite coordinates of `mesh`, or of its `used` vertices."""
    co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    if used is not None:
        co = co[used]
    return co[np.isfinite(co).all(axis=1)]


def _moved(points: np.ndarray, matrix: Matrix) -> np.ndarray:
    m = np.array(matrix)
    return points @ m[:3, :3].T + m[:3, 3]


class _Fitter:
    """Measures results against sources, in world space. Built per pass."""

    def __init__(self) -> None:
        self._sources: dict[str, tuple] = {}
        self._results: dict[str, tuple] = {}

    def _source(self, obj: bpy.types.Object) -> tuple:
        if obj.name not in self._sources:
            points = _moved(_points(obj.data), obj.matrix_world)
            if len(points) == 0 or len(points) != len(obj.data.vertices):
                self._sources[obj.name] = (None, None, None, 0.0)
            else:
                lo, hi = points.min(0), points.max(0)
                self._sources[obj.name] = (points, lo, hi, float(np.linalg.norm(hi - lo)))
        return self._sources[obj.name]

    def _result(self, obj: bpy.types.Object) -> tuple:
        if obj.name not in self._results:
            # Only vertices a face uses: a stray one would stretch the box.
            used = np.zeros(len(obj.data.loops), dtype=np.int32)
            obj.data.loops.foreach_get("vertex_index", used)
            points = _moved(_points(obj.data, np.unique(used)), obj.matrix_world)
            boxes = []
            if len(points):
                boxes.append((points.min(0), points.max(0)))
                # With its modifiers: a mirrored half covers the whole part.
                corners = _moved(np.array([tuple(c) for c in obj.bound_box]), obj.matrix_world)
                boxes.append((corners.min(0), corners.max(0)))
            step = max(1, len(points) // FIT_SAMPLES)
            self._results[obj.name] = (points[::step], boxes)
        return self._results[obj.name]

    def box_gap(self, result: bpy.types.Object, source: bpy.types.Object) -> float:
        _p, lo, hi, diagonal = self._source(source)
        _points_, boxes = self._result(result)
        if diagonal <= 0.0 or not boxes:
            return float("inf")
        return min(max(np.abs(b_lo - lo).max(), np.abs(b_hi - hi).max())
                   for b_lo, b_hi in boxes) / diagonal

    def distance(self, result: bpy.types.Object, source: bpy.types.Object) -> float:
        points, _lo, _hi, diagonal = self._source(source)
        samples, _boxes = self._result(result)
        if diagonal <= 0.0 or len(samples) == 0:
            return float("inf")
        bvh = BVHTree.FromPolygons([Vector(p) for p in points],
                                   [tuple(p.vertices) for p in source.data.polygons])
        found = [bvh.find_nearest(Vector(p))[3] for p in samples]
        found = [d for d in found if d is not None]
        return float(np.median(found)) / diagonal if found else float("inf")


def _all_sources() -> list[bpy.types.Object]:
    return [o for o in bpy.data.objects
            if o.type == 'MESH' and mesh_build.source_key(o) and o.data.get("face_ids")]


def _claims(
    results: list[bpy.types.Object], sources: list[bpy.types.Object],
) -> tuple[dict[bpy.types.Object, bpy.types.Object], list[bpy.types.Object]]:
    """({result: its source}, results holding a name that is not theirs).

    In order: the stamp, the name when the geometry agrees, the position alone,
    then the name when the geometry is only close.
    """
    fitter = _Fitter()
    claims: dict[bpy.types.Object, bpy.types.Object] = {}
    taken: set[bpy.types.Object] = set()

    def claim(result: bpy.types.Object, source: bpy.types.Object) -> None:
        claims[result] = source
        taken.add(source)

    def named(result: bpy.types.Object) -> bpy.types.Object | None:
        source = mesh_build.source_object_for_result(result)
        return source if source in sources else None

    by_key: dict[str, list[bpy.types.Object]] = {}
    for source in sources:
        by_key.setdefault(mesh_build.source_key(source), []).append(source)
    full = [r for r in results if len(r.data.polygons)]

    stamped: dict[str, list[bpy.types.Object]] = {}
    for result in full:
        if result.get(mesh_build.SOURCE_KEY_PROP) in by_key:
            stamped.setdefault(result[mesh_build.SOURCE_KEY_PROP], []).append(result)
    for key, group in stamped.items():
        # A CAD object duplicated in Blender shares its key: the name decides.
        source = next((named(r) for r in group if named(r) in by_key[key]), by_key[key][0])
        if len(group) > 1:
            # A duplicated result copies the stamp: the one on the source keeps it.
            group.sort(key=lambda r: (fitter.distance(r, source) > FIT_ON,
                                      named(r) is not source))
        claim(group[0], source)

    left = [r for r in full if r not in claims]
    distances = {r: fitter.distance(r, named(r)) for r in left if named(r) is not None}
    for result, distance in distances.items():
        if distance <= FIT_ON and named(result) not in taken:
            claim(result, named(result))

    pairs = []
    for result in left:
        if result in claims:
            continue
        for source in sources:
            if source in taken:
                continue
            gap = fitter.box_gap(result, source)
            if gap <= FIT_BOX and fitter.distance(result, source) <= FIT_ON:
                pairs.append((gap, result.name, source.name, result, source))
    for _gap, _r, _s, result, source in sorted(pairs, key=lambda p: p[:3]):
        if result not in claims and source not in taken:
            claim(result, source)

    for result, distance in distances.items():
        if result not in claims and distance <= FIT_LOOSE and named(result) not in taken:
            claim(result, named(result))

    # An empty result only keeps a source nothing else wants.
    for result in results:
        if result in claims or result in full:
            continue
        own = by_key.get(result.get(mesh_build.SOURCE_KEY_PROP, ""), [])
        source = named(result) if named(result) in own or not own else own[0]
        if source is not None and source not in taken:
            claim(result, source)

    # Its source is away and another object now has that name.
    squatting = [r for r in results if r not in claims
                 and r.get(mesh_build.SOURCE_KEY_PROP) and named(r) is not None]
    return claims, squatting


def relink_results(context: bpy.types.Context, force: bool = False) -> list[tuple[str, str]]:
    """Rename every result after the source it belongs to, and stamp it.
    Return the (old name, new name) pairs.

    Does nothing while no name or Plasticity id changed, unless `force`.
    Creates and frees no datablock. A result whose source is away keeps its
    stamp and is linked again when the source comes back.
    """
    global _seen
    results = mesh_build.all_result_objects()
    if not results:
        return []

    def names() -> tuple:
        return (tuple((o.name, mesh_build.source_key(o)) for o in sources),
                tuple(o.name for o in results))

    sources = _all_sources()
    if not force and names() == _seen:
        return []

    claims, squatting = _claims(results, sources)
    wanted = {result: mesh_build.result_object_name_for(source)
              for result, source in claims.items()}
    for result, source in claims.items():
        mesh_build.stamp_source(result, source)

    moving = {r: name for r, name in wanted.items() if r.name != name}
    targets = set(moving.values())
    # Whoever holds a wanted name steps aside and gets a `.001` one.
    bumped = {r: r.name for r in results
              if r not in moving and (r in squatting or r.name in targets)}
    before = {r: r.name for r in (*moving, *bumped)}
    for index, result in enumerate(before):
        result.name = f"~retop_relink_{index}"
    for result, name in moving.items():
        result.name = name
    for result, name in bumped.items():
        # A free name is held so that the suffix is always added.
        result.name = name if name in bpy.data.objects else f"{name}.001"

    renamed = [(old, r.name) for r, old in before.items()]
    if renamed:
        _follow_in_state(context, {old: wanted[r] for r, old in before.items() if r in moving})
        mesh_build.invalidate_boundary_cache()
        mesh_build.invalidate_crack_cache()
        for old, new in renamed:
            print(f"[Plasticity Retop] Relinked '{old}' -> '{new}'")
    _seen = names()
    return renamed


def _follow_in_state(context: bpy.types.Context, moved: dict[str, str]) -> None:
    """Point the scene properties naming a source or a result at the new names."""
    state = context.scene.plasticity_retop
    suffix = mesh_build.RESULT_NAME_SUFFIX
    if state.reedit_result_object in moved:
        state.reedit_result_object = moved[state.reedit_result_object]
    for prop in ("session_object_name", "source_object_name",
                 "tweak_source_object", "clipboard_object"):
        new = moved.get(getattr(state, prop) + suffix)
        if new is not None:
            setattr(state, prop, new[:-len(suffix)])


def _run() -> None:
    context = bpy.context
    if getattr(context, "scene", None) is not None:
        relink_results(context)


def schedule() -> None:
    """Run a pass once the current event is over. Safe from a handler."""
    if not bpy.app.timers.is_registered(_run):
        bpy.app.timers.register(_run, first_interval=0.0)


def reset() -> None:
    """Forget the names seen: another file was loaded."""
    global _seen
    _seen = None


def cancel() -> None:
    if bpy.app.timers.is_registered(_run):
        bpy.app.timers.unregister(_run)

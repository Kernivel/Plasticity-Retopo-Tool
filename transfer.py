"""Copy one object's retopology onto another object of the same shape.

The two objects may sit anywhere, turned and scaled: the shape is registered
(`register`), never read from the transforms. See "Copying a retopology" in
CLAUDE.md.
"""

import bmesh
import bpy
import mathutils
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import geometry, mesh_build, patch_data

# Surface points sampled on each object, area-weighted.
SAMPLES = 1200
# Coarse scoring uses this many of them.
COARSE_SAMPLES = 200
# Turns tried about each principal axis, for every axis sign.
TURNS = 24
# The best coarse candidates refined by ICP.
REFINED = 4
ICP_ITERATIONS = 30
# Mean deviation above this share of the target's diagonal is refused.
MAX_DEVIATION_RATIO = 0.005
# A copied corner is re-attached to a target vertex within this many mean
# deviations.
CORNER_REACH = 4.0
# Alternating projections for a vertex on two or more patches.
SNAP_ITERATIONS = 8


def _world_triangles(obj: bpy.types.Object) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(world vertex coordinates, triangle vertex indices, surface id per triangle)."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    co = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", co)
    matrix = np.array(obj.matrix_world)
    co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("vertices", tris)
    polys = np.empty(len(mesh.loop_triangles), dtype=np.int64)
    mesh.loop_triangles.foreach_get("polygon_index", polys)
    surface_of_poly = np.array(patch_data.analyse_surfaces(mesh).face_id_of_poly)
    return co, tris.reshape(-1, 3), surface_of_poly[polys]


def _surface_samples(
    co: np.ndarray, tris: np.ndarray, surfaces: np.ndarray, count: int,
    rng: np.random.Generator,
) -> tuple[np.ndarray, float]:
    """(`count` surface points, total area).

    Every CAD surface gets the same share of points, spread by area inside it:
    a small engraving weighs as much as the big faces around it.
    """
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2.0
    _ids, which = np.unique(surfaces, return_inverse=True)
    weight = area / np.maximum(np.bincount(which, weights=area)[which], 1e-30)
    pick = rng.choice(len(tris), count, p=weight / weight.sum())
    u, v = rng.random(count), rng.random(count)
    flip = u + v > 1.0
    u[flip], v[flip] = 1.0 - u[flip], 1.0 - v[flip]
    a, b, c = a[pick], b[pick], c[pick]
    return a + (b - a) * u[:, None] + (c - a) * v[:, None], float(area.sum())


def _nearest(bvh: BVHTree, points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(nearest surface points, distances) of `points` on `bvh`."""
    out = np.empty_like(points)
    dist = np.empty(len(points))
    for i, point in enumerate(points):
        hit, _normal, _index, d = bvh.find_nearest(mathutils.Vector(point))
        out[i] = hit
        dist[i] = d
    return out, dist


def _similarity(p: np.ndarray, q: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """(scale, rotation, translation) taking `p` onto `q` best (Umeyama). No reflection."""
    mp, mq = p.mean(0), q.mean(0)
    x, y = p - mp, q - mq
    u, d, vt = np.linalg.svd(y.T @ x / len(p))
    sign = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        sign[2, 2] = -1.0
    rotation = u @ sign @ vt
    scale = float(np.trace(np.diag(d) @ sign) / (x ** 2).sum(1).mean())
    return scale, rotation, mq - scale * rotation @ mp


def _principal_axes(points: np.ndarray) -> np.ndarray:
    _values, vectors = np.linalg.eigh(np.cov((points - points.mean(0)).T))
    return vectors


def register(
    source: bpy.types.Object, target: bpy.types.Object,
) -> tuple[mathutils.Matrix, float]:
    """(world matrix taking `source` onto `target`, mean deviation in world units).

    Scale from the surface areas, candidate rotations from the principal axes
    turned about each of them, the best few refined by a symmetric ICP.
    Deviation is measured between surfaces, both ways.
    """
    rng = np.random.default_rng(0)
    s_co, s_tris, s_surfaces = _world_triangles(source)
    t_co, t_tris, t_surfaces = _world_triangles(target)
    if len(s_tris) == 0 or len(t_tris) == 0:
        raise ValueError("an object has no faces")
    p, s_area = _surface_samples(s_co, s_tris, s_surfaces, SAMPLES, rng)
    q, t_area = _surface_samples(t_co, t_tris, t_surfaces, SAMPLES, rng)
    s_bvh = BVHTree.FromPolygons([mathutils.Vector(v) for v in s_co], s_tris.tolist())
    t_bvh = BVHTree.FromPolygons([mathutils.Vector(v) for v in t_co], t_tris.tolist())

    p_mean, q_mean = p.mean(0), q.mean(0)
    scale0 = float(np.sqrt(t_area / s_area))
    p_axes, q_axes = _principal_axes(p), _principal_axes(q)
    # The principal axes fix a rotation up to their signs, and only up to a turn
    # when two of them are alike (anything round): try every turn about each.
    candidates = []
    for sx in (1.0, -1.0):
        for sy in (1.0, -1.0):
            base = q_axes @ np.diag([sx, sy, sx * sy]) @ p_axes.T
            for axis in range(3):
                for k in range(TURNS):
                    turn = np.array(mathutils.Matrix.Rotation(
                        2.0 * np.pi * k / TURNS, 3, mathutils.Vector(q_axes[:, axis])))
                    candidates.append(turn @ base)

    coarse = p[rng.choice(len(p), min(COARSE_SAMPLES, len(p)), replace=False)]
    scored = []
    for rotation in candidates:
        moved = (coarse - p_mean) @ rotation.T * scale0 + q_mean
        scored.append((_nearest(t_bvh, moved)[1].mean(), len(scored)))
    scored.sort()

    best = None
    for _score, index in scored[:REFINED]:
        rotation = candidates[index]
        scale, translation = scale0, q_mean - scale0 * rotation @ p_mean
        for _ in range(ICP_ITERATIONS):
            on_target = _nearest(t_bvh, scale * p @ rotation.T + translation)[0]
            on_source = _nearest(s_bvh, (q - translation) @ rotation / scale)[0]
            scale, rotation, translation = _similarity(
                np.vstack([p, on_source]), np.vstack([on_target, q]))
        forward = _nearest(t_bvh, scale * p @ rotation.T + translation)[1].mean()
        backward = _nearest(s_bvh, (q - translation) @ rotation / scale)[1].mean() * scale
        deviation = max(forward, backward)
        if best is None or deviation < best[0]:
            best = (deviation, scale, rotation, translation)

    deviation, scale, rotation, translation = best
    matrix = mathutils.Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            matrix[i][j] = scale * rotation[i, j]
        matrix[i][3] = translation[i]
    return matrix, float(deviation)


def _surface_map(
    source: bpy.types.Object, target: bpy.types.Object, matrix: mathutils.Matrix,
) -> dict[int, int]:
    """Source surface id -> target surface id, by an area vote of moved polygons."""
    s_mesh, t_mesh = source.data, target.data
    s_ids = patch_data.analyse_surfaces(s_mesh).face_id_of_poly
    t_ids = patch_data.analyse_surfaces(t_mesh).face_id_of_poly
    bvh, tri_poly = geometry.build_bvh_with_polygon_map(t_mesh)
    to_target = target.matrix_world.inverted() @ matrix @ source.matrix_world

    votes: dict[int, dict[int, float]] = {}
    for poly in s_mesh.polygons:
        hit = bvh.find_nearest(to_target @ poly.center)
        if hit[2] is None:
            continue
        tally = votes.setdefault(s_ids[poly.index], {})
        winner = t_ids[tri_poly[hit[2]]]
        tally[winner] = tally.get(winner, 0.0) + poly.area
    mapping = {}
    for s_id, tally in votes.items():
        winner, weight = max(tally.items(), key=lambda item: item[1])
        if weight > 0.5 * sum(tally.values()):
            mapping[s_id] = winner
    return mapping


def _patch_bvhs(target: bpy.types.Object) -> dict[int, BVHTree]:
    """Target surface id -> BVH of its polygons, in the target's local space."""
    analysis = patch_data.analyse_surfaces(target.data)
    return {face_id: geometry.build_bvh_for_polygons(target.data, patch.poly_indices)
            for face_id, patch in analysis.patches.items()}


def _snap(point: mathutils.Vector, bvhs: list[BVHTree]) -> mathutils.Vector:
    """`point` on the surface, or on the edge or corner where `bvhs` meet."""
    for _ in range(SNAP_ITERATIONS if len(bvhs) > 1 else 1):
        for bvh in bvhs:
            hit = bvh.find_nearest(point)[0]
            if hit is not None:
                point = hit
    return point


def paste_retopology(
    context: bpy.types.Context, source: bpy.types.Object, target: bpy.types.Object,
) -> str:
    """Copy `source`'s retopology onto `target`. Return a report line.

    Raises ValueError when there is nothing to copy or the shapes differ.
    Pasted patches replace the target's faces carrying the same patch ids.
    Faces of a composite or untracked patch are re-read on the target.
    """
    s_result = bpy.data.objects.get(mesh_build.result_object_name_for(source))
    if s_result is None or len(s_result.data.polygons) == 0:
        raise ValueError(f"'{source.name}' has no retopology to copy")
    # Its tags may name faces a Refresh renamed since.
    mesh_build.reconcile_patch_tracking(context, source)

    matrix, deviation = register(source, target)
    diagonal = mesh_build.bbox_diagonal(target) * max(target.matrix_world.to_scale())
    if deviation > MAX_DEVIATION_RATIO * diagonal:
        raise ValueError(
            f"'{target.name}' does not have the shape of '{source.name}' "
            f"(mean deviation {deviation / diagonal:.1%} of its size)")

    surfaces = _surface_map(source, target, matrix)
    bvhs = _patch_bvhs(target)
    to_local = target.matrix_world.inverted()
    t_world = target.matrix_world

    s_mesh = s_result.data
    s_count = len(source.data.vertices)
    tags = mesh_build._patch_ids_of_faces(s_mesh) or [mesh_build.NO_PATCH] * len(s_mesh.polygons)
    tags = [surfaces.get(tag, mesh_build.NO_PATCH) for tag in tags]
    vids = [mesh_build.NO_SOURCE] * len(s_mesh.vertices)
    if s_mesh.attributes.get(mesh_build.SOURCE_VID_ATTR):
        s_mesh.attributes[mesh_build.SOURCE_VID_ATTR].data.foreach_get("value", vids)
    boundary = [0] * len(s_mesh.vertices)
    if s_mesh.attributes.get(mesh_build.BOUNDARY_ATTR):
        s_mesh.attributes[mesh_build.BOUNDARY_ATTR].data.foreach_get("value", boundary)

    patches_of_vertex: list[set[int]] = [set() for _ in s_mesh.vertices]
    for poly, tag in zip(s_mesh.polygons, tags):
        if tag in bvhs:
            for index in poly.vertices:
                patches_of_vertex[index].add(tag)

    # Corners land on the target vertex they map to.
    tree = KDTree(len(target.data.vertices))
    for vertex in target.data.vertices:
        tree.insert(t_world @ vertex.co, vertex.index)
    tree.balance()
    reach = max(CORNER_REACH * deviation, mesh_build.SOURCE_ID_REMAP_RATIO * diagonal)
    vid_map: dict[int, int] = {}
    s_to_world = matrix @ source.matrix_world
    for vid in set(vids):
        if 0 <= vid < s_count:
            co, index, distance = tree.find(s_to_world @ source.data.vertices[vid].co)
            if index is not None and distance <= reach and index not in vid_map.values():
                vid_map[vid] = index

    moved = matrix @ s_result.matrix_world
    positions = []
    new_vids = []
    for vertex, vid, patches in zip(s_mesh.vertices, vids, patches_of_vertex):
        if vid in vid_map:
            new_vids.append(vid_map[vid])
            positions.append(t_world @ target.data.vertices[vid_map[vid]].co)
            continue
        new_vids.append(mesh_build.NO_SOURCE)
        local = to_local @ (moved @ vertex.co)
        if patches:
            local = _snap(local, [bvhs[tag] for tag in sorted(patches)])
        positions.append(t_world @ local)

    t_result = mesh_build.ensure_result_object(context, target)
    _merge_into(context, t_result, s_mesh, positions, new_vids, boundary, tags)
    _copy_records(s_result, t_result, surfaces, vid_map)

    mesh_build.adopt_untracked_faces(target)
    t_result[mesh_build.SOURCE_SIGNATURE_PROP] = mesh_build.source_signature(target.data)
    t_result[mesh_build.RESULT_SIGNATURE_PROP] = mesh_build.result_signature(t_result.data)
    mesh_build.apply_result_shading(context, t_result)
    mesh_build.invalidate_boundary_cache()
    mesh_build.invalidate_crack_cache()
    pasted = len({tag for tag in tags if tag != mesh_build.NO_PATCH})
    return (f"'{source.name}' → '{target.name}': {pasted} patch(es), "
            f"deviation {deviation / diagonal:.2%}")


def _merge_into(
    context: bpy.types.Context,
    result: bpy.types.Object,
    s_mesh: bpy.types.Mesh,
    positions: list[mathutils.Vector],
    vids: list[int],
    boundary: list[int],
    tags: list[int],
) -> None:
    """Add the pasted faces to `result`, replacing faces with the same tags.

    Welds like `mesh_build.commit_preview_to_result`: corners by id, boundary
    vertices by proximity.
    """
    bm = bmesh.new()
    bm.from_mesh(result.data)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    vid_layer = (bm.verts.layers.int.get(mesh_build.SOURCE_VID_ATTR)
                 or bm.verts.layers.int.new(mesh_build.SOURCE_VID_ATTR))
    boundary_layer = (bm.verts.layers.int.get(mesh_build.BOUNDARY_ATTR)
                      or bm.verts.layers.int.new(mesh_build.BOUNDARY_ATTR))
    tag_layer = bm.faces.layers.int.get(mesh_build.PATCH_ID_ATTR)
    if tag_layer is None:
        tag_layer = bm.faces.layers.int.new(mesh_build.PATCH_ID_ATTR)
        for face in bm.faces:
            face[tag_layer] = mesh_build.NO_PATCH

    replaced = set(tags) - {mesh_build.NO_PATCH}
    stale = [face for face in bm.faces if face[tag_layer] in replaced]
    if stale:
        bmesh.ops.delete(bm, geom=stale, context='FACES')

    existing = {v[vid_layer]: v for v in bm.verts if v[vid_layer] != mesh_build.NO_SOURCE}
    new_verts = []
    for co, vid, edge in zip(positions, vids, boundary):
        if vid in existing:
            new_verts.append(existing[vid])
            continue
        vert = bm.verts.new(co)
        vert[vid_layer] = vid
        vert[boundary_layer] = edge
        if vid != mesh_build.NO_SOURCE:
            existing[vid] = vert
        new_verts.append(vert)

    s_uv = s_mesh.uv_layers.get("UVMap")
    for poly, tag in zip(s_mesh.polygons, tags):
        try:
            face = bm.faces.new([new_verts[i] for i in poly.vertices])
        except ValueError:
            continue  # the face already exists
        face[tag_layer] = tag
        if s_uv:
            for loop, index in zip(face.loops, poly.loop_indices):
                loop[uv_layer].uv = s_uv.data[index].uv

    edges = [v for v in bm.verts if v[boundary_layer] == 1]
    weld = context.scene.plasticity_retop.boundary_weld_distance
    if len(edges) > 1 and weld > 0.0:
        bmesh.ops.remove_doubles(bm, verts=edges, dist=weld)
    bm.to_mesh(result.data)
    result.data.update()
    bm.free()


def _copy_records(
    s_result: bpy.types.Object,
    t_result: bpy.types.Object,
    surfaces: dict[int, int],
    vid_map: dict[int, int],
) -> None:
    """Carry each patch's settings and the span registry over, renamed."""
    table = mesh_build.get_patch_settings_table(t_result)
    for key, record in mesh_build.get_patch_settings_table(s_result).items():
        if int(key) in surfaces:
            table[str(surfaces[int(key)])] = dict(record)
    mesh_build.save_patch_settings_table(t_result, table)

    registry = mesh_build.get_span_registry(t_result)
    for key, span in mesh_build.get_span_registry(s_result).items():
        a, _sep, b = key.partition("_")
        try:
            a, b = vid_map.get(int(a)), vid_map.get(int(b))
        except ValueError:
            continue
        if a is not None and b is not None:
            registry[mesh_build._span_key(a, b)] = span
    mesh_build.save_span_registry(t_result, registry)

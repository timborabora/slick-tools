"""The Clean button: only changes that never alter how an asset looks.

Every step is safe to repeat. Running Clean twice in a row changes nothing
the second time.
"""

import math

import bmesh
import bpy

from .rules import MERGE_DISTANCE

STRAIGHT_ANGLE = math.radians(0.1)
UV_TOLERANCE = 1e-5

STEPS = [
    # (key, label shown in the report)
    ("names", "Mesh renamed"),
    ("doubles", "Overlapping vertices merged"),
    ("collapsed", "Collapsed faces removed"),
    ("duplicates", "Faces lying on each other removed"),
    ("interior", "Interior faces removed"),
    ("hidden", "Hidden faces removed"),
    ("straight", "Extra vertices on straight edges removed"),
    ("loose", "Loose vertices and edges removed"),
    ("normals", "Faces turned to match their neighbours"),
]


class CleanReport:
    def __init__(self):
        self.counts = {key: 0 for key, _ in STEPS}
        self.tris_before = 0
        self.tris_after = 0
        self.faces_before = 0
        self.faces_after = 0
        self.verts_before = 0
        self.verts_after = 0
        self.seconds = 0.0
        self.meshes = 0
        self.skipped = []   # (object name, reason)

    @property
    def total(self):
        return sum(self.counts.values())

    def lines(self):
        labels = dict(STEPS)
        return [(labels[k], v) for k, v in self.counts.items() if v]


def _tris(mesh):
    mesh.calc_loop_triangles()
    return len(mesh.loop_triangles)


def clean_objects(context, objects):
    import time
    start = time.perf_counter()
    report = CleanReport()
    done = set()
    for obj in objects:
        if obj.type != "MESH":
            continue
        mesh = obj.data
        if mesh.library is not None or getattr(mesh, "override_library", None):
            report.skipped.append((obj.name, "linked from another file"))
            continue
        _rename(obj, report)
        if mesh.name in done:
            continue  # shared mesh: geometry is cleaned once
        done.add(mesh.name)
        report.meshes += 1
        report.tris_before += _tris(mesh)
        report.faces_before += len(mesh.polygons)
        report.verts_before += len(mesh.vertices)
        _clean_mesh(mesh, report)
        report.tris_after += _tris(mesh)
        report.faces_after += len(mesh.polygons)
        report.verts_after += len(mesh.vertices)
    report.seconds = time.perf_counter() - start
    return report


def _rename(obj, report):
    data = obj.data
    if data.name == obj.name:
        return
    if data.users > 1:
        report.skipped.append((obj.name, f"mesh “{data.name}” is shared, not renamed"))
        return
    data.rename(obj.name, mode="ALWAYS")
    report.counts["names"] += 1


def _clean_mesh(mesh, report):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        c = report.counts
        c["doubles"] += _merge_doubles(bm)
        c["collapsed"] += _remove_collapsed(bm)
        c["duplicates"] += _remove_stacked_faces(bm)
        c["interior"] += _remove_interior(bm)
        c["hidden"] += _remove_hidden(bm, mesh.materials)
        c["straight"] += _remove_straight_verts(bm)
        c["loose"] += _remove_loose(bm)
        c["normals"] += _fix_normals(bm)
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()


# --------------------------------------------------------------------------
# Steps
# --------------------------------------------------------------------------

def _merge_doubles(bm):
    before = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=MERGE_DISTANCE)
    return before - len(bm.verts)


def _remove_collapsed(bm):
    before = len(bm.faces)
    bad = [f for f in bm.faces if f.calc_area() < 1e-10]
    if not bad:
        return 0
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
    leftover = [f for f in bm.faces if f.is_valid and f.calc_area() < 1e-10]
    if leftover:
        bmesh.ops.delete(bm, geom=leftover, context="FACES_ONLY")
    return max(before - len(bm.faces), 0)


def _remove_stacked_faces(bm):
    """Faces built from exactly the same vertices.

    Same direction: a copy, one is removed.
    Opposite direction: two faces pressed together, like two boxes touching.
    Both are removed when the rest of the mesh closes over the gap, otherwise
    (a lone two-sided card) one of them is kept.
    """
    groups = {}
    for f in bm.faces:
        groups.setdefault(frozenset(v.index for v in f.verts), []).append(f)
    remove = set()
    for faces in groups.values():
        if len(faces) < 2:
            continue
        keep = faces[0]
        ref = [v.index for v in keep.verts]
        for other in faces[1:]:
            idx = [v.index for v in other.verts]
            if _same_winding(ref, idx):
                remove.add(other)
                continue
            supported = all(len(e.link_faces) > 2 for e in keep.edges)
            if supported:
                remove.add(keep)
                remove.add(other)
            else:
                remove.add(other)
    if remove:
        bmesh.ops.delete(bm, geom=list(remove), context="FACES_ONLY")
    return len(remove)


def _same_winding(a, b):
    if len(a) != len(b):
        return False
    start = b.index(a[0])
    return all(a[i] == b[(start + i) % len(b)] for i in range(len(a)))


def _remove_hidden(bm, materials):
    """Faces fully inside another closed, opaque part of the same mesh."""
    from . import hidden
    faces, _partly = hidden.find(bm, materials)
    if faces:
        bmesh.ops.delete(bm, geom=faces, context="FACES_ONLY")
    return len(faces)


def _remove_interior(bm):
    """Faces whose every edge is shared by more than two faces: walls inside the mesh."""
    interior = [f for f in bm.faces if all(len(e.link_faces) > 2 for e in f.edges)]
    if interior:
        bmesh.ops.delete(bm, geom=interior, context="FACES_ONLY")
    return len(interior)


def _remove_straight_verts(bm):
    """Vertices with exactly two edges that run in a straight line.

    Kept when the two edges differ in seam or sharp marks, or when removing
    the vertex would bend a UV map.
    """
    removed = 0
    uv_layers = list(bm.loops.layers.uv.values())
    candidates = [v for v in bm.verts if len(v.link_edges) == 2]
    for v in candidates:
        if not v.is_valid or not straight_vertex(v, uv_layers):
            continue
        e1 = v.link_edges[0]
        seam, smooth = e1.seam, e1.smooth
        merged = bmesh.utils.vert_collapse_edge(v, e1)
        if merged is not None and merged.is_valid:
            merged.seam, merged.smooth = seam, smooth
        removed += 1
    return removed


def straight_vertex(v, uv_layers):
    """True when the vertex only sits on a straight line and holds nothing."""
    if len(v.link_edges) != 2:
        return False
    e1, e2 = v.link_edges
    if e1.seam != e2.seam or e1.smooth != e2.smooth:
        return False
    if len(e1.link_faces) != len(e2.link_faces):
        return False
    a, b = e1.other_vert(v), e2.other_vert(v)
    if a is b:
        return False
    d1, d2 = v.co - a.co, b.co - v.co
    if d1.length < 1e-9 or d2.length < 1e-9 or d1.angle(d2, 0.0) > STRAIGHT_ANGLE:
        return False
    return _uv_straight(v, a, b, uv_layers)


def _uv_straight(v, a, b, uv_layers):
    if not uv_layers:
        return True
    total = (b.co - a.co).length
    if total < 1e-9:
        return False
    t = (v.co - a.co).length / total
    for loop in v.link_loops:
        neighbours = {loop.link_loop_prev.vert: loop.link_loop_prev,
                      loop.link_loop_next.vert: loop.link_loop_next}
        if a not in neighbours or b not in neighbours:
            return False
        for layer in uv_layers:
            ua, ub, uv = neighbours[a][layer].uv, neighbours[b][layer].uv, loop[layer].uv
            expected = ua.lerp(ub, t)
            if (uv - expected).length > UV_TOLERANCE:
                return False
    return True


def _remove_loose(bm):
    edges = [e for e in bm.edges if not e.link_faces]
    removed = len(edges)
    if edges:
        bmesh.ops.delete(bm, geom=edges, context="EDGES")
    verts = [v for v in bm.verts if not v.link_edges]
    removed += len(verts)
    if verts:
        bmesh.ops.delete(bm, geom=verts, context="VERTS")
    return removed


def _fix_normals(bm):
    """Make faces agree with their neighbours.

    Closed parts point outward. Open parts (cards, planes) keep the direction
    most of their faces already have, so a correct plane is never flipped.
    Parts that are already consistent are not touched at all.
    """
    bm.faces.ensure_lookup_table()
    flipped_total = 0
    seen = set()
    for start in bm.faces:
        if start.index in seen:
            continue
        island = _island(start)
        seen.update(f.index for f in island)
        if _consistent(island):
            continue
        before = {f: f.normal.copy() for f in island}
        bmesh.ops.recalc_face_normals(bm, faces=island)
        flipped = [f for f in island if f.normal.dot(before[f]) < 0]
        closed = all(len(e.link_faces) == 2 for f in island for e in f.edges)
        if not closed and len(flipped) > len(island) / 2:
            bmesh.ops.reverse_faces(bm, faces=island)
            flipped = [f for f in island if f.normal.dot(before[f]) < 0]
        flipped_total += len(flipped)
    return flipped_total


def _island(start):
    island, stack, seen = [], [start], {start}
    while stack:
        f = stack.pop()
        island.append(f)
        for e in f.edges:
            for g in e.link_faces:
                if g not in seen:
                    seen.add(g)
                    stack.append(g)
    return island


def _consistent(island):
    for f in island:
        for e in f.edges:
            if len(e.link_faces) != 2:
                continue
            g = e.link_faces[0] if e.link_faces[1] is f else e.link_faces[1]
            v1, v2 = e.verts
            # Neighbours agree when they walk the shared edge in opposite directions.
            if _walks(f, v1, v2) == _walks(g, v1, v2):
                return False
    return True


def _walks(face, a, b):
    for loop in face.loops:
        if loop.vert is a and loop.link_loop_next.vert is b:
            return True
    return False

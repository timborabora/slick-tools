"""Faces hidden inside another closed part of the same mesh.

A face counts as hidden only when every sample point on it lies strictly
inside a closed, opaque part, and nothing of that part cuts through it.
Faces that are only partly inside are reported, never removed: cutting them
would change the topology.
"""

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_ray_tri

SURFACE_GAP = 0.0001          # points closer than 0.1 mm to a surface count as touching
RAY_STEP = 0.00005            # step past each hit, so the same surface isn't counted twice
# Slightly skewed directions, so rays don't run exactly along edges of boxy meshes.
_DIRECTIONS = [Vector(d).normalized() for d in
               ((0.5773, 0.5774, 0.5775), (-0.6121, 0.3907, 0.6873), (0.2113, -0.8945, 0.3941))]


def find(bm, materials):
    """Return (hidden faces, partly hidden faces) of a bmesh."""
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    islands = _islands(bm)
    if len(islands) < 2:
        return [], []
    containers = [_Container(bm, isl, n) for n, isl in enumerate(islands)
                  if _closed(isl) and not _see_through(isl, materials)]
    if not containers:
        return [], []

    faces = list(bm.faces)
    island_of = np.empty(len(faces), dtype=np.int64)
    order = {f: i for i, f in enumerate(faces)}
    for n, island in enumerate(islands):
        for f in island:
            island_of[order[f]] = n
    co = np.array([tuple(v.co) for v in bm.verts]).reshape(-1, 3)
    flat, starts = [], []
    for f in faces:
        starts.append(len(flat))
        flat.extend(v.index for v in f.verts)
    flat = np.asarray(flat, dtype=np.int64)
    starts = np.asarray(starts, dtype=np.int64)
    face_lo = np.minimum.reduceat(co[flat], starts, axis=0)
    face_hi = np.maximum.reduceat(co[flat], starts, axis=0)

    state = {}
    for box in containers:
        overlap = ((face_hi >= box.lo) & (face_lo <= box.hi)).all(axis=1)
        overlap &= island_of != box.island_number
        for i in np.flatnonzero(overlap).tolist():
            if state.get(i) == "IN":
                continue
            result = box.contains_face(faces[i])
            if result == "IN":
                state[i] = "IN"
            elif result == "PART":
                state[i] = "PART"
    hidden = [faces[i] for i, s in sorted(state.items()) if s == "IN"]
    partly = [faces[i] for i, s in sorted(state.items()) if s == "PART"]
    return hidden, partly


def _islands(bm):
    seen, islands = set(), []
    for start in bm.faces:
        if start in seen:
            continue
        island, stack = [], [start]
        seen.add(start)
        while stack:
            f = stack.pop()
            island.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in seen:
                        seen.add(g)
                        stack.append(g)
        islands.append(island)
    return islands


def _closed(island):
    members = set(island)
    for f in island:
        for e in f.edges:
            if sum(1 for g in e.link_faces if g in members) != 2:
                return False
    return True


def _see_through(island, materials):
    slots = {f.material_index for f in island}
    for i in slots:
        mat = materials[i] if 0 <= i < len(materials) else None
        if mat is not None and _material_see_through(mat):
            return True
    return False


def _material_see_through(mat):
    if mat.diffuse_color[3] < 0.999:
        return True
    if getattr(mat, "surface_render_method", "") == "BLENDED":
        return True
    tree = mat.node_tree if mat.use_nodes else None
    if tree is None:
        return False
    for node in tree.nodes:
        if node.type in {"BSDF_TRANSPARENT", "BSDF_GLASS", "BSDF_REFRACTION"}:
            return True
        if node.type == "BSDF_PRINCIPLED":
            alpha = node.inputs.get("Alpha")
            if alpha is not None and (alpha.is_linked or alpha.default_value < 0.999):
                return True
            trans = node.inputs.get("Transmission Weight") or node.inputs.get("Transmission")
            if trans is not None and (trans.is_linked or trans.default_value > 0.001):
                return True
    return False


class _Container:
    def __init__(self, bm, island, number):
        self.island_number = number
        verts = sorted({v for f in island for v in f.verts}, key=lambda v: v.index)
        remap = {v.index: i for i, v in enumerate(verts)}
        coords = [v.co.copy() for v in verts]
        polys = [[remap[v.index] for v in f.verts] for f in island]
        self.bvh = BVHTree.FromPolygons(coords, polys, all_triangles=False, epsilon=0.0)
        co = np.array([tuple(c) for c in coords])
        self.lo, self.hi = co.min(axis=0), co.max(axis=0)
        edges = {tuple(sorted((remap[e.verts[0].index], remap[e.verts[1].index])))
                 for f in island for e in f.edges}
        self.edges = np.array(sorted(edges), dtype=np.int64)
        self.edge_lo = np.minimum(co[self.edges[:, 0]], co[self.edges[:, 1]])
        self.edge_hi = np.maximum(co[self.edges[:, 0]], co[self.edges[:, 1]])
        self.coords = coords

    def contains_face(self, face):
        pts = [v.co for v in face.verts]
        flo = np.array([min(p[i] for p in pts) for i in range(3)])
        fhi = np.array([max(p[i] for p in pts) for i in range(3)])
        samples = _samples(face)
        inside = [self._inside(p) for p in samples]
        if not any(inside):
            return "OUT"
        if not all(inside):
            return "PART"
        if self._edges_cross(face) or self._pierced(face, flo, fhi):
            return "PART"
        return "IN"

    def _inside(self, p):
        nearest = self.bvh.find_nearest(p)
        if nearest[0] is None or nearest[3] < SURFACE_GAP:
            return False
        # Majority vote: a ray grazing an edge can miscount, three rarely all do.
        return sum(self._hits(p, d) % 2 for d in _DIRECTIONS) >= 2

    def _hits(self, origin, direction):
        count, o = 0, origin.copy()
        for _ in range(512):
            loc, _n, _i, _d = self.bvh.ray_cast(o, direction)
            if loc is None:
                break
            count += 1
            o = loc + direction * RAY_STEP
        return count

    def _edges_cross(self, face):
        for e in face.edges:
            a, b = e.verts[0].co, e.verts[1].co
            seg = b - a
            length = seg.length
            if length < 1e-9:
                continue
            loc, _n, _i, dist = self.bvh.ray_cast(a, seg / length, length)
            if loc is not None:
                return True
        return False

    def _pierced(self, face, flo, fhi):
        """Does an edge of the container poke through the face?"""
        near = np.flatnonzero(((self.edge_hi >= flo - SURFACE_GAP)
                               & (self.edge_lo <= fhi + SURFACE_GAP)).all(axis=1))
        if not len(near):
            return False
        tris = [(face.verts[0].co, face.verts[i].co, face.verts[i + 1].co)
                for i in range(1, len(face.verts) - 1)]
        for i in near.tolist():
            a, b = self.coords[self.edges[i, 0]], self.coords[self.edges[i, 1]]
            seg = b - a
            length = seg.length
            if length < 1e-9:
                continue
            ray = seg / length
            for t in tris:
                hit = intersect_ray_tri(t[0], t[1], t[2], ray, a, True)
                if hit is None:
                    hit = intersect_ray_tri(t[0], t[2], t[1], ray, a, True)
                if hit is not None and (hit - a).length <= length:
                    return True
        return False


def _samples(face):
    verts = [v.co for v in face.verts]
    center = face.calc_center_median()
    pts = list(verts) + [center]
    n = len(verts)
    for i in range(n):
        a, b = verts[i], verts[(i + 1) % n]
        pts.append((a + b) * 0.5)
        pts.append((a + b + center) / 3.0)
    return pts

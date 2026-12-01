"""Every check Slick CLEAN runs, and how to fix it.

All mesh checks read the mesh data straight into NumPy arrays, so a check
over hundreds of thousands of faces stays well under a second.
"""

import re

import bmesh
import bpy
import numpy as np

ERROR, WARNING, INFO = "ERROR", "WARNING", "INFO"
SEVERITY_ORDER = {ERROR: 0, WARNING: 1, INFO: 2}

MERGE_DISTANCE = 0.0001      # 0.1 mm
COLLAPSED_AREA = 1e-10       # m²

_GEOMETRY = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
_TRANSFORMABLE = _GEOMETRY | {"ARMATURE"}


class Rule:
    def __init__(self, rule_id, label, category, severity, scan, domain=None,
                 fix=None, fix_label="", clean=False):
        self.id = rule_id
        self.label = label
        self.category = category
        self.severity = severity
        self.scan = scan            # (obj, MeshCache) -> (count, indices or None)
        self.domain = domain        # "VERT", "EDGE", "FACE" or None for object-level
        self.fix = fix              # (context, obj) -> error text or ""
        self.fix_label = fix_label
        self.clean = clean          # handled by the Clean button


# --------------------------------------------------------------------------
# Mesh data cache: each array is read once per mesh and check run
# --------------------------------------------------------------------------

class MeshCache:
    def __init__(self, mesh):
        self.mesh = mesh
        self._arrays = {}
        self._bm = None

    def array(self, coll_name, prop, comps, dtype):
        key = (coll_name, prop)
        if key not in self._arrays:
            coll = getattr(self.mesh, coll_name)
            arr = np.empty(len(coll) * comps, dtype=dtype)
            if len(coll):
                coll.foreach_get(prop, arr)
            self._arrays[key] = arr.reshape(-1, comps) if comps > 1 else arr
        return self._arrays[key]

    @property
    def loop_vert(self):
        return self.array("loops", "vertex_index", 1, np.int32)

    @property
    def loop_edge(self):
        return self.array("loops", "edge_index", 1, np.int32)

    @property
    def poly_start(self):
        return self.array("polygons", "loop_start", 1, np.int32)

    @property
    def poly_total(self):
        return self.array("polygons", "loop_total", 1, np.int32)

    @property
    def edge_verts(self):
        return self.array("edges", "vertices", 2, np.int32)

    def bm(self):
        if self._bm is None:
            self._bm = bmesh.new()
            self._bm.from_mesh(self.mesh)
            self._bm.verts.ensure_lookup_table()
        return self._bm

    def free(self):
        if self._bm is not None:
            self._bm.free()
            self._bm = None


NONE = (0, None)


def _hit(indices):
    indices = np.asarray(indices, dtype=np.int32)
    return (len(indices), indices) if len(indices) else NONE


def _mesh(obj):
    return obj.data if obj.type == "MESH" else None


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------

_SUFFIX = re.compile(r"\.\d{3,}$")
_JUNK = re.compile(
    r"^(cube|plane|sphere|uv ?sphere|ico ?sphere|cylinder|cone|torus|circle|grid|monkey|suzanne|"
    r"mesh|object|default|untitled|empty|geometry|node|"
    r"polysurface\d*|p(cube|plane|cylinder|sphere|cone|torus)\d*|box\d{3}|object\d{3})$",
    re.IGNORECASE)


def scan_data_name(obj, cache):
    if obj.type in _TRANSFORMABLE and obj.data is not None and obj.data.name != obj.name:
        return 1, None
    return NONE


def scan_suffix(obj, cache):
    return (1, None) if _SUFFIX.search(obj.name) else NONE


def fix_suffix(context, obj):
    base = _SUFFIX.sub("", obj.name)
    if base in bpy.data.objects:
        return f"“{base}” is already taken"
    obj.name = base
    return ""


def scan_junk(obj, cache):
    return (1, None) if _JUNK.match(_SUFFIX.sub("", obj.name)) else NONE


# --------------------------------------------------------------------------
# Transforms
# --------------------------------------------------------------------------

def _scale_state(obj):
    if obj.type not in _TRANSFORMABLE:
        return None
    s = obj.scale
    if any(v < 0 for v in s):
        return "NEGATIVE"
    if max(s) - min(s) > 1e-4:
        return "NONUNIFORM"
    if abs(s.x - 1.0) > 1e-4:
        return "UNAPPLIED"
    return None


def scan_negative_scale(obj, cache):
    return (1, None) if _scale_state(obj) == "NEGATIVE" else NONE


def scan_nonuniform_scale(obj, cache):
    return (1, None) if _scale_state(obj) == "NONUNIFORM" else NONE


def scan_unapplied_scale(obj, cache):
    return (1, None) if _scale_state(obj) == "UNAPPLIED" else NONE


def scan_rotation(obj, cache):
    if obj.type in _TRANSFORMABLE and obj.matrix_basis.to_quaternion().angle > 1e-5:
        return 1, None
    return NONE


def _apply(context, obj, scale=False, rotation=False):
    if obj.data is not None and obj.data.users > 1:
        return "Mesh is shared with other objects"
    view_layer = context.view_layer
    if obj not in set(view_layer.objects):
        return "Not in the current view layer"
    hidden = obj.hide_get(view_layer=view_layer)
    try:
        if hidden:
            obj.hide_set(False, view_layer=view_layer)
        with context.temp_override(selected_editable_objects=[obj], active_object=obj, object=obj):
            bpy.ops.object.transform_apply(location=False, rotation=rotation, scale=scale,
                                           properties=False)
        return ""
    except RuntimeError as exc:
        return str(exc).strip().splitlines()[-1]
    finally:
        if hidden:
            obj.hide_set(True, view_layer=view_layer)


def fix_scale(context, obj):
    return _apply(context, obj, scale=True)


def fix_rotation(context, obj):
    return _apply(context, obj, rotation=True)


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------

def scan_collapsed_faces(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.polygons):
        return NONE
    area = cache.array("polygons", "area", 1, np.float32)
    return _hit(np.flatnonzero(area < COLLAPSED_AREA))


def scan_doubles(obj, cache):
    me = _mesh(obj)
    if me is None or len(me.vertices) < 2:
        return NONE
    bm = cache.bm()
    found = bmesh.ops.find_doubles(bm, verts=bm.verts, dist=MERGE_DISTANCE)["targetmap"]
    return _hit(sorted(v.index for v in found))


def scan_loose_verts(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.vertices):
        return NONE
    used = np.zeros(len(me.vertices), dtype=bool)
    if len(me.edges):
        used[cache.edge_verts.ravel()] = True
    return _hit(np.flatnonzero(~used))


def scan_loose_edges(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.edges):
        return NONE
    faces_per_edge = np.bincount(cache.loop_edge, minlength=len(me.edges))
    return _hit(np.flatnonzero(faces_per_edge == 0))


def scan_non_manifold(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.polygons):
        return NONE
    faces_per_edge = np.bincount(cache.loop_edge, minlength=len(me.edges))
    return _hit(np.flatnonzero(faces_per_edge > 2))


def scan_ngons(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.polygons):
        return NONE
    return _hit(np.flatnonzero(cache.poly_total > 4))


def scan_inconsistent_normals(obj, cache):
    """Faces whose winding disagrees with a neighbour across a shared edge."""
    me = _mesh(obj)
    if me is None or len(me.polygons) < 2:
        return NONE
    start, total = cache.poly_start, cache.poly_total
    loop_vert, loop_edge = cache.loop_vert, cache.loop_edge
    n_loops = len(loop_vert)

    loop_poly = np.repeat(np.arange(len(start), dtype=np.int32), total)
    nxt = np.arange(1, n_loops + 1, dtype=np.int32)
    last = start + total - 1
    nxt[last] = start                          # wrap around inside each face
    loop_from = loop_vert
    loop_to = loop_vert[nxt]

    order = np.argsort(loop_edge, kind="stable")
    edges_sorted = loop_edge[order]
    counts = np.bincount(edges_sorted, minlength=len(me.edges))
    manifold = np.flatnonzero(counts == 2)
    if not len(manifold):
        return NONE
    first = np.searchsorted(edges_sorted, manifold)
    a, b = order[first], order[first + 1]
    # Consistent neighbours walk a shared edge in opposite directions.
    bad = (loop_from[a] == loop_from[b]) & (loop_to[a] == loop_to[b])
    if not bad.any():
        return NONE
    faces = np.unique(np.concatenate([loop_poly[a[bad]], loop_poly[b[bad]]]))
    return _hit(faces)


def _bmesh_fix(obj, operation):
    me = _mesh(obj)
    if me is None:
        return "Not a mesh"
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        operation(bm)
        bm.to_mesh(me)
        me.update()
    finally:
        bm.free()
    return ""


def fix_ngons(context, obj):
    return _bmesh_fix(obj, lambda bm: bmesh.ops.triangulate(
        bm, faces=[f for f in bm.faces if len(f.verts) > 4],
        quad_method="BEAUTY", ngon_method="BEAUTY"))


# --------------------------------------------------------------------------
# UVs and materials
# --------------------------------------------------------------------------

def scan_missing_uv(obj, cache):
    me = _mesh(obj)
    if me is not None and len(me.polygons) and not len(me.uv_layers):
        return 1, None
    return NONE


def _used_slots(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.polygons):
        return set()
    return set(np.unique(cache.array("polygons", "material_index", 1, np.int32)).tolist())


def scan_no_material(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.polygons):
        return NONE
    if not any(slot.material for slot in obj.material_slots):
        return 1, None
    return NONE


def scan_empty_slots(obj, cache):
    if _mesh(obj) is None or not any(slot.material for slot in obj.material_slots):
        return NONE  # "No material" covers objects without any material
    empty = [i for i, slot in enumerate(obj.material_slots) if slot.material is None]
    return (len(empty), None) if empty else NONE


def fix_empty_slots(context, obj):
    used = _used_slots(obj, MeshCache(obj.data))
    skipped = 0
    for i in reversed(range(len(obj.material_slots))):
        if obj.material_slots[i].material is not None:
            continue
        if i in used:
            skipped += 1
            continue
        _remove_slot(context, obj, i)
    return f"{skipped} empty slot(s) still have faces assigned" if skipped else ""


def scan_unused_slots(obj, cache):
    if _mesh(obj) is None or len(obj.material_slots) < 2:
        return NONE
    used = _used_slots(obj, cache)
    unused = [i for i, slot in enumerate(obj.material_slots)
              if slot.material is not None and i not in used]
    return (len(unused), None) if unused else NONE


def fix_unused_slots(context, obj):
    used = _used_slots(obj, MeshCache(obj.data))
    for i in reversed(range(len(obj.material_slots))):
        if obj.material_slots[i].material is not None and i not in used:
            _remove_slot(context, obj, i)
    return ""


def _remove_slot(context, obj, index):
    obj.active_material_index = index
    with context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.material_slot_remove()


# --------------------------------------------------------------------------
# Things only the Clean button removes
# --------------------------------------------------------------------------

def _faces_per_loop(cache, n_edges):
    faces_per_edge = np.bincount(cache.loop_edge, minlength=n_edges)
    return faces_per_edge[cache.loop_edge]


def scan_interior(obj, cache):
    me = _mesh(obj)
    if me is None or not len(me.polygons):
        return NONE
    per_loop = _faces_per_loop(cache, len(me.edges))
    lowest = np.minimum.reduceat(per_loop, cache.poly_start)
    return _hit(np.flatnonzero(lowest > 2))


def scan_stacked(obj, cache):
    """Faces built from exactly the same vertices as another face."""
    me = _mesh(obj)
    if me is None or len(me.polygons) < 2:
        return NONE
    lv = cache.loop_vert.astype(np.int64)
    start = cache.poly_start
    keys = np.stack([cache.poly_total.astype(np.int64),
                     np.add.reduceat(lv, start),
                     np.add.reduceat(lv * lv, start),
                     np.minimum.reduceat(lv, start),
                     np.maximum.reduceat(lv, start)], axis=1)
    _u, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    candidates = np.flatnonzero(counts[inverse.ravel()] > 1)
    if not len(candidates):
        return NONE
    groups = {}
    for i in candidates.tolist():
        s, n = int(start[i]), int(cache.poly_total[i])
        groups.setdefault(frozenset(cache.loop_vert[s:s + n].tolist()), []).append(i)
    hits = [i for faces in groups.values() if len(faces) > 1 for i in faces]
    return _hit(sorted(hits))


def scan_straight(obj, cache):
    me = _mesh(obj)
    if me is None or len(me.vertices) < 3 or not len(me.edges):
        return NONE
    degree = np.bincount(cache.edge_verts.ravel(), minlength=len(me.vertices))
    if not (degree == 2).any():
        return NONE
    from .cleaner import straight_vertex
    bm = cache.bm()
    uv_layers = list(bm.loops.layers.uv.values())
    hits = [i for i in np.flatnonzero(degree == 2).tolist()
            if straight_vertex(bm.verts[i], uv_layers)]
    return _hit(hits)


def _hidden(obj, cache):
    if not hasattr(cache, "hidden_result"):
        from . import hidden
        bm = cache.bm()
        found, partly = hidden.find(bm, obj.data.materials)
        cache.hidden_result = ([f.index for f in found], [f.index for f in partly])
    return cache.hidden_result


def scan_hidden(obj, cache):
    me = _mesh(obj)
    if me is None or len(me.polygons) < 2:
        return NONE
    return _hit(sorted(_hidden(obj, cache)[0]))


def scan_partly_hidden(obj, cache):
    me = _mesh(obj)
    if me is None or len(me.polygons) < 2:
        return NONE
    return _hit(sorted(_hidden(obj, cache)[1]))


def fix_with_clean(context, obj):
    from .cleaner import clean_objects
    report = clean_objects(context, [obj])
    return report.skipped[0][1] if report.skipped and not report.total else ""


# --------------------------------------------------------------------------
# The list, in display order
# --------------------------------------------------------------------------

CLEAN_FIX = "Clean this object"

RULES = [
    # Handled by the Clean button
    Rule("DATA_NAME", "Mesh name differs", "Names", WARNING, scan_data_name,
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("COLLAPSED", "Collapsed faces", "Geometry", ERROR, scan_collapsed_faces, "FACE",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("STACKED", "Faces lying on each other", "Geometry", WARNING, scan_stacked, "FACE",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("INTERIOR", "Interior faces", "Geometry", WARNING, scan_interior, "FACE",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("HIDDEN", "Hidden faces inside another part", "Geometry", WARNING, scan_hidden, "FACE",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("DOUBLES", "Overlapping vertices", "Geometry", WARNING, scan_doubles, "VERT",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("STRAIGHT", "Extra vertices on straight edges", "Geometry", INFO, scan_straight, "VERT",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("LOOSE_VERTS", "Loose vertices", "Geometry", WARNING, scan_loose_verts, "VERT",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("LOOSE_EDGES", "Loose edges", "Geometry", WARNING, scan_loose_edges, "EDGE",
         fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    Rule("NORMALS", "Inconsistent normals", "Geometry", WARNING, scan_inconsistent_normals,
         "FACE", fix=fix_with_clean, fix_label=CLEAN_FIX, clean=True),
    # Worth a look: only you can decide
    Rule("NEGATIVE_SCALE", "Negative scale", "Transform", ERROR, scan_negative_scale,
         fix=fix_scale, fix_label="Apply the scale (normals stay correct)"),
    Rule("NONUNIFORM_SCALE", "Non-uniform scale", "Transform", INFO, scan_nonuniform_scale,
         fix=fix_scale, fix_label="Apply the scale"),
    Rule("UNAPPLIED_SCALE", "Unapplied scale", "Transform", INFO, scan_unapplied_scale,
         fix=fix_scale, fix_label="Apply the scale"),
    Rule("ROTATION", "Unapplied rotation", "Transform", INFO, scan_rotation,
         fix=fix_rotation, fix_label="Apply the rotation"),
    Rule("MISSING_UV", "No UV map", "UVs", ERROR, scan_missing_uv),
    Rule("NO_MATERIAL", "No material", "Materials", WARNING, scan_no_material),
    Rule("PARTLY_HIDDEN", "Partly hidden faces", "Geometry", INFO, scan_partly_hidden, "FACE"),
    Rule("NON_MANIFOLD", "Edges with 3+ faces", "Geometry", WARNING, scan_non_manifold, "EDGE"),
    Rule("NGONS", "N-gons", "Geometry", INFO, scan_ngons, "FACE",
         fix=fix_ngons, fix_label="Triangulate faces with more than 4 corners"),
    Rule("SUFFIX", "Duplicate suffix (.001)", "Names", INFO, scan_suffix,
         fix=fix_suffix, fix_label="Remove the suffix if the name is free"),
    Rule("JUNK_NAME", "Default or import name", "Names", INFO, scan_junk),
    Rule("EMPTY_SLOTS", "Empty material slots", "Materials", INFO, scan_empty_slots,
         fix=fix_empty_slots, fix_label="Remove empty slots"),
    Rule("UNUSED_SLOTS", "Unused material slots", "Materials", INFO, scan_unused_slots,
         fix=fix_unused_slots, fix_label="Remove slots no face uses"),
]

BY_ID = {rule.id: rule for rule in RULES}

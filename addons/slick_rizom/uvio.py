"""Write the assets to an OBJ for RizomUV, and bring only the UVs back.

UVs are matched by position, not by index: every face in Blender is paired
with the face in RizomUV's file that has the same corners in world space.
That keeps working even if RizomUV reorders faces or vertices, and it
refuses to write UVs when the shape was changed in RizomUV.
"""

import os

import bmesh
import bpy
import numpy as np
from mathutils.kdtree import KDTree

TOLERANCE = 0.0001   # 0.1 mm


# --------------------------------------------------------------------------
# Send
# --------------------------------------------------------------------------

def write_obj(context, objects, path, uv_name):
    """Export the meshes (no modifiers, world space) with the chosen UV map."""
    view_layer = context.view_layer
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    selected = list(context.selected_objects)
    active = view_layer.objects.active
    unhidden, active_uv = [], {}
    try:
        for obj in objects:
            if obj.hide_get(view_layer=view_layer):
                obj.hide_set(False, view_layer=view_layer)
                unhidden.append(obj)
            layers = obj.data.uv_layers
            active_uv[obj] = layers.active_index
            if uv_name and uv_name in layers:
                layers.active = layers[uv_name]
        for obj in view_layer.objects:
            obj.select_set(False)
        for obj in objects:
            obj.select_set(True)
        view_layer.objects.active = objects[0]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bpy.ops.wm.obj_export(
            "EXEC_DEFAULT", filepath=path, export_selected_objects=True,
            apply_modifiers=False, apply_transform=True, export_uv=True, export_normals=True,
            export_materials=False, export_triangulated_mesh=False, export_object_groups=False,
            export_material_groups=False, export_vertex_groups=False, export_smooth_groups=False,
            export_colors=False, export_animation=False, forward_axis="Y", up_axis="Z",
            global_scale=1.0)
    finally:
        for obj, index in active_uv.items():
            if index >= 0:
                obj.data.uv_layers.active_index = index
        for obj in unhidden:
            obj.hide_set(True, view_layer=view_layer)
        for obj in view_layer.objects:
            obj.select_set(False)
        for obj in selected:
            try:
                obj.select_set(True)
            except (RuntimeError, ReferenceError):
                pass
        view_layer.objects.active = active


# --------------------------------------------------------------------------
# Get
# --------------------------------------------------------------------------

def read_obj(path):
    """Return (positions, uvs, faces) where faces are lists of (v, vt) index pairs."""
    pos, uvs, faces = [], [], []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                p = line.split()
                pos.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("vt "):
                p = line.split()
                uvs.append((float(p[1]), float(p[2]) if len(p) > 2 else 0.0))
            elif line.startswith("f "):
                corners = []
                for token in line.split()[1:]:
                    parts = token.split("/")
                    v = int(parts[0])
                    t = int(parts[1]) if len(parts) > 1 and parts[1] else 0
                    v = v - 1 if v > 0 else len(pos) + v
                    t = (t - 1 if t > 0 else len(uvs) + t) if t else -1
                    corners.append((v, t))
                faces.append(corners)
    return np.asarray(pos, dtype=np.float64).reshape(-1, 3), \
        np.asarray(uvs, dtype=np.float64).reshape(-1, 2), faces


class Transfer:
    def __init__(self, path):
        self.pos, self.uvs, self.faces = read_obj(path)
        if not len(self.uvs):
            raise RuntimeError("The file from RizomUV has no UVs")
        centres = [self.pos[[v for v, _t in f]].mean(axis=0) for f in self.faces]
        self.tree = KDTree(len(centres))
        for i, c in enumerate(centres):
            self.tree.insert(c, i)
        self.tree.balance()

    def apply(self, obj, uv_name):
        """Write UVs onto one object. Returns (ok, message)."""
        mesh = obj.data
        n_faces = len(mesh.polygons)
        if not n_faces:
            return False, "has no faces"
        co = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", co)
        mat = np.array(obj.matrix_world)
        world = co.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]
        loop_vert = np.empty(len(mesh.loops), dtype=np.int64)
        mesh.loops.foreach_get("vertex_index", loop_vert)
        start = np.empty(n_faces, dtype=np.int64)
        total = np.empty(n_faces, dtype=np.int64)
        mesh.polygons.foreach_get("loop_start", start)
        mesh.polygons.foreach_get("loop_total", total)

        new_uv = np.zeros((len(mesh.loops), 2))
        misses = 0
        for f in range(n_faces):
            loops = range(start[f], start[f] + total[f])
            corners = world[loop_vert[start[f]:start[f] + total[f]]]
            match = self._match(corners.mean(axis=0), corners)
            if match is None:
                misses += 1
                continue
            for loop, uv_index in zip(loops, match):
                if uv_index >= 0:
                    new_uv[loop] = self.uvs[uv_index]
        if misses:
            return False, (f"{misses} of {n_faces} faces don't match. "
                           "Was the mesh changed in RizomUV?")

        layers = mesh.uv_layers
        layer = layers.get(uv_name) if uv_name else layers.active
        if layer is None:
            layer = layers.new(name=uv_name or "UVMap")
        layer.data.foreach_set("uv", new_uv.ravel().astype(np.float32))
        mesh.update()
        return True, ""

    def _match(self, centre, corners):
        for _co, index, dist in self.tree.find_n(centre, 8):
            if dist > TOLERANCE * 10:
                break
            face = self.faces[index]
            if len(face) != len(corners):
                continue
            mapping = []
            for c in corners:
                best = None
                for v, t in face:
                    if np.abs(self.pos[v] - c).max() < TOLERANCE:
                        best = t
                        break
                if best is None:
                    break
                mapping.append(best)
            if len(mapping) == len(corners):
                return mapping
        return None


# --------------------------------------------------------------------------
# Seams and sharp edges from UV islands
# --------------------------------------------------------------------------

def mark_from_islands(obj, uv_name, seams, sharp):
    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        layer = bm.loops.layers.uv.get(uv_name) if uv_name else bm.loops.layers.uv.active
        if layer is None:
            return 0
        count = 0
        for edge in bm.edges:
            if len(edge.link_faces) != 2:
                continue
            split = False
            for vert in edge.verts:
                uvs = [l[layer].uv for l in vert.link_loops if l.face in edge.link_faces]
                if len(uvs) == 2 and (uvs[0] - uvs[1]).length > 1e-5:
                    split = True
            if split:
                if seams:
                    edge.seam = True
                if sharp:
                    edge.smooth = False
                count += 1
        bm.to_mesh(mesh)
        mesh.update()
        return count
    finally:
        bm.free()

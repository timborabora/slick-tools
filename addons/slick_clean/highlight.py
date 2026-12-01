"""Colours the affected faces, edges and vertices in the 3D Viewport."""

import bpy
import numpy as np

COLORS = {
    "ERROR": (1.0, 0.25, 0.25, 0.55),
    "WARNING": (1.0, 0.65, 0.1, 0.5),
    "INFO": (0.3, 0.6, 1.0, 0.45),
}
OFFSET = 0.0005   # 0.5 mm along the normal, so the colour sits on top of the surface

_handle = None
_batches = {}     # (rule id, object name) -> (batch, shader, kind)


def _shaders():
    import gpu
    names = {"FACE": "UNIFORM_COLOR", "EDGE": "POLYLINE_UNIFORM_COLOR", "VERT": "POINT_UNIFORM_COLOR"}
    out = {}
    for kind, name in names.items():
        try:
            out[kind] = gpu.shader.from_builtin(name)
        except (ValueError, SystemError):
            out[kind] = gpu.shader.from_builtin("UNIFORM_COLOR")
    return out


def _build(mesh, domain, indices):
    from gpu_extras.batch import batch_for_shader

    co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", co)
    nor = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("normal", nor)
    co = (co + nor * OFFSET).reshape(-1, 3)
    shader = _shaders()[domain]

    if domain == "FACE":
        mesh.calc_loop_triangles()
        n = len(mesh.loop_triangles)
        tris = np.empty(n * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", tris)
        poly = np.empty(n, dtype=np.int32)
        mesh.loop_triangles.foreach_get("polygon_index", poly)
        mask = np.isin(poly, indices)
        verts = co[tris.reshape(-1, 3)[mask].ravel()]
        return batch_for_shader(shader, "TRIS", {"pos": verts}), shader
    if domain == "EDGE":
        ev = np.empty(len(mesh.edges) * 2, dtype=np.int32)
        mesh.edges.foreach_get("vertices", ev)
        verts = co[ev.reshape(-1, 2)[indices].ravel()]
        return batch_for_shader(shader, "LINES", {"pos": verts}), shader
    verts = co[indices]
    return batch_for_shader(shader, "POINTS", {"pos": verts}), shader


def rebuild():
    """Drop cached geometry; it is rebuilt on the next redraw."""
    _batches.clear()
    _redraw()


def _redraw():
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def _draw():
    import gpu
    from . import engine
    from .rules import BY_ID

    wm = bpy.context.window_manager
    state = getattr(wm, "slick_clean", None)
    if state is None or not state.ran:
        return
    active = [r for r in state.results if r.highlight and BY_ID[r.rule].domain]
    if not active:
        return

    region = bpy.context.region
    gpu.state.blend_set("ALPHA")
    gpu.state.depth_test_set("LESS_EQUAL")
    gpu.state.depth_mask_set(False)
    gpu.state.point_size_set(7)
    try:
        for result in active:
            rule = BY_ID[result.rule]
            color = COLORS[rule.severity]
            for name, indices in engine.elements.get(rule.id, {}).items():
                obj = bpy.data.objects.get(name)
                if obj is None or obj.type != "MESH" or not obj.visible_get():
                    continue
                key = (rule.id, name)
                if key not in _batches:
                    _batches[key] = _build(obj.data, rule.domain, indices)
                batch, shader = _batches[key]
                gpu.matrix.push()
                gpu.matrix.multiply_matrix(obj.matrix_world)
                shader.bind()
                shader.uniform_float("color", color)
                if rule.domain == "EDGE" and region is not None:
                    try:
                        shader.uniform_float("viewportSize", (region.width, region.height))
                        shader.uniform_float("lineWidth", 3.0)
                    except ValueError:
                        pass  # plain shader without these uniforms
                batch.draw(shader)
                gpu.matrix.pop()
    finally:
        gpu.state.blend_set("NONE")
        gpu.state.depth_test_set("NONE")
        gpu.state.depth_mask_set(True)
        gpu.state.point_size_set(1)


def register():
    global _handle
    if bpy.app.background:
        return
    _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_VIEW")


def unregister():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    _batches.clear()

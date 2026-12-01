"""Slick EXPORT and Slick CLEAN working together.

Run with the bpy module:   python tests/test_integration.py
"""

import os
import shutil
import sys
import tempfile

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))

import addon_utils  # noqa: E402

TMP = tempfile.mkdtemp(prefix="slick_link_")
failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def fresh(with_clean=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("slick_export", default_set=True)
    if with_clean:
        addon_utils.enable("slick_clean", default_set=True)
    else:
        addon_utils.disable("slick_clean", default_set=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TMP, "scene.blend"))
    s = bpy.context.scene.slick_export
    s.directory = "//out/"
    s.file_format = "OBJ"
    s.only_changed = False
    return s


def cube(name, mesh_name=None, scale=(1, 1, 1), uv=True):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = mesh_name or name
    obj.data.materials.append(bpy.data.materials.new("M"))
    if not uv:
        while obj.data.uv_layers:
            obj.data.uv_layers.remove(obj.data.uv_layers[0])
    obj.scale = scale
    return obj


def add_interior_face(obj):
    """Split the cube with a wall through its middle that touches all four sides."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                           plane_co=(0, 0, 0), plane_no=(1, 0, 0))
    ring = [v for v in bm.verts if abs(v.co.x) < 1e-6]
    ring.sort(key=lambda v: (v.co.y > 0, v.co.z > 0))
    a, b, c, d = ring
    bm.faces.new((a, b, d, c))
    bm.to_mesh(obj.data)
    bm.free()


def select(*objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def export(**kw):
    """Blender raises when an operator reports an error; treat that as a cancel."""
    try:
        return bpy.ops.slick.export(**kw)
    except RuntimeError:
        return {"CANCELLED"}


def exported():
    folder = os.path.join(TMP, "out")
    return sorted(f for f in os.listdir(folder) if f.endswith(".obj")) if os.path.isdir(folder) else []


def clear_out():
    shutil.rmtree(os.path.join(TMP, "out"), ignore_errors=True)


from slick_export import clean_link  # noqa: E402

print("\n== without CLEAN ==")
s = fresh(with_clean=False)
bare = cube("Bare", uv=False)
select(bare)
check(clean_link.api() is None, "CLEAN not detected when disabled")
check(export() == {"FINISHED"} and exported() == ["Bare.obj"], "export works as before")

print("\n== defaults ==")
clear_out()
s = fresh()
check(clean_link.api() is not None, "CLEAN detected when enabled")
check(s.clean_before_export and s.stop_on_errors, "defaults: clean first, stop on errors")

print("\n== clean before export ==")
messy = cube("Crate", mesh_name="Cube.007")
add_interior_face(messy)
faces_before = len(messy.data.polygons)
select(messy)
check(export() == {"FINISHED"} and exported() == ["Crate.obj"], "messy asset is cleaned and exported")
check(messy.data.name == "Crate", "mesh renamed to object")
check(len(messy.data.polygons) == faces_before - 1, "interior face removed")

print("\n== errors stop the export ==")
clear_out()
no_uv = cube("Plank", uv=False)
select(no_uv)
check(export() == {"CANCELLED"} and exported() == [], "missing UV map stops the export")
check(clean_link.status["blocked"] and clean_link.status["errors"] == 1, "status shows the error")
check("MISSING_UV" in {r.rule for r in bpy.context.window_manager.slick_clean.results},
      "error is listed in the CLEAN panel too")
check(export(skip_check=True) == {"FINISHED"} and exported() == ["Plank.obj"], "Export Anyway works")
check(not clean_link.status["blocked"], "block flag cleared after export")

print("\n== transforms never block or change ==")
clear_out()
tall = cube("Tall", scale=(1, 1, 3))
select(tall)
check(export() == {"FINISHED"} and tuple(tall.scale) == (1, 1, 3),
      "non-uniform scale exports and stays as it is")

print("\n== switches ==")
clear_out()
s.stop_on_errors = False
select(no_uv)
check(export() == {"FINISHED"}, "stop on errors off exports despite errors")
s.clean_before_export = False
other = cube("Box", mesh_name="Cube.020")
select(other)
export()
check(other.data.name == "Cube.020", "clean before export off leaves the mesh alone")

print("\n== check button ==")
select(no_uv)
check(bpy.ops.slick.clean_check() == {"FINISHED"}, "check button runs")
check(clean_link.status["key"] == ("Plank",) and clean_link.status["errors"] == 1,
      "status is for exactly the selected asset")

shutil.rmtree(TMP, ignore_errors=True)
print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

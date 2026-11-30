"""Slick EXPORT and Slick PREP working together.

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


def fresh(with_prep=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("slick_export", default_set=True)
    if with_prep:
        addon_utils.enable("slick_prep", default_set=True)
    else:
        addon_utils.disable("slick_prep", default_set=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TMP, "scene.blend"))
    s = bpy.context.scene.slick_export
    s.directory = "//out/"
    s.file_format = "OBJ"
    s.only_changed = False
    return s


def cube(name, mesh_name=None, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = mesh_name or name
    obj.data.materials.append(bpy.data.materials.new("M"))
    obj.scale = scale
    return obj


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


from slick_export import prep_link  # noqa: E402

print("\n== without PREP ==")
s = fresh(with_prep=False)
bad = cube("Mirror", scale=(-1, 1, 1))
select(bad)
check(prep_link.api() is None, "PREP not detected when disabled")
check(export() == {"FINISHED"} and exported() == ["Mirror.obj"],
      "export works as before")

print("\n== block on errors ==")
clear_out()
s = fresh()
check(prep_link.api() is not None, "PREP detected when enabled")
check(s.prep_check == "BLOCK" and not s.prep_autofix, "defaults: block on errors, no auto-fix")
bad = cube("Mirror", scale=(-1, 1, 1))
select(bad)
check(export() == {"CANCELLED"} and exported() == [], "error stops the export")
check(prep_link.status["blocked"] and prep_link.status["errors"] == 1, "status shows the error")
results = {r.rule for r in bpy.context.window_manager.slick_prep.results}
check("NEGATIVE_SCALE" in results, "result is listed in the PREP panel too")
check(export(skip_prep=True) == {"FINISHED"} and exported() == ["Mirror.obj"],
      "Export Anyway works")
check(not prep_link.status["blocked"], "block flag cleared after export")

print("\n== warnings pass ==")
clear_out()
warn = cube("Wall", mesh_name="Cube")
select(warn)
check(export() == {"FINISHED"} and "Wall.obj" in exported(),
      "warnings don't stop the export")

print("\n== warn only / off ==")
clear_out()
select(bad)
s.prep_check = "WARN"
check(export() == {"FINISHED"}, "warn only exports despite errors")
s.prep_check = "OFF"
check(export() == {"FINISHED"}, "off exports without checking")

print("\n== fix safe issues first ==")
clear_out()
s = fresh()
s.prep_autofix = True
messy = cube("Crate", mesh_name="Cube.007", scale=(-2, 2, 2))
bpy.context.view_layer.update()
size = messy.dimensions.copy()
select(messy)
check(export() == {"FINISHED"} and exported() == ["Crate.obj"],
      "auto-fix clears the error, export runs")
check(messy.data.name == "Crate", "mesh renamed to object name")
check(tuple(messy.scale) == (1, 1, 1) and (messy.dimensions - size).length < 1e-5,
      "scale applied, size kept")

print("\n== check button ==")
other = cube("Beam", scale=(1, 1, 4))
select(other)
check(bpy.ops.slick.prep_check() == {"FINISHED"}, "check button runs")
check(prep_link.status["key"] == ("Beam",) and prep_link.status["warnings"] == 1,
      "status is for exactly the selected asset")

shutil.rmtree(TMP, ignore_errors=True)
print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

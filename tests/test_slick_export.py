"""Headless tests for Slick EXPORT.

Run with the bpy module:   python tests/test_slick_export.py
or with Blender:            blender -b --factory-startup --python tests/test_slick_export.py
"""

import os
import shutil
import sys
import tempfile

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))

import addon_utils  # noqa: E402

addon_utils.enable("slick_export", default_set=True)
from slick_export import core, presets  # noqa: E402

TMP = tempfile.mkdtemp(prefix="slick_test_")
failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def fresh_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("slick_export", default_set=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(TMP, "scene.blend"))


def add_cube(name, loc, size=2.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    return obj


def select(*objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def import_bounds(path):
    """Import an OBJ into a scratch scene and return its world bounds."""
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    new = [o for o in bpy.data.objects if o not in before]
    pts = [o.matrix_world @ Vector(c) for o in new for c in o.bound_box]
    for o in new:
        bpy.data.objects.remove(o)
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


print("\n== hierarchy roots ==")
fresh_scene()
a = add_cube("Crate", (5, 3, 1))
b = add_cube("Crate_Lid", (5, 3, 2.2), size=1)
b.parent = a
b.matrix_parent_inverse = a.matrix_world.inverted()
c = add_cube("Barrel", (-4, 2, 0.5), size=1)
roots = core.find_roots([a, b, c])
check(set(roots) == {a, c}, "child with selected parent is not its own root")
check(core.find_roots([b]) == [b], "lonely child becomes a root")

print("\n== OBJ export, origin pivot, restore ==")
s = bpy.context.scene.slick_export
s.file_format = "OBJ"
s.directory = "//export/"
s.mode = "HIERARCHY"
s.pivot = "ORIGIN"
s.include_hidden = True
s.only_changed = True
b.hide_set(True)
select(a, c)
res = bpy.ops.slick.export()
out = os.path.join(TMP, "export")
check(res == {"FINISHED"}, "operator finished")
check(sorted(f for f in os.listdir(out) if f.endswith(".obj")) == ["Barrel.obj", "Crate.obj"],
      "one file per root")
check(tuple(a.location) == (5, 3, 1) and tuple(c.location) == (-4, 2, 0.5),
      "roots moved back to original location")
check(b.hide_get(), "hidden child is hidden again")
check(set(bpy.context.selected_objects) == {a, c}, "selection restored")
lo, hi = import_bounds(os.path.join(out, "Barrel.obj"))
check((lo + hi).length < 1e-4, f"barrel centred on origin ({lo}, {hi})")
lo, hi = import_bounds(os.path.join(out, "Crate.obj"))
check(abs(hi.z - 1.7) < 1e-4, f"hidden lid exported with crate (top z {hi.z:.3f})")

print("\n== only changed ==")
stamp = os.path.getmtime(os.path.join(out, "Barrel.obj"))
select(a, c)
bpy.ops.slick.export()
check(os.path.getmtime(os.path.join(out, "Barrel.obj")) == stamp, "unchanged barrel skipped")
c.location.x += 10  # moving the root alone changes nothing in the file
bpy.ops.slick.export()
check(os.path.getmtime(os.path.join(out, "Barrel.obj")) == stamp, "moving root does not trigger export")
c.data.vertices[0].co.z += 0.5
select(c)
bpy.ops.slick.export()
check(os.path.getmtime(os.path.join(out, "Barrel.obj")) != stamp, "edited mesh is exported again")
c.modifiers.new("Bevel", "BEVEL")
stamp = os.path.getmtime(os.path.join(out, "Barrel.obj"))
bpy.ops.slick.export()
check(os.path.getmtime(os.path.join(out, "Barrel.obj")) != stamp, "new modifier is exported again")

print("\n== nothing extra in the export folder ==")
check(all(f.endswith(".obj") or f.endswith(".mtl") for f in os.listdir(out)),
      f"only exported files in the folder ({sorted(os.listdir(out))})")
bpy.ops.wm.save_mainfile()
bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)
c = bpy.data.objects["Barrel"]
s = bpy.context.scene.slick_export
stamp = os.path.getmtime(os.path.join(out, "Barrel.obj"))
for o in bpy.context.view_layer.objects:
    o.select_set(False)
c.select_set(True)
bpy.context.view_layer.objects.active = c
bpy.ops.slick.export()
check(os.path.getmtime(os.path.join(out, "Barrel.obj")) == stamp,
      "only changed still works after saving and reopening")
a = bpy.data.objects["Crate"]
b = bpy.data.objects["Crate_Lid"]

print("\n== re-export ==")
select(a)
for o in bpy.context.view_layer.objects:
    o.select_set(False)
s.only_changed = False
check(bpy.ops.slick.reexport() == {"FINISHED"}, "re-export works with nothing selected")

print("\n== bottom center pivot ==")
s.pivot = "BOTTOM"
select(a)
bpy.ops.slick.export()
lo, hi = import_bounds(os.path.join(out, "Crate.obj"))
check(abs(lo.z) < 1e-4 and abs(lo.x + hi.x) < 1e-4, f"crate stands on origin ({lo}, {hi})")

print("\n== defaults ==")
from slick_export.props import SLICK_ExportSettings
props = SLICK_ExportSettings.bl_rna.properties
check(props["pivot"].default == "NONE", "pivot defaults to keep position")
check(props["include_hidden"].default is False, "hidden children off by default")

print("\n== presets ==")
shared = os.path.join(TMP, "shared_presets", "wm.obj_export")
os.makedirs(shared)
with open(os.path.join(shared, "No Normals.py"), "w") as fh:
    fh.write("import bpy\nop = bpy.context.active_operator\n\n"
             "op.filepath = '/somewhere/else.obj'\nop.export_normals = False\n"
             "op.export_selected_objects = False\nop.global_scale = 100.0\n"
             "os.system('echo should never run')\n")
prefs = bpy.context.preferences.addons["slick_export"].preferences
prefs.extra_preset_dir = os.path.join(TMP, "shared_presets")
presets.clear_cache()
ids = [p[0] for p in presets.list_presets("OBJ")]
check("No Normals" in ids, "shared preset found")
s.preset_choice = "No Normals"
check(s.preset == "No Normals", "preset stored by name")
parsed = presets.read_preset(presets.resolve("OBJ", "No Normals"))
check(parsed.get("export_normals") is False and "os" not in parsed, "preset parsed without running code")
fmt_args = core.build_operator_args(core.FORMATS["OBJ"], parsed)
check(fmt_args["export_selected_objects"] is True and "filepath" not in fmt_args,
      "selection forced, filepath ignored")
s.pivot = "ORIGIN"
select(c)
bpy.ops.slick.export()
text = open(os.path.join(out, "Barrel.obj")).read()
check("\nvn " not in text, "preset applied (no normals in file)")
lo, hi = import_bounds(os.path.join(out, "Barrel.obj"))
check(hi.x - lo.x > 50, "preset scale applied")

print("\n== other formats ==")
s.preset = presets.NONE_ID
for key in ("FBX", "GLTF", "USD", "STL", "PLY"):
    s.file_format = key
    select(a)
    res = bpy.ops.slick.export()
    ext = core.FORMATS[key].extension({})
    check(res == {"FINISHED"} and os.path.isfile(os.path.join(out, "Crate" + ext)), f"{key} export")


print("\n== old manifest file is taken over and removed ==")
import json  # noqa: E402
legacy_dir = os.path.join(TMP, "legacy")
os.makedirs(legacy_dir)
s.export_log = ""
s.directory = legacy_dir
s.file_format = "OBJ"
s.only_changed = True
select(c)
s.pivot = "ORIGIN"
bpy.ops.slick.export()
log = json.loads(s.export_log)[legacy_dir]
with open(os.path.join(legacy_dir, "slick_manifest.json"), "w") as fh:
    json.dump({"version": 1, "assets": log}, fh)
s.export_log = ""
stamp = os.path.getmtime(os.path.join(legacy_dir, "Barrel.obj"))
bpy.ops.slick.export()
check(not os.path.exists(os.path.join(legacy_dir, "slick_manifest.json")), "old slick_manifest.json removed")
check(os.path.getmtime(os.path.join(legacy_dir, "Barrel.obj")) == stamp,
      "its fingerprints are reused, nothing exported twice")
s.directory = "//export/"

print("\n== file name safety ==")
evil = add_cube("../../evil:name*", (0, 0, 0))
s.file_format = "OBJ"

select(evil)
bpy.ops.slick.export()
check(not os.path.exists(os.path.join(TMP, "evil_name_.obj")), "no path traversal")
check(any("evil_name_" in f for f in os.listdir(out)), "unsafe characters replaced")

shutil.rmtree(TMP, ignore_errors=True)
print("\n== preset dropdown ==")
from slick_export import props as export_props  # noqa: E402
first = export_props._preset_items(bpy.context.scene.slick_export, bpy.context)
check(first is export_props._preset_items(bpy.context.scene.slick_export, bpy.context),
      "dropdown items stay the same objects between redraws (no garbage text)")

print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

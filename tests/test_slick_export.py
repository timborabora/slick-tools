"""Headless tests for Slick Export.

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
s.check_before_export = False  # checks have their own section below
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


print("\n== checks ==")
fresh_scene()
s = bpy.context.scene.slick_export
s.directory = "//export_checks/"
s.file_format = "OBJ"
s.mode = "OBJECTS"
check(s.check_before_export, "checks run before export by default")
good = add_cube("Good", (0, 0, 0))
good.data.name = "Good"
bad_name = add_cube("Wall", (3, 0, 0))          # mesh is still called "Cube"
scaled = add_cube("Pillar", (6, 0, 0))
scaled.data.name = "Pillar"
scaled.scale = (1, 1, 3)
rotated = add_cube("Beam", (9, 0, 0))
rotated.data.name = "Beam"
rotated.rotation_euler.z = 0.5
slots = add_cube("Crate", (12, 0, 0))
slots.data.name = "Crate"
slots.data.materials.append(None)
no_uv_mesh = bpy.data.meshes.new("Plank")
no_uv_mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0)], [], [(0, 1, 2)])
plank = bpy.data.objects.new("Plank", no_uv_mesh)
bpy.context.scene.collection.objects.link(plank)

select(good)
check(bpy.ops.slick.check() == {"FINISHED"} and len(bpy.context.window_manager.slick_check.issues) == 0,
      "clean asset passes")
select(good, bad_name, scaled, rotated, slots, plank)
bpy.ops.slick.check()
kinds = {(i.obj_name, i.kind) for i in bpy.context.window_manager.slick_check.issues}
check(("Wall", "DATA_NAME") in kinds, "mesh name mismatch found")
check(("Pillar", "SCALE") in kinds, "unapplied scale found")
check(("Beam", "ROTATION") in kinds, "unapplied rotation found")
check(("Crate", "EMPTY_SLOTS") in kinds, "empty material slot found")
check(("Plank", "UVS") in kinds, "missing UV map found")
check(not any(o == "Good" for o, _ in kinds), "no false alarm on clean asset")

res = bpy.ops.slick.export()
check(res == {"CANCELLED"} and not os.path.isdir(os.path.join(TMP, "export_checks")),
      "export stopped while issues exist")
check(bpy.ops.slick.export(skip_check=True) == {"FINISHED"}, "export anyway works")

height_before = scaled.dimensions.z
bpy.ops.slick.fix_issue(index=-1)
check(bad_name.data.name == "Wall", "fix renames mesh to object name")
check(tuple(scaled.scale) == (1, 1, 1) and abs(scaled.dimensions.z - height_before) < 1e-5,
      "fix applies scale and keeps size")
check(rotated.rotation_euler.z == 0, "fix applies rotation")
check(len(slots.material_slots) == 0, "fix removes empty slot")
remaining = {(i.obj_name, i.kind) for i in bpy.context.window_manager.slick_check.issues}
check(remaining == {("Plank", "UVS")}, f"only unfixable issue left ({remaining})")

shared = add_cube("Twin", (15, 0, 0))
shared.data = bad_name.data
select(shared)
bpy.ops.slick.check()
bpy.ops.slick.fix_issue(index=-1)
check(bad_name.data.name == "Wall", "shared mesh is not renamed")

other = bpy.data.meshes.new("Door")
door = add_cube("Door", (18, 0, 0))
door.data.name = "Cube.123"
select(door)
bpy.ops.slick.check()
bpy.ops.slick.fix_issue(index=-1)
check(door.data.name == "Door", "rename wins over an existing mesh with that name")

box1 = add_cube("Box", (0, 5, 0)); box1.data.name = "Box"
box2 = add_cube("box", (3, 5, 0)); box2.data.name = "box"
select(box1, box2)
bpy.ops.slick.check()
check(any(i.kind == "FILE_CLASH" for i in bpy.context.window_manager.slick_check.issues),
      "file name clash found")

print("\n== file name safety ==")
evil = add_cube("../../evil:name*", (0, 0, 0))
s.file_format = "OBJ"
s.check_before_export = False
out = os.path.join(TMP, "export_checks")
select(evil)
bpy.ops.slick.export()
check(not os.path.exists(os.path.join(TMP, "evil_name_.obj")), "no path traversal")
check(any("evil_name_" in f for f in os.listdir(out)), "unsafe characters replaced")

shutil.rmtree(TMP, ignore_errors=True)
print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

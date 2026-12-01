"""Headless tests for Slick BAKE.

Run with the bpy module:   python tests/test_slick_bake.py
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

TMP = tempfile.mkdtemp(prefix="slick_bake_")
BLEND = os.path.join(TMP, "props.blend")
failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def obj(name, loc, size=1.0, uv=True, subdivide=False):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    o = bpy.context.active_object
    o.name = o.data.name = name
    if not uv:
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[0])
    if subdivide:
        o.modifiers.new("Sub", "SUBSURF").levels = 1
    return o


def select(*objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]


def pairs():
    st = bpy.context.window_manager.slick_bake
    return {p.name: p for p in st.pairs}


def run(op, **kw):
    try:
        return getattr(bpy.ops.slick_bake, op)(**kw)
    except RuntimeError:
        return {"CANCELLED"}


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("slick_bake", default_set=True)
    o = {}
    o["crate_low"] = obj("Crate_low", (0, 0, 0))
    o["crate_high"] = obj("Crate_high", (0, 0, 0), subdivide=True)
    o["crate_lid"] = obj("Crate_high_lid", (0, 0, 0.6), size=0.3)
    o["door_low"] = obj("Door_low", (0.8, 0, 0), size=0.5)
    o["door_high"] = obj("Door_high", (0.8, 0, 0), size=0.5)
    o["lamp"] = obj("Lamp_low", (3, 0, 0))
    o["orphan"] = obj("Pipe_high", (5, 0, 0))
    o["nouv_low"] = obj("Sign_low", (7, 0, 0), uv=False)
    o["nouv_high"] = obj("Sign_high", (7, 0, 0))
    o["far_low"] = obj("Bolt_low", (10, 0, 0))
    o["far_high"] = obj("Bolt_high", (20, 0, 0))
    o["crate_high"].hide_set(True)     # high polys are often hidden
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    return o


print("\n== pairs ==")
o = build()
s = bpy.context.scene.slick_bake
s.scope = "ALL"
check(run("find") == {"FINISHED"}, "find runs")
p = pairs()
check(p["Crate"].lows == 1 and p["Crate"].highs == 2, "one low, two highs (Crate_high, Crate_high_lid)")
check(p["Crate"].severity == "OK", "complete pair is fine")
check(p["Lamp"].severity == "WARNING" and "No high" in p["Lamp"].message, "missing high reported")
check(p["Pipe"].severity == "WARNING" and "No low" in p["Pipe"].message, "missing low reported")
check(p["Sign"].severity == "ERROR" and "UV" in p["Sign"].message, "low without UVs is an error")
check(p["Bolt"].severity == "WARNING" and "line up" in p["Bolt"].message, "misplaced pair reported")

select(o["door_low"])
s.scope = "SELECTED"
run("find")
check(set(pairs()) == {"Door"} and pairs()["Door"].highs == 1, "selecting a low finds its high")
s.scope = "ALL"

print("\n== explode only marked pairs ==")
start = {k: v.matrix_world.translation.copy() for k, v in o.items()}
check(run("explode") == {"CANCELLED"}, "nothing marked: nothing explodes")
run("mark", base="Door", on=True)
check(run("explode") == {"FINISHED"} and s.exploded, "explode runs")
check((o["crate_low"].matrix_world.translation - start["crate_low"]).length < 1e-6
      and (o["crate_lid"].matrix_world.translation - start["crate_lid"]).length < 1e-6,
      "unmarked pairs stay in place")
moved = o["door_low"].matrix_world.translation - start["door_low"]
check(moved.x > 1 and abs(moved.y) < 1e-6 and abs(moved.z) < 1e-6, f"marked pair moved along X ({moved.x:.2f} m)")
check((o["door_high"].matrix_world.translation - start["door_high"] - moved).length < 1e-6,
      "low and high move together")
right_edge = max((v.matrix_world @ Vector(c)).x for k, v in o.items() if k != "door_low" and k != "door_high"
                 for c in v.bound_box if k in ("crate_low", "crate_high", "crate_lid",
                                                "nouv_low", "nouv_high", "far_low", "far_high"))
door_left = min((o["door_low"].matrix_world @ Vector(c)).x for c in o["door_low"].bound_box)
check(door_left > right_edge, "marked pair lands clear of everything else")

bpy.ops.wm.save_mainfile()
bpy.ops.wm.open_mainfile(filepath=BLEND)
o = {k: bpy.data.objects[v.name] for k, v in [(k, type("x", (), {"name": n})) for k, n in
     [("crate_low", "Crate_low"), ("door_low", "Door_low"), ("door_high", "Door_high")]]}
check(bpy.context.scene.slick_bake.exploded, "explode survives saving and reopening")
check(run("restore") == {"FINISHED"}, "restore runs after reopening")
check((o["door_low"].matrix_world.translation - start["door_low"]).length < 1e-6
      and (o["door_high"].matrix_world.translation - start["door_high"]).length < 1e-6,
      "restore puts everything back exactly")

print("\n== export ==")
o = build()
s = bpy.context.scene.slick_bake
s.scope = "ALL"
s.directory = "//bake/"
s.file_name = "Props"
run("mark", base="Door", on=True)
before = {v.name: v.matrix_world.copy() for v in bpy.data.objects}
check(run("export") == {"FINISHED"}, "export runs")
low_path = os.path.join(TMP, "bake", "Props_low.fbx")
high_path = os.path.join(TMP, "bake", "Props_high.fbx")
check(os.path.isfile(low_path) and os.path.isfile(high_path), "Props_low.fbx and Props_high.fbx written")
check(all((bpy.data.objects[n].matrix_world.translation - m.translation).length < 1e-6
          for n, m in before.items()), "scene unchanged after export")
check(o["crate_high"].hide_get(), "hidden high is hidden again")


def import_fbx(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=path)
    return {ob.name: ob for ob in bpy.data.objects if ob.type == "MESH"}


low = import_fbx(low_path)
check(set(low) == {"Crate_low", "Door_low", "Sign_low", "Bolt_low"},
      f"low file has every complete pair's low ({sorted(low)})")
check(all(len(p.vertices) == 3 for ob in low.values() for p in ob.data.polygons), "low is triangulated")
door_x = low["Door_low"].matrix_world.translation.x
crate_x = low["Crate_low"].matrix_world.translation.x
check(door_x > crate_x + 1, "marked pair is exploded in the file")
high = import_fbx(high_path)
check({"Crate_high", "Crate_high_lid", "Door_high"} <= set(high) and "Pipe_high" not in high,
      f"high file has the highs of complete pairs, incl. the hidden one ({sorted(high)})")
check(any(len(p.vertices) == 4 for p in high["Crate_high"].data.polygons)
      and len(high["Crate_high"].data.polygons) > 6, "high keeps quads and its modifiers")

print("\n== panel ==")
o = build()
bpy.context.scene.slick_bake.scope = "ALL"
run("find")
run("mark", base="Door", on=True)
run("explode")


class _AnyLayout:
    def __getattr__(self, name):
        return self
    def __setattr__(self, name, value):
        pass
    def __call__(self, *args, **kwargs):
        return self


from slick_bake import ui as bake_ui
try:
    bake_ui.SLICKBAKE_PT_main.draw(type("P", (), {"layout": _AnyLayout()})(), bpy.context)
    drew = True
except Exception as exc:
    print("   ", exc)
    drew = False
check(drew, "panel draws with pairs and explode state")

shutil.rmtree(TMP, ignore_errors=True)
print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

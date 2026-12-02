"""Headless tests for Slick RIZOM, against a stand-in RizomUV (tests/fake_rizom).

Run with the bpy module:   python tests/test_slick_rizom.py
"""

import os
import sys
import time

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "addons"))

import addon_utils  # noqa: E402

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("slick_rizom", default_set=True)
    prefs = bpy.context.preferences.addons["slick_rizom"].preferences
    prefs.rizom_dir = os.path.join(HERE, "fake_rizom")
    from slick_rizom import link
    link.forget()
    link.module()   # loads the stand-in from fake_rizom, like the real one from RizomUV
    return bpy.context.scene.slick_rizom


def cube(name, loc, rot=0.0, scale=1.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=(0, 0, rot))
    o = bpy.context.active_object
    o.name = o.data.name = name
    o.scale = (scale, scale, scale)
    return o


def select(*objs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def run(op):
    try:
        return getattr(bpy.ops.slick_rizom, op)()
    except RuntimeError:
        return {"CANCELLED"}


def uv_ok(obj, layer_name):
    """Every corner's UV equals the fake RizomUV's planar projection of its world position."""
    from RizomUVLink import main_axis, planar_uv
    layer = obj.data.uv_layers[layer_name]
    for poly in obj.data.polygons:
        world = [obj.matrix_world @ obj.data.vertices[v].co for v in poly.vertices]
        axis = main_axis([tuple(w) for w in world])
        for loop_index, w in zip(poly.loop_indices, world):
            expect = Vector(planar_uv(w.x, w.y, w.z, axis))
            if (Vector(layer.data[loop_index].uv) - expect).length > 1e-4:
                return False
    return True


print("\n== finding RizomUVLink ==")
s = fresh()
from slick_rizom import link  # noqa: E402
check(link.candidate_dirs()[0].endswith("RizomUVLink"), "RizomUVLink found via preferences folder")

import shutil, tempfile  # noqa: E401,E402
other = tempfile.mkdtemp()
os.makedirs(os.path.join(other, "RizomUVLink"))
shutil.copy(os.path.join(HERE, "fake_rizom", "RizomUVLink", "__init__.py"),
            os.path.join(other, "RizomUVLink", "RizomUVLink.py"))
check(link._import_root(os.path.join(other, "RizomUVLink")) == os.path.join(other, "RizomUVLink"),
      "also finds a RizomUVLink folder that holds the module")
check(link._import_root(os.path.join(HERE, "fake_rizom", "RizomUVLink")) == os.path.join(HERE, "fake_rizom"),
      "and a RizomUVLink folder that is the package")
shutil.rmtree(other)

print("\n== send ==")
a = cube("Crate", (0, 0, 0))
b = cube("Lid", (3, 1, 0.5), rot=0.7, scale=0.5)
b.modifiers.new("Bevel", "BEVEL")
b.data.uv_layers.new(name="UV2")
a.data.uv_layers.new(name="UV2")
select(a)
b.select_set(True)
s.uv_map = "UV2"
check(run("send") == {"FINISHED"}, "send runs")
import RizomUVLink as fake  # noqa: E402
check(fake.STATE["loaded"] and os.path.isfile(fake.STATE["loaded"]), "exchange file written and loaded")
check(link.connected(), "connected to RizomUV")
text = open(fake.STATE["loaded"]).read()
check(text.count("\nf ") == 12, "both meshes exported without modifiers (12 faces)")
check(a.data.uv_layers.active.name == "UVMap", "active UV map restored after send")

print("\n== get ==")
b.hide_set(True)                      # hidden or deselected after sending: still gets its UVs
select(a)
check(run("get") == {"FINISHED"}, "get runs")
check(b.hide_get(), "hidden mesh stays hidden")
check(uv_ok(a, "UV2") and uv_ok(b, "UV2"), "UVs from RizomUV land on the right corners")
check(any(abs(d.uv[0] - 0.5) > 1e-3 for d in a.data.uv_layers["UVMap"].data)
      and not uv_ok(a, "UVMap"), "other UV map untouched")
check(len(b.modifiers) == 1 and b.name == "Lid" and len(a.data.polygons) == 6,
      "objects, modifiers and names stay")
check(any(e.use_seam for e in a.data.edges), "seams marked from UV islands")

print("\n== changed mesh ==")
fake.CRizomUVLink.drop_face = True
c = cube("Door", (6, 0, 0))
select(c)
run("send")
before = [tuple(d.uv) for d in c.data.uv_layers["UVMap"].data]
s.uv_map = "UVMap"
run("get")
check([tuple(d.uv) for d in c.data.uv_layers["UVMap"].data] == before,
      "UVs not written when the mesh no longer matches")
fake.CRizomUVLink.drop_face = False

print("\n== on send: unfold ==")
s.on_send = "UNFOLD"
run("send")
check(fake.STATE["commands"][-1][0] == "Unfold", "unfold sent after loading")
s.on_send = "NOTHING"

print("\n== live sync ==")
from slick_rizom import ops  # noqa: E402
d = cube("Wheel", (9, 0, 0))
select(d)
run("send")
s.live_sync = True
fake.STATE["token"] += 1                  # user edits UVs in RizomUV
ops._live_tick()                          # first change: wait until it settles
check(not uv_ok(d, "UVMap"), "live sync waits while UVs still change")
ops._live_tick()                          # unchanged for one interval: fetch
check(uv_ok(d, "UVMap"), "live sync brings the UVs back")
s.live_sync = False

print("\n== close ==")
check(run("close") == {"FINISHED"} and not link.connected(), "close quits RizomUV")
check(run("get") == {"FINISHED"}, "get still works from the last file after closing")

print("\n== speed ==")
s = fresh()
bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128)
big = bpy.context.active_object
big.name = "Dense"
select(big)
run("send")
t0 = time.perf_counter()
run("get")
seconds = time.perf_counter() - t0
print(f"  {len(big.data.polygons):,} faces back in {seconds:.2f} s")
check(uv_ok(big, "UVMap") and seconds < 15, "dense mesh comes back correctly")

print("\n== UV map dropdown ==")
from slick_rizom import props as rizom_props  # noqa: E402
first = rizom_props._uv_items(bpy.context.scene.slick_rizom, bpy.context)
check(first is rizom_props._uv_items(bpy.context.scene.slick_rizom, bpy.context),
      "dropdown items stay the same objects between redraws (no garbage text)")

print("\n== panel ==")


class _AnyLayout:
    def __getattr__(self, name):
        return self
    def __setattr__(self, name, value):
        pass
    def __call__(self, *args, **kwargs):
        return self


from slick_rizom import ui as rizom_ui  # noqa: E402
try:
    rizom_ui.SLICKRIZOM_PT_main.draw(type("P", (), {"layout": _AnyLayout()})(), bpy.context)
    drew = True
except Exception as exc:
    print("   ", exc)
    drew = False
check(drew, "panel draws")

print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

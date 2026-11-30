"""Headless tests for Slick PREP.

Run with the bpy module:   python tests/test_slick_prep.py
"""

import os
import sys
import time

import bpy  # noqa: I001  (bpy must come before bmesh)
import bmesh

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
    addon_utils.enable("slick_prep", default_set=True)


def material(name="M_Test"):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def clean_cube(name, loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.name = name
    obj.data.materials.append(material())
    return obj


def mesh_object(name, verts, faces, edges=(), uv=True, mat=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, list(edges), faces)
    me.update()
    if uv:
        me.uv_layers.new()
    if mat:
        me.materials.append(material())
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def results():
    state = bpy.context.window_manager.slick_prep
    return {r.rule: {e.name: e.count for e in r.objects} for r in state.results}


def run_check(scope="ALL"):
    bpy.context.scene.slick_prep.scope = scope
    assert bpy.ops.slick_prep.check() == {"FINISHED"}
    return results()


print("\n== clean asset ==")
fresh()
clean_cube("Crate")
check(run_check() == {}, "clean cube has no issues")

print("\n== every rule fires ==")
mismatch = clean_cube("Wall", (2, 0, 0)); mismatch.data.name = "Cube.004"
suffix = clean_cube("Rock.001", (4, 0, 0))
junk = clean_cube("Cube", (6, 0, 0))
neg = clean_cube("Mirror", (8, 0, 0)); neg.scale = (-1, 1, 1)
nonuni = clean_cube("Pillar", (10, 0, 0)); nonuni.scale = (1, 1, 3)
uni = clean_cube("Big", (12, 0, 0)); uni.scale = (2, 2, 2)
rot = clean_cube("Beam", (14, 0, 0)); rot.rotation_euler.z = 0.4
collapsed = mesh_object("Sliver", [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0)],
                        [(0, 1, 2), (0, 1, 3)])
doubles = mesh_object("Seam", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 0, 0), (2, 0, 0), (1, 1, 0)],
                      [(0, 1, 2), (3, 4, 5)])
loose = mesh_object("Bits", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (5, 5, 5), (6, 6, 6), (7, 6, 6)],
                    [(0, 1, 2)], edges=[(4, 5)])
fin = mesh_object("Fin", [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)],
                  [(0, 1, 2), (0, 1, 3), (0, 1, 4)])
ngon = mesh_object("Disc", [(1, 0, 0), (0.3, 0.95, 0), (-0.8, 0.6, 0), (-0.8, -0.6, 0),
                            (0.3, -0.95, 0)], [(0, 1, 2, 3, 4)])
flipped = clean_cube("Box", (16, 0, 0))
bm = bmesh.new(); bm.from_mesh(flipped.data); bm.faces.ensure_lookup_table()
bmesh.ops.reverse_faces(bm, faces=[bm.faces[0]]); bm.to_mesh(flipped.data); bm.free()
no_uv = mesh_object("Plank", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], uv=False)
no_mat = mesh_object("Bare", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], mat=False)
empty_slot = clean_cube("Shelf", (18, 0, 0)); empty_slot.data.materials.append(None)
unused = clean_cube("Lamp", (20, 0, 0)); unused.data.materials.append(material("M_Unused"))

r = run_check()
expect = {
    "DATA_NAME": "Wall", "SUFFIX": "Rock.001", "JUNK_NAME": "Cube",
    "NEGATIVE_SCALE": "Mirror", "NONUNIFORM_SCALE": "Pillar", "UNAPPLIED_SCALE": "Big",
    "ROTATION": "Beam", "COLLAPSED": "Sliver", "DOUBLES": "Seam", "LOOSE_VERTS": "Bits",
    "LOOSE_EDGES": "Bits", "NON_MANIFOLD": "Fin", "NGONS": "Disc", "NORMALS": "Box",
    "MISSING_UV": "Plank", "NO_MATERIAL": "Bare", "EMPTY_SLOTS": "Shelf",
    "UNUSED_SLOTS": "Lamp",
}
for rule, obj in expect.items():
    check(obj in r.get(rule, {}), f"{rule} found on {obj}")
check("Crate" not in {o for objs in r.values() for o in objs}, "clean cube stays clean")
check(r["NORMALS"]["Box"] >= 1 and r["LOOSE_VERTS"]["Bits"] == 1 and r["NGONS"]["Disc"] == 1,
      "element counts are exact")
check("UNAPPLIED_SCALE" not in r or "Pillar" not in r["UNAPPLIED_SCALE"],
      "non-uniform scale is not also reported as unapplied")

print("\n== select elements ==")
assert bpy.ops.slick_prep.select_elements(rule="NGONS") == {"FINISHED"}
check(bpy.context.mode == "EDIT_MESH", "edit mode entered")
bm = bmesh.from_edit_mesh(ngon.data)
check(sum(f.select for f in bm.faces) == 1, "exactly the n-gon is selected")
bpy.ops.object.mode_set(mode="OBJECT")
check(bpy.ops.slick_prep.select_objects(rule="SUFFIX") == {"FINISHED"}
      and set(bpy.context.selected_objects) == {suffix}, "select objects picks the right one")

print("\n== fix all safe ==")
height = nonuni.dimensions.z
bpy.ops.slick_prep.fix()
r = results()
safe_gone = ["DATA_NAME", "SUFFIX", "NEGATIVE_SCALE", "NONUNIFORM_SCALE", "UNAPPLIED_SCALE",
             "ROTATION", "LOOSE_VERTS", "LOOSE_EDGES", "EMPTY_SLOTS", "UNUSED_SLOTS"]
for rule in safe_gone:
    check(rule not in r, f"{rule} fixed")
for rule in ("COLLAPSED", "DOUBLES", "NGONS", "NORMALS", "MISSING_UV", "NO_MATERIAL",
             "NON_MANIFOLD", "JUNK_NAME"):
    check(rule in r, f"{rule} left alone by safe fix")
check(mismatch.data.name == "Wall" and suffix.name == "Rock", "names fixed")
check(abs(nonuni.dimensions.z - height) < 1e-5, "applying scale keeps the size")
check(len(unused.material_slots) == 1 and len(empty_slot.material_slots) == 1, "slots cleaned")

print("\n== single fixes ==")
for rule in ("COLLAPSED", "DOUBLES", "NGONS", "NORMALS"):
    bpy.ops.slick_prep.fix(rule=rule)
r = results()
for rule in ("COLLAPSED", "DOUBLES", "NGONS", "NORMALS"):
    check(rule not in r, f"{rule} fixed on request")

print("\n== shared mesh ==")
twin = bpy.data.objects.new("Twin", mismatch.data)
bpy.context.scene.collection.objects.link(twin)
twin.scale = (2, 2, 2)
run_check()
bpy.ops.slick_prep.fix(rule="UNAPPLIED_SCALE")
check("Twin" in results().get("UNAPPLIED_SCALE", {}), "shared mesh is not changed")

print("\n== scope ==")
for o in bpy.context.view_layer.objects:
    o.select_set(False)
junk.select_set(True)
r = run_check("SELECTED")
check(set(o for objs in r.values() for o in objs) == {"Cube"}, "selected scope only checks selection")
junk.hide_set(True)
r = run_check("VISIBLE")
check("Cube" not in {o for objs in r.values() for o in objs}, "visible scope skips hidden objects")

print("\n== speed ==")
fresh()
bpy.ops.mesh.primitive_uv_sphere_add(segments=1024, ring_count=512)
big = bpy.context.active_object
big.name = big.data.name = "Dense"
big.data.materials.append(material())
start = time.perf_counter()
run_check()
seconds = time.perf_counter() - start
print(f"  {len(big.data.polygons):,} faces checked in {seconds:.2f} s")
check(seconds < 5, "dense mesh checks in a few seconds")

print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

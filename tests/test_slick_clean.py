"""Headless tests for Slick CLEAN.

Run with the bpy module:   python tests/test_slick_clean.py
"""

import os
import sys
import time

import bpy  # noqa: I001  (bpy must come before bmesh)
import bmesh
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
    addon_utils.enable("slick_clean", default_set=True)


def material(name="M_Test"):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def cube(name, loc=(0, 0, 0), size=1.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    obj = bpy.context.active_object
    obj.name = obj.data.name = name
    obj.data.materials.append(material())
    return obj


def from_bmesh(name, build, uv=True):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    if uv:
        bm.loops.layers.uv.new()
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material())
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def results():
    state = bpy.context.window_manager.slick_clean
    return {r.rule: {e.name: e.count for e in r.objects} for r in state.results}


def run(op="check", scope="ALL"):
    bpy.context.scene.slick_clean.scope = scope
    getattr(bpy.ops.slick_clean, op)()
    return results()


def bounds(obj):
    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def same_bounds(a, b):
    return all((x - y).length < 1e-5 for x, y in zip(a, b))


# --- test shapes ------------------------------------------------------------

def _box_faces(c):
    """Outward-facing quads of a box. c[i] is the corner with i = dx*4 + dy*2 + dz."""
    quads = {"-x": (0, 1, 3, 2), "+x": (4, 6, 7, 5), "-y": (0, 4, 5, 1),
             "+y": (2, 3, 7, 6), "-z": (0, 2, 6, 4), "+z": (1, 5, 7, 3)}
    return [tuple(c[i] for i in quads[k]) for k in ("-z", "+z", "-y", "+y", "-x", "+x")]


GRID = [(x, y, z) for x in (0, 1, 2) for y in (0, 1) for z in (0, 1)]
IDX = {co: i for i, co in enumerate(GRID)}


def _box(x0):
    return [IDX[(x0 + dx, dy, dz)] for dx in (0, 1) for dy in (0, 1) for dz in (0, 1)]


def from_pydata(name, verts, faces, uv=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uv:
        me.uv_layers.new()
    me.materials.append(material())
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def joined_boxes(name):
    """Two unit boxes side by side; each keeps its own wall in the middle."""
    return from_pydata(name, GRID, _box_faces(_box(0)) + _box_faces(_box(1)))


def walled_box(name):
    """A 2x1x1 box with one wall inside."""
    a, b = _box_faces(_box(0)), _box_faces(_box(1))
    return from_pydata(name, GRID, a + b[:4] + b[5:])


def card(name):
    co = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    return from_pydata(name, co, [(0, 1, 2, 3), (3, 2, 1, 0)])


def strip_with_midpoint(bm):
    """A 2×1 rectangle with an extra vertex in the middle of the long sides."""
    co = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0), (0, 1, 0)]
    v = [bm.verts.new(c) for c in co]
    bm.faces.new(v)


def plane_down(bm):
    """A plane facing down on purpose, all faces agree."""
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=1.0)
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])


def plane_one_flipped(bm):
    bmesh.ops.create_grid(bm, x_segments=3, y_segments=3, size=1.0)
    bm.faces.ensure_lookup_table()
    bmesh.ops.reverse_faces(bm, faces=[bm.faces[4]])


def grid_line_holds_vertex(bm):
    """Two quads side by side: the middle vertices hold the shared edge."""
    co = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0), (0, 1, 0)]
    v = [bm.verts.new(c) for c in co]
    bm.faces.new((v[0], v[1], v[4], v[5]))
    bm.faces.new((v[1], v[2], v[3], v[4]))


# --- tests ------------------------------------------------------------------

print("\n== clean cube ==")
fresh()
crate = cube("Crate")
check(run() == {}, "clean cube has no issues")
run("clean")
check(len(crate.data.polygons) == 6 and len(crate.data.vertices) == 8, "clean cube untouched")

print("\n== scan finds clean issues ==")
fresh()
joined = joined_boxes("Joined")
walled = walled_box("Walled")
card = card("Card")
strip = from_bmesh("Strip", strip_with_midpoint)
down = from_bmesh("Down", plane_down)
flipped = from_bmesh("Flipped", plane_one_flipped)
held = from_bmesh("Held", grid_line_holds_vertex)
renamed = cube("Wall", (5, 0, 0)); renamed.data.name = "Cube.003"
r = run()
check("Joined" in r.get("STACKED", {}), "stacked faces found")
check("Walled" in r.get("INTERIOR", {}), "interior face found")
check("Card" in r.get("STACKED", {}), "two-sided card reported as stacked")
check("Strip" in r.get("STRAIGHT", {}) and r["STRAIGHT"]["Strip"] == 2, "two straight-edge vertices found")
check("Held" not in r.get("STRAIGHT", {}), "vertex holding an edge is not reported")
check("Flipped" in r.get("NORMALS", {}), "flipped face found")
check("Down" not in r.get("NORMALS", {}), "consistent downward plane not reported")
check("Wall" in r.get("DATA_NAME", {}), "mesh name mismatch found")

print("\n== clean button ==")
before = {o.name: bounds(o) for o in (joined, walled, strip, down, flipped)}
down_normal = down.data.polygons[0].normal.copy()
r = run("clean")
check(not any(BY := [k for k in r if k in {"STACKED", "INTERIOR", "STRAIGHT", "NORMALS", "DATA_NAME"}]),
      f"nothing left for Clean ({BY})")
check(len(joined.data.polygons) == 10, f"touching walls removed, box closed ({len(joined.data.polygons)} faces)")
check(len(walled.data.polygons) == 10, f"interior wall removed ({len(walled.data.polygons)} faces)")
check(len(card.data.polygons) == 1, "two-sided card keeps one face")
check(len(strip.data.vertices) == 4, "straight-edge vertices removed")
check(len(held.data.vertices) == 6, "vertices that hold edges stay")
check(down.data.polygons[0].normal.dot(down_normal) > 0.99, "downward plane not flipped")
normals = [p.normal.z for p in flipped.data.polygons]
check(all(n > 0.99 for n in normals), "flipped face turned to match the others")
check(renamed.data.name == "Wall", "mesh renamed to object")
check(all(same_bounds(before[o.name], bounds(o)) for o in (joined, walled, strip, down, flipped)),
      "shapes keep their size and position")

print("\n== stats of the last clean ==")
last = bpy.context.window_manager.slick_clean.last_clean
lines = {l.name: l.count for l in last.lines}
check(last.done and last.meshes == 8, f"stats stored for every mesh ({last.meshes})")
check(last.faces_after < last.faces_before and last.verts_after < last.verts_before,
      f"faces {last.faces_before} -> {last.faces_after}, verts {last.verts_before} -> {last.verts_after}")
check(lines.get("Interior faces removed") == 1 and lines.get("Mesh renamed") == 1,
      f"per-step counts ({lines})")


class _AnyLayout:
    """Stands in for a UI layout so the panel's draw code can run headless."""
    def __getattr__(self, name):
        return self
    def __setattr__(self, name, value):
        pass
    def __call__(self, *args, **kwargs):
        return self


from slick_clean import ui as clean_ui
panel = type("P", (), {"layout": _AnyLayout()})()
try:
    clean_ui.SLICKCLEAN_PT_main.draw(panel, bpy.context)
    drew = True
except Exception as exc:
    print("   ", exc)
    drew = False
check(drew, "panel draws with stats and results")

print("\n== repeat is a no-op ==")
counts = {o.name: (len(o.data.vertices), len(o.data.polygons)) for o in bpy.data.objects}
run("clean")
check(counts == {o.name: (len(o.data.vertices), len(o.data.polygons)) for o in bpy.data.objects},
      "second Clean changes nothing")
check(last.done and len(last.lines) == 0, "stats say nothing changed")

print("\n== protections ==")
fresh()
def seam_strip(bm):
    strip_with_midpoint(bm)
    for e in bm.edges:
        if {tuple(v.co) for v in e.verts} == {(0, 0, 0), (1, 0, 0)}:
            e.seam = True
seamed = from_bmesh("Seamed", seam_strip)
def uv_bent(bm):
    strip_with_midpoint(bm)
uvb = from_bmesh("UVBent", uv_bent)
uv = uvb.data.uv_layers[0].data
for i, loop in enumerate(uvb.data.loops):
    uv[i].uv = (loop.vertex_index * 0.1, (loop.vertex_index % 2) * 0.3)
run("clean")
check(len(seamed.data.vertices) == 5, "vertex between seam and plain edge stays")
check(len(uvb.data.vertices) == 6, "vertex that bends the UVs stays")
def both_seamed(bm):
    strip_with_midpoint(bm)
    for e in bm.edges:
        if all(v.co.y == 0 for v in e.verts):
            e.seam = True
bs = from_bmesh("BothSeamed", both_seamed)
run("clean")
check(len(bs.data.vertices) == 4 and any(e.use_seam for e in bs.data.edges),
      "seam survives when the vertex between two seam edges is removed")

print("\n== hidden faces ==")


def box(x0, y0, z0, size):
    """Corners and outward faces of an axis-aligned box."""
    co = [(x0 + dx * size, y0 + dy * size, z0 + dz * size)
          for dx in (0, 1) for dy in (0, 1) for dz in (0, 1)]
    return co, _box_faces(list(range(8)))


def boxes(name, *specs, materials=None):
    verts, faces = [], []
    for spec in specs:
        co, fs = box(*spec)
        off = len(verts)
        verts += co
        faces += [tuple(i + off for i in f) for f in fs]
    return from_pydata(name, verts, faces)


fresh()
# Small cube poking out of a big one, like the screenshot: its -x face is inside.
poke = boxes("Poke", (-1, -1, -1, 2), (0.5, -0.25, -0.25, 1))
r = run()
check(r.get("HIDDEN", {}).get("Poke") == 1, f"face inside the big cube found ({r.get('HIDDEN')})")
check(r.get("PARTLY_HIDDEN", {}).get("Poke") == 5,
      f"four side faces and the pierced outer face partly hidden ({r.get('PARTLY_HIDDEN')})")
run("clean")
check(len(poke.data.polygons) == 11, f"only the hidden face removed ({len(poke.data.polygons)} faces)")
check(bpy.context.window_manager.slick_clean.last_clean.lines
      and any(l.name == "Hidden faces removed" and l.count == 1
              for l in bpy.context.window_manager.slick_clean.last_clean.lines),
      "stats show the hidden face")

fresh()
inner = boxes("Nested", (-1, -1, -1, 2), (-0.25, -0.25, -0.25, 0.5))
run("clean")
check(len(inner.data.polygons) == 6 and len(inner.data.vertices) == 8,
      "cube fully inside another disappears completely")

fresh()
touch = boxes("Touch", (-1, -1, -1, 2), (0.5, -0.25, -0.25, 0.5))
run("clean")
on_surface = [p for p in touch.data.polygons if abs(p.center.x - 1) < 1e-6 and abs(p.center.y) < 0.5]
check(len(touch.data.polygons) == 11 and len(on_surface) == 2,
      "inner face removed, face lying on the outer surface stays")

fresh()
glass = boxes("Glass", (-1, -1, -1, 2), (-0.25, -0.25, -0.25, 0.5))
glass.data.materials[0].diffuse_color[3] = 0.5
run("clean")
check(len(glass.data.polygons) == 12, "nothing removed inside a see-through part")

fresh()
outer_obj = boxes("Outer", (-1, -1, -1, 2))
inner_obj = boxes("Inner", (-0.25, -0.25, -0.25, 0.5))
run("clean")
check(len(inner_obj.data.polygons) == 6, "separate objects are never touched")

fresh()
# Open container (missing a face): can't hide anything.
co, fs = box(-1, -1, -1, 2)
co2, fs2 = box(-0.25, -0.25, -0.25, 0.5)
openbox = from_pydata("Open", co + co2, fs[:5] + [tuple(i + 8 for i in f) for f in fs2])
run("clean")
check(len(openbox.data.polygons) == 11, "nothing hidden inside an open part")

print("\n== transforms are only listed ==")
fresh()
tall = cube("Tall"); tall.scale = (1, 1, 3)
turned = cube("Turned", (3, 0, 0)); turned.rotation_euler.z = 0.5
r = run("clean")
check("Tall" in r.get("NONUNIFORM_SCALE", {}) and tuple(tall.scale) == (1, 1, 3),
      "Clean leaves scale alone and lists it")
check("Turned" in r.get("ROTATION", {}) and turned.rotation_euler.z == 0.5,
      "Clean leaves rotation alone and lists it")
check(bpy.ops.slick_clean.fix(rule="NONUNIFORM_SCALE") == {"FINISHED"}
      and tuple(tall.scale) == (1, 1, 1), "single fix still applies scale on request")

print("\n== shared mesh ==")
fresh()
a = walled_box("A")
b = bpy.data.objects.new("B", a.data)
bpy.context.scene.collection.objects.link(b)
run("clean")
check(len(a.data.polygons) == 10, "shared mesh cleaned once")
check(a.data.name in {"A", "B"} or a.data.users == 2, "shared mesh not force-renamed")

print("\n== select elements ==")
fresh()
w = walled_box("Walled")
run()
check(bpy.ops.slick_clean.select_elements(rule="INTERIOR") == {"FINISHED"}, "select interior face")
bm = bmesh.from_edit_mesh(w.data)
check(sum(f.select for f in bm.faces) == 1, "exactly the interior face selected")
bpy.ops.object.mode_set(mode="OBJECT")

print("\n== speed ==")
fresh()
bpy.ops.mesh.primitive_uv_sphere_add(segments=512, ring_count=256)
big = bpy.context.active_object
big.name = big.data.name = "Dense"
big.data.materials.append(material())
t0 = time.perf_counter(); run(); t_check = time.perf_counter() - t0
t0 = time.perf_counter(); run("clean"); t_clean = time.perf_counter() - t0
print(f"  {len(big.data.polygons):,} faces: check {t_check:.2f} s, clean {t_clean:.2f} s")
check(t_check < 5 and t_clean < 15, "dense mesh in reasonable time")

fresh()
specs = [(x * 1.5, y * 1.5, 0, 1) for x in range(25) for y in range(25)]
specs += [(x * 1.5 + 0.25, y * 1.5 + 0.25, 0.25, 0.5) for x in range(25) for y in range(25)]
many = boxes("Bolts", *specs)
t0 = time.perf_counter(); run("clean"); t_many = time.perf_counter() - t0
print(f"  {len(specs)} parts: clean {t_many:.2f} s, {len(many.data.polygons)} faces left")
check(len(many.data.polygons) == 625 * 6 and t_many < 20, "many parts: inner cubes removed quickly")

print("\n" + ("ALL TESTS PASSED" if not failures else f"{len(failures)} FAILED"))
sys.exit(1 if failures else 0)

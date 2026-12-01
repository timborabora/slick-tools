"""Runs the rules over a scope and keeps the results."""

import time

import bmesh
import bpy

from . import highlight
from .rules import BY_ID, RULES, SEVERITY_ORDER, MeshCache

# Element indices per rule and object. Kept in memory only: they belong to
# this session's meshes and are rebuilt by every check.
elements = {}
checked_names = []


def scope_objects(context, scope):
    view_layer = context.view_layer
    if scope == "SELECTED":
        objs = list(context.selected_objects)
    elif scope == "VISIBLE":
        objs = [o for o in view_layer.objects if o.visible_get(view_layer=view_layer)]
    else:
        objs = list(view_layer.objects)
    return objs


def ensure_object_mode(context):
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def run(context, objects):
    """Check the objects and store the results on the window manager."""
    start = time.perf_counter()
    found = {}            # rule id -> {obj name: count}
    elements.clear()
    for obj in objects:
        cache = MeshCache(obj.data) if obj.type == "MESH" else None
        try:
            for rule in RULES:
                count, indices = rule.scan(obj, cache)
                if not count:
                    continue
                found.setdefault(rule.id, {})[obj.name] = count
                if indices is not None:
                    elements.setdefault(rule.id, {})[obj.name] = indices
        finally:
            if cache is not None:
                cache.free()

    checked_names[:] = [o.name for o in objects]
    _store(context, found, len(objects), time.perf_counter() - start)
    highlight.rebuild()
    return found


def rerun(context):
    objs = [bpy.data.objects[n] for n in checked_names if n in bpy.data.objects]
    return run(context, objs)


def _store(context, found, n_objects, seconds):
    state = context.window_manager.slick_clean
    keep = {r.rule: (r.expanded, r.highlight) for r in state.results}
    state.results.clear()
    ordered = sorted(found, key=lambda rid: (SEVERITY_ORDER[BY_ID[rid].severity],
                                             [r.id for r in RULES].index(rid)))
    for rule_id in ordered:
        per_object = found[rule_id]
        item = state.results.add()
        item.rule = rule_id
        item.count = sum(per_object.values())
        item.expanded, item.highlight = keep.get(rule_id, (False, False))
        for name in sorted(per_object):
            entry = item.objects.add()
            entry.name = name
            entry.count = per_object[name]
    state.ran = True
    state.objects_checked = n_objects
    state.seconds = seconds
    state.time = time.strftime("%H:%M:%S")


def clear(context):
    state = context.window_manager.slick_clean
    state.results.clear()
    state.ran = False
    elements.clear()
    checked_names.clear()
    highlight.rebuild()


def clean(context, objects):
    """Run the Clean button on these objects, then check them again."""
    from .cleaner import clean_objects
    ensure_object_mode(context)
    report = clean_objects(context, list(objects))
    _store_clean(context, report)
    run(context, list(objects))
    return report


def _store_clean(context, report):
    last = context.window_manager.slick_clean.last_clean
    last.done = True
    last.meshes = report.meshes
    last.faces_before, last.faces_after = report.faces_before, report.faces_after
    last.verts_before, last.verts_after = report.verts_before, report.verts_after
    last.tris_before, last.tris_after = report.tris_before, report.tris_after
    last.seconds = report.seconds
    last.time = time.strftime("%H:%M:%S")
    last.lines.clear()
    for label, count in report.lines():
        line = last.lines.add()
        line.name, line.count = label, count


def clear_clean(context):
    last = context.window_manager.slick_clean.last_clean
    last.done = False
    last.lines.clear()


def fix(context, rule_ids, obj_name=None):
    """Fix the given rules (on one object, or on all affected ones)."""
    ensure_object_mode(context)
    state = context.window_manager.slick_clean
    fixed, errors = 0, []
    done_meshes = set()
    for item in list(state.results):
        if item.rule not in rule_ids:
            continue
        rule = BY_ID[item.rule]
        if rule.fix is None:
            continue
        for entry in item.objects:
            if obj_name and entry.name != obj_name:
                continue
            obj = bpy.data.objects.get(entry.name)
            if obj is None:
                continue
            # Geometry fixes change the mesh, so a shared mesh is fixed once.
            if rule.domain and obj.data is not None:
                key = (rule.id, obj.data.name)
                if key in done_meshes:
                    continue
                done_meshes.add(key)
            error = rule.fix(context, obj)
            if error:
                errors.append(f"{obj.name}: {error}")
            else:
                fixed += 1
    rerun(context)
    return fixed, errors


def select_objects(context, rule_id, obj_name=None):
    ensure_object_mode(context)
    state = context.window_manager.slick_clean
    names = []
    for item in state.results:
        if item.rule == rule_id:
            names = [e.name for e in item.objects if not obj_name or e.name == obj_name]
    view_layer = context.view_layer
    in_layer = set(view_layer.objects)
    for o in context.selected_objects:
        o.select_set(False)
    picked = []
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is None or obj not in in_layer:
            continue
        obj.hide_set(False, view_layer=view_layer)
        obj.select_set(True)
        picked.append(obj)
    if picked:
        view_layer.objects.active = picked[0]
    return picked


_SELECT_MODE = {"VERT": {"VERT"}, "EDGE": {"EDGE"}, "FACE": {"FACE"}}


def select_elements(context, rule_id, obj_name=None):
    """Enter Edit Mode with exactly the affected vertices, edges or faces selected."""
    rule = BY_ID[rule_id]
    per_object = elements.get(rule_id, {})
    if obj_name:
        per_object = {k: v for k, v in per_object.items() if k == obj_name}
    picked = [o for o in select_objects(context, rule_id, obj_name)
              if o.name in per_object and o.type == "MESH"]
    if not picked:
        return 0
    for o in context.selected_objects:
        if o not in picked:
            o.select_set(False)
    context.view_layer.objects.active = picked[0]
    bpy.ops.object.mode_set(mode="EDIT")
    total = 0
    for obj in picked:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.select_mode = _SELECT_MODE[rule.domain]
        for seq in (bm.verts, bm.edges, bm.faces):
            for elem in seq:
                elem.select = False
        seq = {"VERT": bm.verts, "EDGE": bm.edges, "FACE": bm.faces}[rule.domain]
        seq.ensure_lookup_table()
        for i in per_object[obj.name]:
            if i < len(seq):
                seq[int(i)].select = True
                total += 1
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    context.tool_settings.mesh_select_mode = (rule.domain == "VERT", rule.domain == "EDGE",
                                              rule.domain == "FACE")
    return total

"""Pre-export checks: catch the usual mistakes before a file reaches the engine."""

import bpy
import numpy as np

from . import core
from .formats import FORMATS

# Check id -> (label shown in the options, can it be fixed automatically?)
CHECKS = {
    "DATA_NAME": ("Mesh name matches object", True),
    "SCALE": ("Scale applied", True),
    "ROTATION": ("Rotation applied", True),
    "UVS": ("Has UV map", False),
    "NGONS": ("No n-gons", False),
    "EMPTY_SLOTS": ("No empty material slots", True),
}

_GEOMETRY = {"MESH", "CURVE", "SURFACE", "FONT", "META"}


class Issue:
    def __init__(self, kind, obj_name, text):
        self.kind = kind
        self.obj_name = obj_name
        self.text = text


def _objects_to_check(context, objects, settings):
    """Exactly the objects that would end up in the exported files."""
    view_layer = context.view_layer
    in_layer = set(view_layer.objects)
    seen, result = set(), []
    for asset in core.collect_assets(objects, settings):
        for obj in asset.objects:
            if obj in seen or obj not in in_layer:
                continue
            if not settings.include_hidden and not obj.visible_get(view_layer=view_layer):
                continue
            seen.add(obj)
            result.append(obj)
    return result


def run(context, objects, settings):
    enabled = {key for key in CHECKS if getattr(settings, "check_" + key.lower())}
    issues = []
    for obj in _objects_to_check(context, objects, settings):
        issues.extend(_check_object(obj, enabled))
    issues.extend(_check_file_names(objects, settings))
    return issues


def _check_object(obj, enabled):
    out = []
    data = obj.data
    if obj.type not in _GEOMETRY | {"ARMATURE"}:
        return out  # lights, cameras and empties are rotated on purpose

    if "DATA_NAME" in enabled and data is not None and obj.type in _GEOMETRY | {"ARMATURE"}:
        if data.name != obj.name:
            kind_name = "Mesh" if obj.type == "MESH" else "Data"
            out.append(Issue("DATA_NAME", obj.name, f"{kind_name} is called “{data.name}”"))

    if "SCALE" in enabled:
        scale = obj.scale
        if any(abs(v - 1.0) > 1e-4 for v in scale):
            flipped = " (negative, flips normals)" if any(v < 0 for v in scale) else ""
            out.append(Issue("SCALE", obj.name,
                             f"Scale {scale.x:.3g}, {scale.y:.3g}, {scale.z:.3g}{flipped}"))

    if "ROTATION" in enabled:
        angle = obj.matrix_basis.to_quaternion().angle
        if angle > 1e-5:
            out.append(Issue("ROTATION", obj.name, f"Rotated by {angle * 57.2958:.1f}°"))

    if obj.type != "MESH":
        return out

    if "UVS" in enabled and len(data.uv_layers) == 0 and len(data.polygons):
        out.append(Issue("UVS", obj.name, "No UV map"))

    if "NGONS" in enabled and len(data.polygons):
        sizes = np.empty(len(data.polygons), dtype=np.int32)
        data.polygons.foreach_get("loop_total", sizes)
        count = int((sizes > 4).sum())
        if count:
            out.append(Issue("NGONS", obj.name, f"{count} n-gon{'s' if count != 1 else ''}"))

    if "EMPTY_SLOTS" in enabled:
        empty = [i for i, slot in enumerate(obj.material_slots) if slot.material is None]
        if empty:
            out.append(Issue("EMPTY_SLOTS", obj.name,
                             f"{len(empty)} empty material slot{'s' if len(empty) != 1 else ''}"))
    return out


def _check_file_names(objects, settings):
    """Two assets that would write the same file overwrite each other."""
    fmt = FORMATS[settings.file_format]
    owners = {}
    out = []
    for asset in core.collect_assets(objects, settings):
        name = core.file_name(asset, fmt.ext).lower()
        if name in owners:
            out.append(Issue("FILE_CLASH", asset.name,
                             f"Same file name as “{owners[name]}”"))
        else:
            owners[name] = asset.name
    return out


# --------------------------------------------------------------------------
# Fixes
# --------------------------------------------------------------------------

def can_fix(kind):
    return CHECKS.get(kind, ("", False))[1]


def fix(context, kind, obj):
    """Fix one issue. Returns an error text, or "" when it worked."""
    if kind == "DATA_NAME":
        data = obj.data
        if data.users > 1:
            return f"“{data.name}” is shared by {data.users} objects"
        if hasattr(data, "rename"):
            data.rename(obj.name, mode="ALWAYS")
        else:
            data.name = obj.name
        return ""

    if kind in {"SCALE", "ROTATION"}:
        if obj.data is not None and obj.data.users > 1:
            return "Mesh is shared with other objects"
        return _apply_transform(context, obj, scale=kind == "SCALE", rotation=kind == "ROTATION")

    if kind == "EMPTY_SLOTS":
        return _remove_empty_slots(obj)

    return "No automatic fix"


def _apply_transform(context, obj, scale, rotation):
    view_layer = context.view_layer
    if obj not in set(view_layer.objects):
        return "Not in the current view layer"
    selected = list(context.selected_objects)
    active = view_layer.objects.active
    hidden = obj.hide_get(view_layer=view_layer)
    try:
        if hidden:
            obj.hide_set(False, view_layer=view_layer)
        for o in selected:
            o.select_set(False)
        obj.select_set(True)
        view_layer.objects.active = obj
        with context.temp_override(selected_editable_objects=[obj], active_object=obj, object=obj):
            bpy.ops.object.transform_apply(location=False, rotation=rotation, scale=scale,
                                           properties=False)
        return ""
    except RuntimeError as exc:
        return str(exc).strip().splitlines()[-1]
    finally:
        obj.select_set(False)
        for o in selected:
            try:
                o.select_set(True)
            except (RuntimeError, ReferenceError):
                pass
        view_layer.objects.active = active
        if hidden:
            obj.hide_set(True, view_layer=view_layer)


def _remove_empty_slots(obj):
    if obj.type != "MESH":
        return "Only meshes are supported"
    mesh = obj.data
    used = set()
    if len(mesh.polygons):
        idx = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("material_index", idx)
        used = set(np.unique(idx).tolist())
    if all(slot.material is None for slot in obj.material_slots):
        mesh.materials.clear()  # nothing assigned anywhere, so nothing can change
        return ""
    skipped = 0
    # Walk backwards so slot indices stay valid while removing.
    for i in reversed(range(len(obj.material_slots))):
        if obj.material_slots[i].material is not None:
            continue
        if i in used:
            skipped += 1
            continue
        with bpy.context.temp_override(object=obj, active_object=obj):
            obj.active_material_index = i
            bpy.ops.object.material_slot_remove()
    if skipped:
        return f"{skipped} empty slot(s) still have faces assigned"
    return ""

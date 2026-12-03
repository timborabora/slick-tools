"""Asset grouping, change detection and the export loop."""

import datetime
import hashlib
import json
import os
import re

import bpy
import numpy as np
from mathutils import Vector

from . import presets
from .formats import FORMATS, NEVER_FROM_PRESET

MANIFEST_NAME = "slick_manifest.json"
MANIFEST_VERSION = 1


# --------------------------------------------------------------------------
# Grouping the selection into assets
# --------------------------------------------------------------------------

class Asset:
    def __init__(self, name, root, objects):
        self.name = name          # used for the file name
        self.root = root          # object that gets moved (None in collection mode)
        self.objects = objects    # everything that goes into the file


def find_roots(objects):
    """Objects that have no selected ancestor."""
    chosen = set(objects)
    roots = []
    for obj in objects:
        parent = obj.parent
        while parent is not None and parent not in chosen:
            parent = parent.parent
        if parent is None:
            roots.append(obj)
    return roots


def top_root(obj):
    while obj.parent is not None:
        obj = obj.parent
    return obj


def collect_assets(objects, settings):
    mode = settings.mode
    if mode == "OBJECTS":
        return [Asset(o.name, o, [o]) for o in objects]

    if mode == "COLLECTION":
        assets, seen = [], set()
        for obj in objects:
            coll = next((c for c in obj.users_collection
                         if c is not bpy.context.scene.collection), None)
            if coll is None or coll.name in seen:
                continue
            seen.add(coll.name)
            members = [o for o in coll.all_objects]
            assets.append(Asset(coll.name, None, members))
        return assets

    # HIERARCHY
    candidates = objects
    if settings.expand_to_top_root:
        candidates = list(dict.fromkeys(top_root(o) for o in objects))
    assets = []
    for root in find_roots(candidates):
        assets.append(Asset(root.name, root, [root, *root.children_recursive]))
    return assets


# --------------------------------------------------------------------------
# File names
# --------------------------------------------------------------------------

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                     *(f"LPT{i}" for i in range(1, 10))}


def safe_name(text):
    text = _BAD_CHARS.sub("_", text).strip(" .")[:200]
    if text.split(".")[0].upper() in _WINDOWS_RESERVED:
        text = "_" + text
    return text or "asset"


def file_name(asset, fmt_ext):
    return safe_name(asset.name) + fmt_ext


# --------------------------------------------------------------------------
# Change detection
# --------------------------------------------------------------------------

_ATTR_LAYOUT = {
    # data_type: (property, components, numpy dtype)
    "FLOAT": ("value", 1, np.float32),
    "INT": ("value", 1, np.int32),
    "INT8": ("value", 1, np.int8),
    "BOOLEAN": ("value", 1, np.bool_),
    "FLOAT_VECTOR": ("vector", 3, np.float32),
    "FLOAT2": ("vector", 2, np.float32),
    "INT32_2D": ("value", 2, np.int32),
    "FLOAT_COLOR": ("color", 4, np.float32),
    "BYTE_COLOR": ("color", 4, np.float32),
    "QUATERNION": ("value", 4, np.float32),
    "FLOAT4X4": ("value", 16, np.float32),
}


def _read_collection(coll, prop, count, dtype):
    arr = np.empty(count, dtype=dtype)
    try:
        coll.foreach_get(prop, arr)
    except (TypeError, RuntimeError):
        values = [0] * count
        coll.foreach_get(prop, values)
        arr = np.asarray(values, dtype=dtype)
    return arr


def _steady(values):
    """Round floats to 0.01 mm so tiny float noise from modifiers never counts as a change."""
    if values.dtype.kind == "f":
        return np.round(values.astype(np.float64), 5)
    return values


def _hash_mesh(h, mesh):
    h.update(b"mesh")
    h.update(np.array([len(mesh.vertices), len(mesh.polygons), len(mesh.loops)]).tobytes())
    if mesh.loops:
        h.update(_read_collection(mesh.loops, "vertex_index", len(mesh.loops), np.int32).tobytes())
    if mesh.polygons:
        h.update(_read_collection(mesh.polygons, "loop_total", len(mesh.polygons), np.int32).tobytes())
    for attr in sorted(mesh.attributes, key=lambda a: a.name):
        if attr.name.startswith("."):
            continue  # Blender's own selection and hide flags never reach the file
        layout = _ATTR_LAYOUT.get(attr.data_type)
        h.update(f"{attr.name}:{attr.domain}:{attr.data_type}".encode())
        if layout is None or not len(attr.data):
            continue
        prop, comps, dtype = layout
        values = _read_collection(attr.data, prop, len(attr.data) * comps, dtype)
        h.update(_steady(values).tobytes())


def _fcurves(action, anim_data):
    """F-curves of an action, for both slotted (4.4+) and legacy actions."""
    if action is None:
        return []
    slot = getattr(anim_data, "action_slot", None)
    if slot is not None:
        try:
            from bpy_extras.anim_utils import action_get_channelbag_for_slot
            bag = action_get_channelbag_for_slot(action, slot)
            return list(bag.fcurves) if bag else []
        except ImportError:
            pass
    return list(getattr(action, "fcurves", []))


def _hash_animation(h, obj):
    ad = obj.animation_data
    if ad is None:
        return
    for fc in _fcurves(ad.action, ad):
        h.update(f"{fc.data_path}[{fc.array_index}]".encode())
        n = len(fc.keyframe_points)
        if n:
            h.update(_read_collection(fc.keyframe_points, "co", n * 2, np.float32).tobytes())


def location_is_animated(obj):
    ad = obj.animation_data
    if ad is None:
        return False
    curves = _fcurves(ad.action, ad) + list(ad.drivers)
    return any(fc.data_path == "location" for fc in curves)


def asset_hash(asset, depsgraph, extra):
    """Fingerprint of everything that ends up in the exported file."""
    h = hashlib.blake2b(digest_size=16)
    h.update(extra.encode())
    base = asset.root.matrix_world.inverted_safe() if asset.root else None
    if asset.root is not None:
        # Position is reset on export, so only rotation and scale of the root count.
        h.update(np.array(asset.root.matrix_world.to_3x3(), dtype=np.float32).tobytes())

    for obj in sorted(asset.objects, key=lambda o: o.name):
        h.update(f"{obj.name}|{obj.type}|{obj.parent.name if obj.parent else ''}".encode())
        mat = base @ obj.matrix_world if base is not None else obj.matrix_world
        h.update(np.array(mat, dtype=np.float32).tobytes())
        h.update("|".join(s.material.name if s.material else "" for s in obj.material_slots).encode())
        _hash_animation(h, obj)

        if obj.type == "ARMATURE":
            for bone in obj.data.bones:
                h.update(bone.name.encode())
                h.update(np.array(bone.matrix_local, dtype=np.float32).tobytes())
                h.update(np.array([bone.length], dtype=np.float32).tobytes())
            continue

        if obj.type in {"MESH", "CURVE", "SURFACE", "FONT", "META", "CURVES",
                        "POINTCLOUD", "GREASEPENCIL"}:
            evaluated = obj.evaluated_get(depsgraph)
            try:
                mesh = evaluated.to_mesh()
            except RuntimeError:
                mesh = None
            if mesh is not None:
                _hash_mesh(h, mesh)
                evaluated.to_mesh_clear()
        elif obj.type == "EMPTY":
            h.update(f"{obj.empty_display_type}{obj.empty_display_size}".encode())
    return h.hexdigest()


def load_manifest(settings, folder):
    """What was exported to this folder before. Kept inside the .blend, so nothing
    extra lands in the export folder (a Unity or Unreal project, say)."""
    try:
        data = json.loads(settings.export_log or "{}")
    except ValueError:
        data = {}
    assets = data.get(settings.directory)
    if isinstance(assets, dict):
        return {"version": MANIFEST_VERSION, "assets": assets}

    # Older versions wrote slick_manifest.json into the export folder: take it over once.
    legacy = os.path.join(folder, MANIFEST_NAME)
    try:
        with open(legacy, encoding="utf-8") as fh:
            old = json.load(fh)
        os.remove(legacy)
        if isinstance(old, dict) and isinstance(old.get("assets"), dict):
            return {"version": MANIFEST_VERSION, "assets": old["assets"]}
    except (OSError, ValueError):
        pass
    return {"version": MANIFEST_VERSION, "assets": {}}


def save_manifest(settings, manifest):
    try:
        data = json.loads(settings.export_log or "{}")
    except ValueError:
        data = {}
    data[settings.directory] = manifest["assets"]
    settings.export_log = json.dumps(data, sort_keys=True)


# --------------------------------------------------------------------------
# Moving to the origin
# --------------------------------------------------------------------------

def pivot_point(asset, pivot):
    if asset.root is None or pivot == "NONE":
        return None
    if pivot == "ORIGIN":
        return asset.root.matrix_world.translation.copy()

    corners = []
    for obj in asset.objects:
        if obj.type in {"EMPTY", "LIGHT", "CAMERA", "SPEAKER", "LIGHT_PROBE"}:
            continue
        corners.extend(obj.matrix_world @ Vector(c) for c in obj.bound_box)
    if not corners:
        return asset.root.matrix_world.translation.copy()
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    return Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))


def shift_root(root, world_offset):
    """Move a root by a world-space offset through its location only."""
    if root.parent is not None:
        parent_space = (root.parent.matrix_world @ root.matrix_parent_inverse).to_3x3()
        local = parent_space.inverted_safe() @ world_offset
    else:
        local = world_offset
    root.location = root.location - local


# --------------------------------------------------------------------------
# Export loop
# --------------------------------------------------------------------------

class Report:
    def __init__(self):
        self.exported = []
        self.skipped = []
        self.failed = []     # (name, reason)
        self.warnings = []

    def summary(self):
        parts = [f"{len(self.exported)} exported"]
        if self.skipped:
            parts.append(f"{len(self.skipped)} unchanged")
        if self.failed:
            parts.append(f"{len(self.failed)} failed")
        return ", ".join(parts)


def build_operator_args(fmt, preset_settings):
    allowed = fmt.property_names()
    args = {k: v for k, v in preset_settings.items()
            if k in allowed and k not in NEVER_FROM_PRESET}
    for key, value in fmt.forced.items():
        if key in allowed:
            args[key] = value
    args[fmt.selection_kw] = True
    return args


def export_assets(context, objects, settings, report):
    fmt = FORMATS[settings.file_format]
    if not fmt.available():
        raise RuntimeError(f"The {fmt.label} exporter is not available in this Blender build")

    folder = bpy.path.abspath(settings.directory)
    if not folder or (settings.directory.startswith("//") and not bpy.data.filepath):
        raise RuntimeError("Save the .blend first or choose an absolute export folder")
    folder = os.path.normpath(folder)
    os.makedirs(folder, exist_ok=True)

    preset_path = presets.resolve(settings.file_format, settings.preset)
    if settings.preset not in ("", presets.NONE_ID) and preset_path is None:
        raise RuntimeError(f"Preset '{settings.preset}' not found on this machine")
    preset_settings = presets.read_preset(preset_path)
    op_args = build_operator_args(fmt, preset_settings)
    ext = fmt.extension(op_args)
    operator = fmt.operator()

    assets = collect_assets(objects, settings)
    if not assets:
        return assets

    extra = "|".join([fmt.key, settings.preset, presets.preset_fingerprint(preset_path),
                      settings.mode, settings.pivot, str(settings.include_hidden)])
    manifest = load_manifest(settings, folder)
    view_layer = context.view_layer

    # Remember the scene state so it can be put back no matter what happens.
    prev_mode = context.mode
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    prev_selected = list(context.selected_objects)
    prev_active = view_layer.objects.active
    depsgraph = context.evaluated_depsgraph_get()

    try:
        for asset in assets:
            target = os.path.join(folder, file_name(asset, ext))
            rel = os.path.basename(target)
            try:
                digest = asset_hash(asset, depsgraph, extra)
            except Exception as exc:  # hashing must never block an export
                digest = None
                report.warnings.append(f"{asset.name}: could not fingerprint ({exc})")

            entry = manifest["assets"].get(rel)
            if (settings.only_changed and digest and entry
                    and entry.get("hash") == digest and os.path.isfile(target)):
                report.skipped.append(asset.name)
                continue

            ok, reason = _export_one(context, operator, op_args, asset, target, settings, report)
            if ok:
                report.exported.append(asset.name)
                manifest["assets"][rel] = {
                    "hash": digest,
                    "objects": sorted(o.name for o in asset.objects),
                    "format": fmt.key,
                    "preset": settings.preset,
                    "exported": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                }
            else:
                report.failed.append((asset.name, reason))
    finally:
        for obj in view_layer.objects:
            obj.select_set(False)
        for obj in prev_selected:
            try:
                obj.select_set(True)
            except (RuntimeError, ReferenceError):
                pass
        view_layer.objects.active = prev_active
        if prev_mode.startswith("EDIT") and prev_active is not None:
            try:
                bpy.ops.object.mode_set(mode="EDIT")
            except RuntimeError:
                pass
        save_manifest(settings, manifest)
    return assets


def _export_one(context, operator, op_args, asset, target, settings, report):
    view_layer = context.view_layer
    in_layer = set(view_layer.objects)
    objects = [o for o in asset.objects if o in in_layer]
    missing = len(asset.objects) - len(objects)
    if missing:
        report.warnings.append(f"{asset.name}: {missing} object(s) not in view layer, left out")

    unhidden = []
    if settings.include_hidden:
        for obj in objects:
            if obj.hide_get(view_layer=view_layer):
                obj.hide_set(False, view_layer=view_layer)
                unhidden.append(obj)
    else:
        objects = [o for o in objects if o.visible_get(view_layer=view_layer)]
    if not objects:
        return False, "nothing visible to export"

    root = asset.root
    saved_location = None
    pivot = pivot_point(asset, settings.pivot)
    if pivot is not None and location_is_animated(root):
        report.warnings.append(f"{asset.name}: location is animated, exported in place")
        pivot = None

    try:
        if pivot is not None:
            saved_location = root.location.copy()
            shift_root(root, pivot)
            view_layer.update()

        for obj in view_layer.objects:
            obj.select_set(False)
        for obj in objects:
            obj.select_set(True)
        view_layer.objects.active = root if root in objects else objects[0]

        result = operator("EXEC_DEFAULT", filepath=target, **op_args)
        if "FINISHED" not in result:
            return False, "exporter was cancelled"
        return True, ""
    except Exception as exc:
        return False, str(exc).strip().splitlines()[-1] if str(exc).strip() else type(exc).__name__
    finally:
        if saved_location is not None:
            root.location = saved_location
        for obj in unhidden:
            obj.hide_set(True, view_layer=view_layer)
        view_layer.update()

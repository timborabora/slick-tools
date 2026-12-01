"""Write one low and one high FBX for Marmoset Toolbag or Substance Painter."""

import os
import re

import bpy

from . import explode

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

FBX_COMMON = dict(
    use_selection=True,
    use_visible=False,
    use_active_collection=False,
    object_types={"MESH", "OTHER"},  # OTHER: curves, text and metaballs as meshes
    use_mesh_modifiers=True,
    mesh_smooth_type="FACE",
    apply_unit_scale=True,
    add_leaf_bones=False,
    bake_anim=False,
    use_custom_props=False,
    path_mode="AUTO",
    embed_textures=False,
    batch_mode="OFF",
)


def safe_name(text):
    return _BAD_CHARS.sub("_", text).strip(" .") or "bake"


def file_paths(settings):
    folder = os.path.normpath(bpy.path.abspath(settings.directory))
    base = safe_name(settings.file_name or
                     bpy.path.display_name_from_filepath(bpy.data.filepath) or "bake")
    return folder, os.path.join(folder, base + "_low.fbx"), os.path.join(folder, base + "_high.fbx")


def export(context, pairs, settings, layout_pairs=None):
    """Returns (low path, high path, low count, high count, notes).

    layout_pairs: every pair in the scene, so a temporary explode knows where the
    whole assembly is. Defaults to the exported pairs.
    """
    complete = [p for p in pairs if p.complete]
    if not complete:
        raise RuntimeError("No complete low/high pairs to export")
    if settings.directory.startswith("//") and not bpy.data.filepath:
        raise RuntimeError("Save the .blend first or choose an absolute folder")
    folder, low_path, high_path = file_paths(settings)
    os.makedirs(folder, exist_ok=True)

    lows = [o for p in complete for o in p.lows]
    highs = [o for p in complete for o in p.highs]
    notes = []

    view_layer = context.view_layer
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    in_layer = set(view_layer.objects)
    missing = [o.name for o in lows + highs if o not in in_layer]
    if missing:
        notes.append(f"{len(missing)} object(s) not in this view layer, left out")

    selected = list(context.selected_objects)
    active = view_layer.objects.active
    unhidden = []
    temp_explode = settings.explode_on_export and not context.scene.slick_bake.exploded
    try:
        for obj in lows + highs:
            if obj in in_layer and obj.hide_get(view_layer=view_layer):
                obj.hide_set(False, view_layer=view_layer)
                unhidden.append(obj)
        if temp_explode:
            explode.explode(context.scene, layout_pairs or complete)
            view_layer.update()

        _write(context, [o for o in lows if o in in_layer], low_path,
               dict(FBX_COMMON, use_triangles=settings.triangulate_low,
                    use_tspace=settings.triangulate_low))
        _write(context, [o for o in highs if o in in_layer], high_path,
               dict(FBX_COMMON, use_triangles=False, use_tspace=False))
    finally:
        if temp_explode:
            explode.restore(context.scene)
        for obj in unhidden:
            obj.hide_set(True, view_layer=view_layer)
        for obj in view_layer.objects:
            obj.select_set(False)
        for obj in selected:
            try:
                obj.select_set(True)
            except (RuntimeError, ReferenceError):
                pass
        view_layer.objects.active = active
        view_layer.update()
    return low_path, high_path, len(lows), len(highs), notes


def _write(context, objects, path, options):
    view_layer = context.view_layer
    for obj in view_layer.objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    view_layer.objects.active = objects[0] if objects else None
    result = bpy.ops.export_scene.fbx("EXEC_DEFAULT", filepath=path, **options)
    if "FINISHED" not in result:
        raise RuntimeError(f"FBX export of {os.path.basename(path)} was cancelled")

"""Settings stored inside the .blend file, so every workstation sees the same setup."""

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       PointerProperty, StringProperty)

from . import formats, presets


# Blender keeps pointers to the strings of dynamic enum items. If a list is rebuilt
# and the old one is freed, menus briefly show garbage text. Every list is kept for
# good, and the same content always returns the very same list.
_ITEM_CACHE = {}


def _stable(items):
    key = tuple(items)
    cached = _ITEM_CACHE.get(key)
    if cached is None:
        cached = _ITEM_CACHE[key] = list(items)
    return cached


def _preset_items(self, context):
    items = [(presets.NONE_ID, "Exporter defaults", "Use the exporter's own defaults", "", 0)]
    for i, (pid, label, path) in enumerate(presets.list_presets(self.file_format), start=1):
        items.append((pid, label, path, "", i))
    return _stable(items)


def _preset_get(self):
    current = self.preset or presets.NONE_ID
    for item in _preset_items(self, bpy.context):
        if item[0] == current:
            return item[4]
    return 0


def _preset_set(self, value):
    for item in _preset_items(self, bpy.context):
        if item[4] == value:
            self.preset = item[0]
            return


def _format_changed(self, context):
    self.preset = presets.NONE_ID


class SLICK_ExportedObject(bpy.types.PropertyGroup):
    obj: PointerProperty(type=bpy.types.Object)


class SLICK_ExportSettings(bpy.types.PropertyGroup):
    file_format: EnumProperty(
        name="Format", items=formats.enum_items(), default="FBX", update=_format_changed)
    preset: StringProperty(name="Preset name", default=presets.NONE_ID)
    preset_choice: EnumProperty(
        name="Preset", description="Export preset to use",
        items=_preset_items, get=_preset_get, set=_preset_set)
    directory: StringProperty(
        name="Folder", subtype="DIR_PATH", default="//export/",
        description="Export folder. Paths starting with // are relative to the .blend file")
    mode: EnumProperty(
        name="Group", default="HIERARCHY",
        items=[
            ("HIERARCHY", "Hierarchy", "Each top parent with all its children becomes one file"),
            ("OBJECTS", "Objects", "Every selected object becomes its own file"),
            ("COLLECTION", "Collection", "Every collection of the selection becomes one file"),
        ])
    pivot: EnumProperty(
        name="Pivot", default="NONE",
        items=[
            ("NONE", "Keep position", "Export at the current world position"),
            ("ORIGIN", "Object origin", "The root's origin lands on 0,0,0"),
            ("BOTTOM", "Bottom center", "The bottom center of the bounding box lands on 0,0,0"),
        ])
    only_changed: BoolProperty(
        name="Only changed", default=True,
        description="Skip assets that have not changed since their last export")
    include_hidden: BoolProperty(
        name="Include hidden children", default=False,
        description="Also export children hidden in the viewport, e.g. collision meshes")
    expand_to_top_root: BoolProperty(
        name="Expand to top parent", default=True,
        description="If only a child is selected, export the whole hierarchy it belongs to")
    last_export: CollectionProperty(type=SLICK_ExportedObject)
    export_log: StringProperty(
        options={"HIDDEN"},
        description="Fingerprints of exported assets per folder, for Only changed")
    clean_before_export: BoolProperty(
        name="Clean before export", default=True,
        description="Press Slick CLEAN's Clean button for these assets before exporting. "
                    "Only changes that never alter how an asset looks")
    stop_on_errors: BoolProperty(
        name="Stop on errors", default=True,
        description="Stop the export when Slick CLEAN still finds errors, "
                    "like a missing UV map or negative scale")


classes = (SLICK_ExportedObject, SLICK_ExportSettings)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.slick_export = PointerProperty(type=SLICK_ExportSettings)


def unregister():
    del bpy.types.Scene.slick_export
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

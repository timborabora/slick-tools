"""Settings stored inside the .blend file, so every workstation sees the same setup."""

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       PointerProperty, StringProperty)

from . import formats, presets


def _preset_items(self, context):
    items = [(presets.NONE_ID, "Exporter defaults", "Use the exporter's own defaults", "", 0)]
    for i, (pid, label, path) in enumerate(presets.list_presets(self.file_format), start=1):
        items.append((pid, label, path, "", i))
    # Blender needs these strings to stay alive while the menu is open.
    _preset_items.keep = items
    return items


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

    show_checks: BoolProperty(name="Show rules", default=False)
    check_before_export: BoolProperty(
        name="Check before export", default=True,
        description="Run the checks first and stop the export if something is wrong")
    check_data_name: BoolProperty(
        name="Mesh name matches object", default=True,
        description="The mesh (object data) must have exactly the same name as its object")
    check_scale: BoolProperty(name="Scale applied", default=True,
                              description="Scale must be 1, 1, 1")
    check_rotation: BoolProperty(name="Rotation applied", default=True,
                                 description="Rotation must be 0, 0, 0")
    check_uvs: BoolProperty(name="Has UV map", default=True,
                            description="Every mesh needs at least one UV map")
    check_ngons: BoolProperty(name="No n-gons", default=False,
                              description="Faces with more than 4 corners")
    check_empty_slots: BoolProperty(name="No empty material slots", default=True,
                                    description="Material slots without a material")


class SLICK_Issue(bpy.types.PropertyGroup):
    kind: StringProperty()
    obj_name: StringProperty()
    text: StringProperty()


class SLICK_CheckState(bpy.types.PropertyGroup):
    """Last check result. Lives on the window manager, so it is never saved."""
    issues: CollectionProperty(type=SLICK_Issue)
    ran: BoolProperty(default=False)
    checked: bpy.props.IntProperty(default=0)


classes = (SLICK_ExportedObject, SLICK_ExportSettings, SLICK_Issue, SLICK_CheckState)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.slick_export = PointerProperty(type=SLICK_ExportSettings)
    bpy.types.WindowManager.slick_check = PointerProperty(type=SLICK_CheckState)


def unregister():
    del bpy.types.WindowManager.slick_check
    del bpy.types.Scene.slick_export
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

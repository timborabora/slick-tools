import os
import tomllib

import bpy

from . import core


def _read_version():
    path = os.path.join(os.path.dirname(__file__), "blender_manifest.toml")
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh).get("version", "")
    except (OSError, tomllib.TOMLDecodeError):
        return ""


VERSION = _read_version()


class SLICK_PT_export(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Slick Export"
    bl_label = "Slick Export"

    def draw(self, context):
        s = context.scene.slick_export
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False

        row = layout.box().row()
        row.label(text="Slick Export")
        version = row.row(align=True)
        version.alignment = "RIGHT"
        version.label(text=f"v{VERSION}" if VERSION else "")
        version.operator("slick.check_updates", text="", icon="INTERNET", emboss=False)

        col = _section(layout, "Output", "EXPORT")
        if col:
            _field(col, "Format", s, "file_format")
            _field(col, "Preset", s, "preset_choice", "slick.refresh_presets", "FILE_REFRESH")
            _field(col, "Folder", s, "directory", "slick.open_folder", "FILEBROWSER")

        col = _section(layout, "Assets", "OBJECT_DATA")
        if col:
            _field(col, "Group", s, "mode")
            _field(col, "Pivot", s, "pivot")

        col = _section(layout, "Options", "PREFERENCES")
        if col:
            col.prop(s, "only_changed")
            if s.mode == "HIERARCHY":
                col.prop(s, "expand_to_top_root")
            if s.mode != "OBJECTS":
                col.prop(s, "include_hidden")

        layout.separator(factor=SECTION_GAP * 1.5)
        count = _asset_count(context, s)
        big = layout.column(align=True)
        big.scale_y = 1.5
        label = f"Export {count} Asset{'s' if count != 1 else ''}" if count else "Export Selected"
        big.operator("slick.export", text=label, icon="EXPORT")
        remembered = sum(1 for i in s.last_export if i.obj)
        row = layout.row()
        row.operator("slick.reexport", text=f"Re-Export Last ({remembered})" if remembered
                     else "Re-Export Last", icon="FILE_REFRESH")


LABEL_WIDTH = 0.28
SECTION_GAP = 1.5
def _section(layout, title, icon):
    """A collapsible section with its own highlighted header bar.

    Returns the body column, or None while the section is folded.
    """
    layout.separator(factor=SECTION_GAP)
    header, body = layout.panel(f"slick_export_{title.lower()}", default_closed=False)
    header.label(text=title, icon=icon)
    return body.column() if body is not None else None


def _field(col, label, data, prop, op=None, icon=None, expand=False):
    """Label on the left, value filling the rest of the row."""
    split = col.split(factor=LABEL_WIDTH, align=True)
    split.label(text=label)
    row = split.row(align=True)
    row.prop(data, prop, text="", expand=expand)
    if op:
        row.operator(op, text="", icon=icon)


def _asset_count(context, settings):
    selected = context.selected_objects
    if not selected or len(selected) > 2000:
        return 0  # keep redraws cheap on huge selections
    return len(core.collect_assets(selected, settings))


class SLICK_AddonPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    extra_preset_dir: bpy.props.StringProperty(
        name="Shared preset folder", subtype="DIR_PATH",
        description=("Folder with presets shared across machines, for example a cloned "
                     "Git repo or a synced drive. Its presets win over local ones"))

    def draw(self, context):
        self.layout.prop(self, "extra_preset_dir")
        self.layout.label(text="Expected layout: <folder>/export_scene.fbx/My Preset.py", icon="INFO")


classes = (SLICK_AddonPreferences, SLICK_PT_export)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

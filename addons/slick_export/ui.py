import os
import tomllib

import bpy

from . import checks, core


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

        _draw_check(layout, context, s)

        layout.separator()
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
MAX_ISSUES_SHOWN = 15


def _draw_check(layout, context, s):
    col = _section(layout, "Check", "CHECKMARK")
    if col is None:
        return
    col.prop(s, "check_before_export")

    row = col.row(align=True)
    row.prop(s, "show_checks", text="Rules", emboss=False,
             icon="DOWNARROW_HLT" if s.show_checks else "RIGHTARROW")
    if s.show_checks:
        rules = col.column(align=True)
        for key in checks.CHECKS:
            rules.prop(s, "check_" + key.lower())

    col.operator("slick.check", text="Check Selection", icon="VIEWZOOM")

    state = context.window_manager.slick_check
    if not state.ran:
        return
    if not state.issues:
        col.label(text=f"All good ({state.checked} asset{'s' if state.checked != 1 else ''})",
                  icon="CHECKMARK")
        return

    issues = col.column(align=True)
    for index, item in enumerate(state.issues):
        if index >= MAX_ISSUES_SHOWN:
            issues.label(text=f"+ {len(state.issues) - MAX_ISSUES_SHOWN} more")
            break
        row = issues.row(align=True)
        split = row.split(factor=0.4, align=True)
        split.label(text=item.obj_name, icon="ERROR")
        split.label(text=item.text)
        op = row.operator("slick.select_issue", text="", icon="RESTRICT_SELECT_OFF")
        op.obj_name = item.obj_name
        if checks.can_fix(item.kind):
            row.operator("slick.fix_issue", text="", icon="TOOL_SETTINGS").index = index
        else:
            row.label(text="", icon="BLANK1")

    row = col.row(align=True)
    if any(checks.can_fix(i.kind) for i in state.issues):
        row.operator("slick.fix_issue", text="Fix All", icon="TOOL_SETTINGS").index = -1
    row.operator("slick.export", text="Export Anyway", icon="EXPORT").skip_check = True
    row.operator("slick.clear_issues", text="", icon="X")


def _section(layout, title, icon):
    """A collapsible section with its own highlighted header bar.

    Returns the body column, or None while the section is folded.
    """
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

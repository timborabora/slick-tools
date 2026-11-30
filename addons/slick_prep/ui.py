import bpy

from . import updater
from .rules import BY_ID, ERROR, INFO, WARNING

TOOL_NAME = "Slick PREP"
VERSION = updater.installed_version()
LABEL_WIDTH = 0.28
SECTION_GAP = 0.3
MAX_OBJECTS_SHOWN = 25

SEVERITY_ICON = {ERROR: "CANCEL", WARNING: "ERROR", INFO: "INFO"}


class SLICKPREP_PT_main(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = TOOL_NAME
    bl_label = TOOL_NAME

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        settings = context.scene.slick_prep
        state = context.window_manager.slick_prep

        row = layout.box().row()
        row.label(text=TOOL_NAME)
        version = row.row(align=True)
        version.alignment = "RIGHT"
        version.label(text=f"v{VERSION}" if VERSION else "")
        version.operator("slick_prep.check_updates", text="", icon="INTERNET", emboss=False)

        col = _section(layout, "Check", "VIEWZOOM")
        split = col.split(factor=LABEL_WIDTH, align=True)
        split.label(text="Scope")
        split.prop(settings, "scope", text="")
        buttons = col.row(align=True)
        buttons.scale_y = 1.3
        buttons.operator("slick_prep.check", text="Check", icon="VIEWZOOM")
        fix_all = buttons.row(align=True)
        fix_all.enabled = state.ran and any(
            BY_ID[r.rule].safe and BY_ID[r.rule].fix for r in state.results)
        fix_all.operator("slick_prep.fix", text="Fix All Safe", icon="TOOL_SETTINGS")

        if state.ran:
            _draw_summary(col, state)
            if state.results:
                _draw_results(layout, state)


def _draw_summary(col, state):
    counts = {ERROR: 0, WARNING: 0, INFO: 0}
    for r in state.results:
        counts[BY_ID[r.rule].severity] += r.count
    row = col.row()
    parts = [f"{state.objects_checked} object{'s' if state.objects_checked != 1 else ''}"]
    for sev, word in ((ERROR, "error"), (WARNING, "warning"), (INFO, "note")):
        if counts[sev]:
            parts.append(f"{counts[sev]} {word}{'s' if counts[sev] != 1 else ''}")
    if not state.results:
        row.label(text=f"All good · {parts[0]}", icon="CHECKMARK")
    else:
        row.label(text=" · ".join(parts))
    sub = row.row()
    sub.alignment = "RIGHT"
    sub.label(text=state.time)
    sub.operator("slick_prep.clear", text="", icon="X", emboss=False)


def _draw_results(layout, state):
    col = _section(layout, "Results", "PRESET")
    for result in state.results:
        rule = BY_ID[result.rule]
        card = col.box()
        row = card.row(align=True)
        row.prop(result, "expanded", text="", emboss=False,
                 icon="TRIA_DOWN" if result.expanded else "TRIA_RIGHT")
        label = row.row(align=True)
        label.alert = rule.severity == ERROR
        label.label(text=rule.label, icon=SEVERITY_ICON[rule.severity])
        tools = row.row(align=True)
        tools.alignment = "RIGHT"
        tools.label(text=str(result.count))
        _tool_buttons(tools, rule, result)

        if result.expanded:
            sub = card.column(align=True)
            for i, entry in enumerate(result.objects):
                if i >= MAX_OBJECTS_SHOWN:
                    sub.label(text=f"+ {len(result.objects) - MAX_OBJECTS_SHOWN} more")
                    break
                line = sub.row(align=True)
                line.label(text=entry.name, icon="OBJECT_DATA")
                right = line.row(align=True)
                right.alignment = "RIGHT"
                if rule.domain:
                    right.label(text=str(entry.count))
                _tool_buttons(right, rule, None, entry.name)


def _tool_buttons(row, rule, result, obj_name=""):
    if result is not None and rule.domain:
        row.prop(result, "highlight", text="", toggle=True,
                 icon="HIDE_OFF" if result.highlight else "HIDE_ON")
    op = row.operator("slick_prep.select_objects", text="", icon="RESTRICT_SELECT_OFF")
    op.rule, op.obj_name = rule.id, obj_name
    if rule.domain:
        op = row.operator("slick_prep.select_elements", text="", icon="EDITMODE_HLT")
        op.rule, op.obj_name = rule.id, obj_name
    if rule.fix:
        op = row.operator("slick_prep.fix", text="", icon="TOOL_SETTINGS")
        op.rule, op.obj_name = rule.id, obj_name
    else:
        row.label(text="", icon="BLANK1")


def _section(layout, title, icon):
    layout.separator(factor=SECTION_GAP)
    card = layout.box()
    card.box().label(text=title, icon=icon)
    return card.column()


def register():
    bpy.utils.register_class(SLICKPREP_PT_main)


def unregister():
    bpy.utils.unregister_class(SLICKPREP_PT_main)

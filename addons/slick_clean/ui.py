import bpy

from . import updater
from .rules import BY_ID, ERROR, INFO, WARNING

TOOL_NAME = "Slick CLEAN"
VERSION = updater.installed_version()
LABEL_WIDTH = 0.28
SECTION_GAP = 0.3
MAX_OBJECTS_SHOWN = 25

SEVERITY_ICON = {ERROR: "CANCEL", WARNING: "ERROR", INFO: "INFO"}


class SLICKCLEAN_PT_main(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = TOOL_NAME
    bl_label = TOOL_NAME

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        settings = context.scene.slick_clean
        state = context.window_manager.slick_clean

        row = layout.box().row()
        row.label(text=TOOL_NAME)
        version = row.row(align=True)
        version.alignment = "RIGHT"
        version.label(text=f"v{VERSION}" if VERSION else "")
        version.operator("slick_clean.check_updates", text="", icon="INTERNET", emboss=False)

        col = _section(layout, "Clean", "BRUSH_DATA")
        split = col.split(factor=LABEL_WIDTH, align=True)
        split.label(text="Scope")
        split.prop(settings, "scope", text="")
        big = col.column(align=True)
        big.scale_y = 1.5
        big.operator("slick_clean.clean", text="Clean", icon="BRUSH_DATA")
        col.operator("slick_clean.check", text="Check Only", icon="VIEWZOOM")

        if state.last_clean.done:
            _draw_last_clean(layout, state.last_clean)

        if state.ran:
            _draw_summary(col, state)
            cleanable = [r for r in state.results if BY_ID[r.rule].clean]
            to_look = [r for r in state.results if not BY_ID[r.rule].clean]
            if cleanable:
                _draw_results(layout, cleanable, "Clean will fix", "BRUSH_DATA")
            if to_look:
                _draw_results(layout, to_look, "Worth a look", "HIDE_OFF")


def _change(before, after):
    diff = after - before
    if not diff:
        return f"{after:,}"
    pct = f" ({diff / before * 100:+.0f} %)" if before else ""
    return f"{before:,} → {after:,}{pct}"


def _draw_last_clean(layout, last):
    col = _section(layout, "Last Clean", "CHECKMARK")
    head = col.row()
    head.label(text=f"{last.meshes} mesh{'es' if last.meshes != 1 else ''} · "
                    f"{last.seconds:.1f} s · {last.time}")
    right = head.row()
    right.alignment = "RIGHT"
    right.operator("slick_clean.clear_stats", text="", icon="X", emboss=False)

    if not last.lines:
        col.label(text="Already clean, nothing changed", icon="CHECKMARK")
        return

    stats = col.column(align=True)
    for label, before, after in (("Faces", last.faces_before, last.faces_after),
                                 ("Triangles", last.tris_before, last.tris_after),
                                 ("Vertices", last.verts_before, last.verts_after)):
        split = stats.split(factor=LABEL_WIDTH + 0.07, align=True)
        split.label(text=label)
        split.label(text=_change(before, after))

    col.separator(factor=0.5)
    steps = col.column(align=True)
    for line in last.lines:
        row = steps.row()
        row.label(text=line.name)
        value = row.row()
        value.alignment = "RIGHT"
        value.label(text=f"{line.count:,}")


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
    sub.operator("slick_clean.clear", text="", icon="X", emboss=False)


def _draw_results(layout, results, title, icon):
    col = _section(layout, title, icon)
    for result in results:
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
    op = row.operator("slick_clean.select_objects", text="", icon="RESTRICT_SELECT_OFF")
    op.rule, op.obj_name = rule.id, obj_name
    if rule.domain:
        op = row.operator("slick_clean.select_elements", text="", icon="EDITMODE_HLT")
        op.rule, op.obj_name = rule.id, obj_name
    if rule.fix:
        op = row.operator("slick_clean.fix", text="", icon="TOOL_SETTINGS")
        op.rule, op.obj_name = rule.id, obj_name
    else:
        row.label(text="", icon="BLANK1")


def _section(layout, title, icon):
    layout.separator(factor=SECTION_GAP)
    card = layout.box()
    card.box().label(text=title, icon=icon)
    return card.column()


def register():
    bpy.utils.register_class(SLICKCLEAN_PT_main)


def unregister():
    bpy.utils.unregister_class(SLICKCLEAN_PT_main)

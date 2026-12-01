import bpy

from . import explode, updater

TOOL_NAME = "Slick BAKE"
VERSION = updater.installed_version()
LABEL_WIDTH = 0.28
SECTION_GAP = 0.3
STATUS_ICON = {"OK": "CHECKMARK", "WARNING": "ERROR", "ERROR": "CANCEL"}


class SLICKBAKE_PT_main(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = TOOL_NAME
    bl_label = TOOL_NAME

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        s = context.scene.slick_bake
        state = context.window_manager.slick_bake

        row = layout.box().row()
        row.label(text=TOOL_NAME)
        version = row.row(align=True)
        version.alignment = "RIGHT"
        version.label(text=f"v{VERSION}" if VERSION else "")
        version.operator("slick_bake.check_updates", text="", icon="INTERNET", emboss=False)

        col = _section(layout, "Pairs", "LINKED")
        _field(col, "Scope", s, "scope")
        col.operator("slick_bake.find", text="Find Pairs", icon="VIEWZOOM")
        if state.ran:
            _draw_pairs(col, context, state)

        col = _section(layout, "Explode", "MOD_EXPLODE")
        n_marked = len(s.explode_marks)
        col.label(text=f"{n_marked} pair{'s' if n_marked != 1 else ''} marked to move"
                  if n_marked else "Mark pairs with the arrow to move them",
                  icon="INFO" if not n_marked else "FORWARD")
        row = col.row(align=True)
        row.scale_y = 1.2
        if s.exploded:
            row.operator("slick_bake.explode", text="Explode Again", icon="MOD_EXPLODE")
            row.operator("slick_bake.restore", text="Restore", icon="LOOP_BACK")
        else:
            sub = row.row(align=True)
            sub.enabled = n_marked > 0
            sub.operator("slick_bake.explode", text="Explode", icon="MOD_EXPLODE")

        col = _section(layout, "Export", "EXPORT")
        _field(col, "Folder", s, "directory")
        _field(col, "Name", s, "file_name")
        col.prop(s, "triangulate_low")
        sub = col.row()
        sub.enabled = not s.exploded
        sub.prop(s, "explode_on_export")

        layout.separator(factor=SECTION_GAP * 1.5)
        big = layout.column(align=True)
        big.scale_y = 1.5
        big.operator("slick_bake.export", text="Export Low + High", icon="EXPORT")


def _draw_pairs(col, context, state):
    if not state.pairs:
        col.label(text="No …_low / …_high objects found", icon="INFO")
        return
    marks = explode.marked(context.scene)
    complete = sum(1 for p in state.pairs if p.lows and p.highs)
    issues = sum(1 for p in state.pairs if p.severity != "OK")
    summary = f"{complete} pair{'s' if complete != 1 else ''}"
    if issues:
        summary += f" · {issues} with issues"
    col.label(text=summary)

    box = col.column(align=True)
    for item in state.pairs:
        card = box.box()
        row = card.row(align=True)
        name = row.row(align=True)
        name.alert = item.severity == "ERROR"
        name.label(text=item.name, icon=STATUS_ICON.get(item.severity, "DOT"))
        right = row.row(align=True)
        right.alignment = "RIGHT"
        right.label(text=f"{item.lows} low · {item.highs} high")
        is_marked = item.name.lower() in marks
        op = right.operator("slick_bake.mark", text="", depress=is_marked,
                            icon="FORWARD")
        op.base, op.on = item.name, not is_marked
        right.operator("slick_bake.select", text="",
                       icon="RESTRICT_SELECT_OFF").base = item.name
        if item.message:
            more = f"  (+{item.more} more)" if item.more else ""
            card.label(text=item.message + more)


def _section(layout, title, icon):
    layout.separator(factor=SECTION_GAP)
    card = layout.box()
    card.box().label(text=title, icon=icon)
    return card.column()


def _field(col, label, data, prop):
    split = col.split(factor=LABEL_WIDTH, align=True)
    split.label(text=label)
    split.prop(data, prop, text="")


def register():
    bpy.utils.register_class(SLICKBAKE_PT_main)


def unregister():
    bpy.utils.unregister_class(SLICKBAKE_PT_main)

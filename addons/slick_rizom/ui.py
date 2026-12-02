import bpy

from . import link, updater

TOOL_NAME = "Slick RIZOM"
VERSION = updater.installed_version()
LABEL_WIDTH = 0.28
SECTION_GAP = 0.3


class SLICKRIZOM_PT_main(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = TOOL_NAME
    bl_label = TOOL_NAME

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False
        s = context.scene.slick_rizom

        row = layout.box().row()
        row.label(text=TOOL_NAME)
        version = row.row(align=True)
        version.alignment = "RIGHT"
        version.label(text=f"v{VERSION}" if VERSION else "")
        version.operator("slick_rizom.check_updates", text="", icon="INTERNET", emboss=False)

        col = _section(layout, "Bridge", "UV_SYNC_SELECT")
        is_connected = link.connected(max_age=2.0)
        status = col.row()
        if is_connected:
            status.label(text=f"Connected to RizomUV {link.version()}", icon="LINKED")
        else:
            status.label(text="Not connected yet: Send starts RizomUV", icon="UNLINKED")
        if not any(o.type == "MESH" for o in context.selected_objects):
            col.label(text="Select meshes to send", icon="INFO")
        big = col.row(align=True)
        big.scale_y = 1.5
        big.operator("slick_rizom.send", text="Send", icon="EXPORT")
        big.operator("slick_rizom.get", text="Get", icon="IMPORT")
        row = col.row(align=True)
        row.operator("slick_rizom.reopen", text="Reopen Last", icon="FILE_REFRESH")
        row.operator("slick_rizom.close", text="Close RizomUV", icon="QUIT")
        sub = col.row()
        sub.enabled = is_connected or s.live_sync
        sub.prop(s, "live_sync")
        if s.sent:
            col.label(text=f"{len(s.sent)} mesh{'es' if len(s.sent) != 1 else ''} in RizomUV",
                      icon="OBJECT_DATA")

        col = _section(layout, "Send", "EXPORT")
        _field(col, "UV Map", s, "uv_choice")
        _field(col, "On send", s, "on_send")

        col = _section(layout, "Get", "IMPORT")
        col.prop(s, "mark_seams")
        col.prop(s, "mark_sharp")
        col.prop(s, "close_after_get")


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
    bpy.utils.register_class(SLICKRIZOM_PT_main)


def unregister():
    bpy.utils.unregister_class(SLICKRIZOM_PT_main)

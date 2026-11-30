import bpy

from . import core


class SLICK_PT_export(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Slick Export"
    bl_label = "Slick Export"

    def draw(self, context):
        s = context.scene.slick_export
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        col = layout.column()
        col.prop(s, "file_format")
        row = col.row(align=True)
        row.prop(s, "preset_choice", text="Preset")
        row.operator("slick.refresh_presets", text="", icon="FILE_REFRESH")

        row = col.row(align=True)
        row.prop(s, "directory")
        row.operator("slick.open_folder", text="", icon="FILE_FOLDER")
        col.prop(s, "name_template")

        col.separator()
        col.prop(s, "mode")
        col.prop(s, "pivot")

        col.separator()
        col.prop(s, "only_changed")
        if s.mode == "HIERARCHY":
            col.prop(s, "expand_to_top_root")
        if s.mode != "OBJECTS":
            col.prop(s, "include_hidden")

        layout.separator()
        count = _asset_count(context, s)
        big = layout.column(align=True)
        big.scale_y = 1.4
        label = f"Export {count} Asset{'s' if count != 1 else ''}" if count else "Export Selected"
        big.operator("slick.export", text=label, icon="EXPORT")
        remembered = sum(1 for i in s.last_export if i.obj)
        big.operator("slick.reexport", text=f"Re-Export ({remembered} objects)" if remembered
                     else "Re-Export", icon="FILE_REFRESH")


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

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, PointerProperty, StringProperty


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


def _uv_items(self, context):
    names = []
    for obj in context.selected_objects if context else []:
        if obj.type == "MESH":
            for layer in obj.data.uv_layers:
                if layer.name not in names:
                    names.append(layer.name)
    if self.uv_map and self.uv_map not in names:
        names.insert(0, self.uv_map)
    if not names:
        names = ["UVMap"]
    items = [(n, n, f"Send and get the UV map “{n}”", "", i) for i, n in enumerate(names)]
    return _stable(items)


def _uv_get(self):
    for item in _uv_items(self, bpy.context):
        if item[0] == (self.uv_map or "UVMap"):
            return item[4]
    return 0


def _uv_set(self, value):
    for item in _uv_items(self, bpy.context):
        if item[4] == value:
            self.uv_map = item[0]


def _live_changed(self, context):
    from . import ops
    ops.live_sync_update()


class SLICKRIZOM_Name(bpy.types.PropertyGroup):
    pass  # "name" is built in


class SLICKRIZOM_Settings(bpy.types.PropertyGroup):
    uv_map: StringProperty(name="UV map name", default="UVMap")
    uv_choice: EnumProperty(name="UV Map", items=_uv_items, get=_uv_get, set=_uv_set,
                            description="UV map that goes to RizomUV and gets the result")
    on_send: EnumProperty(
        name="On send", default="NOTHING",
        items=[
            ("NOTHING", "Nothing", "Just load the assets"),
            ("UNFOLD", "Unfold", "Unfold the existing islands right after loading"),
        ])
    mark_seams: BoolProperty(name="Mark seams from UV islands", default=True)
    mark_sharp: BoolProperty(name="Mark sharp from UV islands", default=False)
    close_after_get: BoolProperty(name="Close RizomUV after getting", default=False)
    live_sync: BoolProperty(
        name="Live sync", default=False, update=_live_changed,
        description="Bring the UVs back whenever they change in RizomUV, without pressing Get")
    sent: CollectionProperty(type=SLICKRIZOM_Name)
    last_file: StringProperty()


class SLICKRIZOM_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    rizom_dir: StringProperty(
        name="RizomUV folder", subtype="DIR_PATH",
        description="Only needed if RizomUV isn't found on its own. The folder that contains "
                    "RizomUVLink (on macOS: the RizomUV .app)")
    rizom_exe: StringProperty(
        name="RizomUV program", subtype="FILE_PATH",
        description="Leave empty. Only needed to start a specific RizomUV version: "
                    "pick its rizomuv.exe file, not a folder")

    def draw(self, context):
        from . import link
        layout = self.layout
        layout.prop(self, "rizom_dir")
        layout.prop(self, "rizom_exe")
        import bpy as _bpy
        import os as _os
        if self.rizom_exe and not _os.path.isfile(_bpy.path.abspath(self.rizom_exe)):
            layout.label(text="RizomUV program must be the rizomuv.exe file. "
                              "Leave it empty to find RizomUV automatically", icon="ERROR")
        dirs = link.candidate_dirs()
        if dirs:
            layout.label(text=f"Using {dirs[0]}", icon="CHECKMARK")
        else:
            layout.label(text="RizomUVLink not found. RizomUV 2027 or newer is needed", icon="ERROR")


classes = (SLICKRIZOM_Name, SLICKRIZOM_Settings, SLICKRIZOM_Preferences)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.slick_rizom = PointerProperty(type=SLICKRIZOM_Settings)


def unregister():
    del bpy.types.Scene.slick_rizom
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

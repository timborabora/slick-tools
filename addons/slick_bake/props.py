import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)


class SLICKBAKE_Name(bpy.types.PropertyGroup):
    pass  # "name" is built in


class SLICKBAKE_Saved(bpy.types.PropertyGroup):
    obj: PointerProperty(type=bpy.types.Object)
    matrix: FloatVectorProperty(size=16)


class SLICKBAKE_PairItem(bpy.types.PropertyGroup):
    # "name" is the pair's base name, e.g. "Crate"
    lows: IntProperty()
    highs: IntProperty()
    severity: StringProperty()
    message: StringProperty()
    more: IntProperty()
    objects: CollectionProperty(type=SLICKBAKE_Name)


class SLICKBAKE_State(bpy.types.PropertyGroup):
    """Lives on the window manager: found pairs are never saved into the .blend."""
    pairs: CollectionProperty(type=SLICKBAKE_PairItem)
    ran: BoolProperty(default=False)


class SLICKBAKE_Settings(bpy.types.PropertyGroup):
    scope: EnumProperty(
        name="Scope", default="VISIBLE",
        items=[
            ("SELECTED", "Selected", "Pairs of the selected objects; partners are found anywhere"),
            ("VISIBLE", "Visible", "Pairs among the visible objects"),
            ("ALL", "All", "Every pair in the view layer"),
        ])
    directory: StringProperty(
        name="Folder", subtype="DIR_PATH", default="//bake/",
        description="Where the low and high FBX go. // means next to the .blend file")
    file_name: StringProperty(
        name="Name", default="",
        description="Files are called <Name>_low.fbx and <Name>_high.fbx. "
                    "Empty: the name of the .blend file")
    triangulate_low: BoolProperty(
        name="Triangulate low", default=True,
        description="Triangulate the low poly in the file, so the normal map matches the "
                    "engine exactly. Your scene is not changed")
    explode_on_export: BoolProperty(
        name="Explode in file", default=True,
        description="Write the marked pairs pulled apart, without moving them in your scene")
    explode_marks: CollectionProperty(type=SLICKBAKE_Name)
    exploded: BoolProperty(default=False)
    saved: CollectionProperty(type=SLICKBAKE_Saved)


classes = (SLICKBAKE_Name, SLICKBAKE_Saved, SLICKBAKE_PairItem, SLICKBAKE_State,
           SLICKBAKE_Settings)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.slick_bake = PointerProperty(type=SLICKBAKE_State)
    bpy.types.Scene.slick_bake = PointerProperty(type=SLICKBAKE_Settings)


def unregister():
    del bpy.types.Scene.slick_bake
    del bpy.types.WindowManager.slick_bake
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

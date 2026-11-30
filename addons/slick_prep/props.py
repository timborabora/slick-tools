import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)


def _redraw_viewports(self, context):
    from . import highlight
    highlight._redraw()


class SLICKPREP_ObjectHit(bpy.types.PropertyGroup):
    # "name" is built in: the object's name
    count: IntProperty()


class SLICKPREP_Result(bpy.types.PropertyGroup):
    rule: StringProperty()
    count: IntProperty()
    objects: CollectionProperty(type=SLICKPREP_ObjectHit)
    expanded: BoolProperty(name="Show objects", default=False)
    highlight: BoolProperty(name="Highlight", default=False, update=_redraw_viewports,
                            description="Colour the affected elements in the viewport")


class SLICKPREP_State(bpy.types.PropertyGroup):
    """Lives on the window manager: results are never saved into the .blend."""
    results: CollectionProperty(type=SLICKPREP_Result)
    ran: BoolProperty(default=False)
    objects_checked: IntProperty(default=0)
    seconds: FloatProperty(default=0.0)
    time: StringProperty()


class SLICKPREP_Settings(bpy.types.PropertyGroup):
    scope: EnumProperty(
        name="Scope", default="SELECTED",
        items=[
            ("SELECTED", "Selected", "Check the selected objects"),
            ("VISIBLE", "Visible", "Check every visible object"),
            ("ALL", "All", "Check every object in the view layer"),
        ])


classes = (SLICKPREP_ObjectHit, SLICKPREP_Result, SLICKPREP_State, SLICKPREP_Settings)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.slick_prep = PointerProperty(type=SLICKPREP_State)
    bpy.types.Scene.slick_prep = PointerProperty(type=SLICKPREP_Settings)


def unregister():
    del bpy.types.Scene.slick_prep
    del bpy.types.WindowManager.slick_prep
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

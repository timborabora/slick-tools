import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)


def _redraw_viewports(self, context):
    from . import highlight
    highlight._redraw()


class SLICKCLEAN_ObjectHit(bpy.types.PropertyGroup):
    # "name" is built in: the object's name
    count: IntProperty()


class SLICKCLEAN_Result(bpy.types.PropertyGroup):
    rule: StringProperty()
    count: IntProperty()
    objects: CollectionProperty(type=SLICKCLEAN_ObjectHit)
    expanded: BoolProperty(name="Show objects", default=False)
    highlight: BoolProperty(name="Highlight", default=False, update=_redraw_viewports,
                            description="Colour the affected elements in the viewport")


class SLICKCLEAN_StatLine(bpy.types.PropertyGroup):
    # "name" is built in: what was done
    count: IntProperty()


class SLICKCLEAN_LastClean(bpy.types.PropertyGroup):
    """What the last press of Clean changed."""
    done: BoolProperty(default=False)
    meshes: IntProperty()
    faces_before: IntProperty()
    faces_after: IntProperty()
    verts_before: IntProperty()
    verts_after: IntProperty()
    tris_before: IntProperty()
    tris_after: IntProperty()
    seconds: FloatProperty()
    time: StringProperty()
    lines: CollectionProperty(type=SLICKCLEAN_StatLine)


class SLICKCLEAN_State(bpy.types.PropertyGroup):
    """Lives on the window manager: results are never saved into the .blend."""
    results: CollectionProperty(type=SLICKCLEAN_Result)
    ran: BoolProperty(default=False)
    objects_checked: IntProperty(default=0)
    seconds: FloatProperty(default=0.0)
    time: StringProperty()
    last_clean: PointerProperty(type=SLICKCLEAN_LastClean)


class SLICKCLEAN_Settings(bpy.types.PropertyGroup):
    scope: EnumProperty(
        name="Scope", default="SELECTED",
        items=[
            ("SELECTED", "Selected", "Check the selected objects"),
            ("VISIBLE", "Visible", "Check every visible object"),
            ("ALL", "All", "Check every object in the view layer"),
        ])


classes = (SLICKCLEAN_ObjectHit, SLICKCLEAN_Result, SLICKCLEAN_StatLine,
           SLICKCLEAN_LastClean, SLICKCLEAN_State, SLICKCLEAN_Settings)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.slick_clean = PointerProperty(type=SLICKCLEAN_State)
    bpy.types.Scene.slick_clean = PointerProperty(type=SLICKCLEAN_Settings)


def unregister():
    del bpy.types.Scene.slick_clean
    del bpy.types.WindowManager.slick_clean
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

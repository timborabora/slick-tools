import os

import bpy
from bpy.props import BoolProperty, StringProperty

from . import explode, exporter, pairs


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _find(context):
    found = pairs.find(context, context.scene.slick_bake.scope)
    pairs.store(context, found)
    return found


class SLICKBAKE_OT_find(bpy.types.Operator):
    bl_idname = "slick_bake.find"
    bl_label = "Find Pairs"
    bl_description = "Find low and high poly pairs by their _low and _high names"

    def execute(self, context):
        found = _find(context)
        if not found:
            self.report({"WARNING"}, "No objects named …_low or …_high in this scope")
            return {"CANCELLED"}
        complete = sum(1 for p in found if p.complete)
        self.report({"INFO"}, f"{_plural(complete, 'complete pair')} of {len(found)}")
        return {"FINISHED"}


class SLICKBAKE_OT_select(bpy.types.Operator):
    bl_idname = "slick_bake.select"
    bl_label = "Select Pair"
    bl_description = "Select the low and high objects of this pair"
    bl_options = {"UNDO"}

    base: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        objs = pairs.objects_of(context, self.base)
        view_layer = context.view_layer
        in_layer = set(view_layer.objects)
        for o in context.selected_objects:
            o.select_set(False)
        picked = [o for o in objs if o in in_layer]
        for o in picked:
            o.select_set(True)
        if picked:
            view_layer.objects.active = picked[0]
        return {"FINISHED"}


class SLICKBAKE_OT_mark(bpy.types.Operator):
    bl_idname = "slick_bake.mark"
    bl_label = "Explode This Pair"
    bl_description = ("Pull this pair out of the assembly when exploding, e.g. a part that "
                      "moves in the game. Unmarked pairs stay in place, so their ambient "
                      "occlusion stays correct")
    bl_options = {"UNDO"}

    base: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    on: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        explode.set_mark(context.scene, self.base, self.on)
        if context.scene.slick_bake.exploded:
            explode.explode(context.scene, pairs.find(context, "ALL"))
        return {"FINISHED"}


class SLICKBAKE_OT_explode(bpy.types.Operator):
    bl_idname = "slick_bake.explode"
    bl_label = "Explode"
    bl_description = "Pull the marked pairs out of the assembly. Restore puts them back"
    bl_options = {"UNDO"}

    def execute(self, context):
        if context.object is not None and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        moved, skipped = explode.explode(context.scene, pairs.find(context, "ALL"))
        for name in skipped[:5]:
            self.report({"WARNING"}, f"{name}: position is animated, left in place")
        if not moved:
            self.report({"WARNING"}, "Nothing moved. Mark the pairs that should explode")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Exploded {_plural(len(moved), 'object')}")
        return {"FINISHED"}


class SLICKBAKE_OT_restore(bpy.types.Operator):
    bl_idname = "slick_bake.restore"
    bl_label = "Restore"
    bl_description = "Put every exploded object back where it was"
    bl_options = {"UNDO"}

    def execute(self, context):
        count = explode.restore(context.scene)
        self.report({"INFO"}, f"Restored {_plural(count, 'object')}")
        return {"FINISHED"}


class SLICKBAKE_OT_export(bpy.types.Operator):
    bl_idname = "slick_bake.export"
    bl_label = "Export Low + High"
    bl_description = "Write one low and one high FBX with every complete pair, ready for "\
                     "Marmoset Toolbag or Substance Painter"

    def execute(self, context):
        settings = context.scene.slick_bake
        found = _find(context)
        problems = [p for p in found if p.severity == pairs.ERROR and p.complete]
        for p in problems[:5]:
            self.report({"WARNING"}, f"{p.base}: {p.issues[0][1]}")
        try:
            # A temporary explode needs every pair to know where the assembly is.
            everything = pairs.find(context, "ALL")
            low, high, n_low, n_high, notes = exporter.export(context, found, settings, everything)
        except RuntimeError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        for text in notes:
            self.report({"WARNING"}, text)
        complete = sum(1 for p in found if p.complete)
        self.report({"INFO"}, f"{_plural(complete, 'pair')} → {os.path.basename(low)} "
                              f"({n_low}), {os.path.basename(high)} ({n_high})")
        return {"FINISHED"}


class SLICKBAKE_OT_open_folder(bpy.types.Operator):
    bl_idname = "slick_bake.open_folder"
    bl_label = "Open Folder"
    bl_description = "Open the bake folder in the file browser"

    def execute(self, context):
        folder = exporter.file_paths(context.scene.slick_bake)[0]
        if not os.path.isdir(folder):
            self.report({"WARNING"}, "Folder does not exist yet")
            return {"CANCELLED"}
        bpy.ops.wm.path_open(filepath=folder)
        return {"FINISHED"}


classes = (SLICKBAKE_OT_find, SLICKBAKE_OT_select, SLICKBAKE_OT_mark, SLICKBAKE_OT_explode,
           SLICKBAKE_OT_restore, SLICKBAKE_OT_export, SLICKBAKE_OT_open_folder)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

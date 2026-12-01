import bpy
from bpy.props import StringProperty

from . import engine
from .rules import BY_ID


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


class SLICKCLEAN_OT_check(bpy.types.Operator):
    bl_idname = "slick_clean.check"
    bl_label = "Check"
    bl_description = "Look for problems in the chosen scope"

    def execute(self, context):
        engine.ensure_object_mode(context)
        objects = engine.scope_objects(context, context.scene.slick_clean.scope)
        if not objects:
            self.report({"WARNING"}, "Nothing to check in this scope")
            return {"CANCELLED"}
        found = engine.run(context, objects)
        n = sum(sum(v.values()) for v in found.values())
        state = context.window_manager.slick_clean
        self.report({"INFO"}, f"{_plural(len(objects), 'object')} checked, "
                              f"{_plural(n, 'issue')} in {state.seconds:.2f} s")
        return {"FINISHED"}


class SLICKCLEAN_OT_clean(bpy.types.Operator):
    bl_idname = "slick_clean.clean"
    bl_label = "Clean"
    bl_description = ("Make the meshes cleaner without changing how they look: fix normals, "
                      "remove interior and stacked faces, merge overlapping vertices, remove "
                      "loose and collapsed geometry and extra vertices on straight edges, "
                      "rename meshes to their object. Safe to press any time")
    bl_options = {"UNDO"}

    def execute(self, context):
        objects = engine.scope_objects(context, context.scene.slick_clean.scope)
        meshes = [o for o in objects if o.type == "MESH"]
        if not meshes:
            self.report({"WARNING"}, "No meshes in this scope")
            return {"CANCELLED"}
        report = engine.clean(context, meshes)
        for name, reason in report.skipped[:5]:
            self.report({"WARNING"}, f"{name}: {reason}")
        if not report.total:
            self.report({"INFO"}, "Already clean")
            return {"FINISHED"}
        saved = report.tris_before - report.tris_after
        tris = f", {saved:,} tris fewer" if saved > 0 else ""
        self.report({"INFO"}, f"Cleaned {_plural(report.meshes, 'mesh')}: "
                              f"{_plural(report.total, 'fix')}{tris}")
        return {"FINISHED"}


class SLICKCLEAN_OT_fix(bpy.types.Operator):
    bl_idname = "slick_clean.fix"
    bl_label = "Fix"
    bl_options = {"UNDO"}

    rule: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    obj_name: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        rule = BY_ID.get(props.rule)
        target = f" on {props.obj_name}" if props.obj_name else ""
        return (rule.fix_label + target) if rule else ""

    def execute(self, context):
        if not self.rule:
            return {"CANCELLED"}
        fixed, errors = engine.fix(context, {self.rule}, self.obj_name or None)
        for text in errors[:10]:
            self.report({"WARNING"}, text)
        if fixed:
            self.report({"INFO"}, f"Fixed {_plural(fixed, 'object')}")
        elif not errors:
            self.report({"INFO"}, "Nothing to fix")
        return {"FINISHED"}


class SLICKCLEAN_OT_select_objects(bpy.types.Operator):
    bl_idname = "slick_clean.select_objects"
    bl_label = "Select Objects"
    bl_description = "Select the affected objects"
    bl_options = {"UNDO"}

    rule: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    obj_name: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        picked = engine.select_objects(context, self.rule, self.obj_name or None)
        if not picked:
            self.report({"WARNING"}, "Objects not found in this view layer")
            return {"CANCELLED"}
        return {"FINISHED"}


class SLICKCLEAN_OT_select_elements(bpy.types.Operator):
    bl_idname = "slick_clean.select_elements"
    bl_label = "Select Elements"
    bl_description = "Go to Edit Mode with exactly the affected elements selected"
    bl_options = {"UNDO"}

    rule: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    obj_name: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        count = engine.select_elements(context, self.rule, self.obj_name or None)
        if not count:
            self.report({"WARNING"}, "Nothing to select. Run the check again")
            return {"CANCELLED"}
        return {"FINISHED"}


class SLICKCLEAN_OT_clear_stats(bpy.types.Operator):
    bl_idname = "slick_clean.clear_stats"
    bl_label = "Hide Stats"
    bl_description = "Hide the stats of the last Clean"

    def execute(self, context):
        engine.clear_clean(context)
        return {"FINISHED"}


class SLICKCLEAN_OT_clear(bpy.types.Operator):
    bl_idname = "slick_clean.clear"
    bl_label = "Clear Results"
    bl_description = "Clear the results and the viewport highlight"

    def execute(self, context):
        engine.clear(context)
        return {"FINISHED"}


classes = (SLICKCLEAN_OT_clean, SLICKCLEAN_OT_check, SLICKCLEAN_OT_fix, SLICKCLEAN_OT_select_objects,
           SLICKCLEAN_OT_select_elements, SLICKCLEAN_OT_clear, SLICKCLEAN_OT_clear_stats)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

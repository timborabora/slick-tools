import bpy
from bpy.props import StringProperty

from . import engine
from .rules import BY_ID, RULES


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


class SLICKPREP_OT_check(bpy.types.Operator):
    bl_idname = "slick_prep.check"
    bl_label = "Check"
    bl_description = "Look for problems in the chosen scope"

    def execute(self, context):
        engine.ensure_object_mode(context)
        objects = engine.scope_objects(context, context.scene.slick_prep.scope)
        if not objects:
            self.report({"WARNING"}, "Nothing to check in this scope")
            return {"CANCELLED"}
        found = engine.run(context, objects)
        n = sum(sum(v.values()) for v in found.values())
        state = context.window_manager.slick_prep
        self.report({"INFO"}, f"{_plural(len(objects), 'object')} checked, "
                              f"{_plural(n, 'issue')} in {state.seconds:.2f} s")
        return {"FINISHED"}


class SLICKPREP_OT_fix(bpy.types.Operator):
    bl_idname = "slick_prep.fix"
    bl_label = "Fix"
    bl_options = {"UNDO"}

    rule: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    obj_name: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        if not props.rule:
            return "Fix everything that can't break the asset: names, transforms, " \
                   "loose geometry and material slots"
        rule = BY_ID.get(props.rule)
        target = f" on {props.obj_name}" if props.obj_name else ""
        return (rule.fix_label + target) if rule else ""

    def execute(self, context):
        ids = [self.rule] if self.rule else [r.id for r in RULES if r.safe]
        fixed, errors = engine.fix(context, set(ids), self.obj_name or None)
        for text in errors[:10]:
            self.report({"WARNING"}, text)
        if fixed:
            self.report({"INFO"}, f"Fixed {_plural(fixed, 'object')}")
        elif not errors:
            self.report({"INFO"}, "Nothing to fix")
        return {"FINISHED"}


class SLICKPREP_OT_select_objects(bpy.types.Operator):
    bl_idname = "slick_prep.select_objects"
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


class SLICKPREP_OT_select_elements(bpy.types.Operator):
    bl_idname = "slick_prep.select_elements"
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


class SLICKPREP_OT_clear(bpy.types.Operator):
    bl_idname = "slick_prep.clear"
    bl_label = "Clear Results"
    bl_description = "Clear the results and the viewport highlight"

    def execute(self, context):
        engine.clear(context)
        return {"FINISHED"}


classes = (SLICKPREP_OT_check, SLICKPREP_OT_fix, SLICKPREP_OT_select_objects,
           SLICKPREP_OT_select_elements, SLICKPREP_OT_clear)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

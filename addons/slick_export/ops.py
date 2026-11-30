import os
import time

import bpy

from . import core, presets


def _run(op, context, objects):
    settings = context.scene.slick_export
    report = core.Report()
    start = time.perf_counter()
    try:
        assets = core.export_assets(context, objects, settings, report)
    except RuntimeError as exc:
        op.report({"ERROR"}, str(exc))
        return {"CANCELLED"}
    if not assets:
        op.report({"WARNING"}, "Nothing to export")
        return {"CANCELLED"}

    for name, reason in report.failed:
        op.report({"ERROR"}, f"{name}: {reason}")
    for text in report.warnings:
        op.report({"WARNING"}, text)
    seconds = time.perf_counter() - start
    level = {"ERROR"} if report.failed else {"INFO"}
    op.report(level, f"Slick Export: {report.summary()} in {seconds:.1f} s")
    return {"FINISHED"}


def _remember(settings, objects):
    settings.last_export.clear()
    for obj in objects:
        settings.last_export.add().obj = obj


class SLICK_OT_export(bpy.types.Operator):
    bl_idname = "slick.export"
    bl_label = "Export Selected"
    bl_description = "Export every selected asset to its own file at the world origin"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        objects = list(context.selected_objects)
        _remember(context.scene.slick_export, objects)
        return _run(self, context, objects)


class SLICK_OT_reexport(bpy.types.Operator):
    bl_idname = "slick.reexport"
    bl_label = "Re-Export"
    bl_description = "Export the same objects again with the current settings, whatever is selected now"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return any(item.obj for item in context.scene.slick_export.last_export)

    def execute(self, context):
        scene_objects = set(context.scene.objects)
        objects = [i.obj for i in context.scene.slick_export.last_export
                   if i.obj is not None and i.obj in scene_objects]
        if not objects:
            self.report({"WARNING"}, "The last exported objects no longer exist")
            return {"CANCELLED"}
        return _run(self, context, objects)


class SLICK_OT_refresh_presets(bpy.types.Operator):
    bl_idname = "slick.refresh_presets"
    bl_label = "Refresh Presets"
    bl_description = "Read the preset folders again"

    def execute(self, context):
        presets.clear_cache()
        for area in context.screen.areas if context.screen else []:
            area.tag_redraw()
        return {"FINISHED"}


class SLICK_OT_open_folder(bpy.types.Operator):
    bl_idname = "slick.open_folder"
    bl_label = "Open Export Folder"
    bl_description = "Open the export folder in the file browser"

    def execute(self, context):
        folder = bpy.path.abspath(context.scene.slick_export.directory)
        if not os.path.isdir(folder):
            self.report({"WARNING"}, "Folder does not exist yet")
            return {"CANCELLED"}
        bpy.ops.wm.path_open(filepath=folder)
        return {"FINISHED"}


classes = (SLICK_OT_export, SLICK_OT_reexport, SLICK_OT_refresh_presets, SLICK_OT_open_folder)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

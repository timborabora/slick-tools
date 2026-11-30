import os
import time

import bpy

from . import core, prep_link, presets


def _prep_gate(op, context, objects, settings):
    """Run Slick PREP before exporting, if it's enabled. Returns False to stop."""
    prep = prep_link.api()
    if prep is None or (settings.prep_check == "OFF" and not settings.prep_autofix):
        return True
    targets = prep_link.export_objects(context, objects, settings)
    if not targets:
        return True

    if settings.prep_autofix:
        fixed, errors = prep.fix_safe(context, targets)
        if fixed:
            op.report({"INFO"}, f"Slick PREP fixed {fixed} issue{'s' if fixed != 1 else ''}")
        for text in errors[:5]:
            op.report({"WARNING"}, f"Slick PREP: {text}")

    if settings.prep_check == "OFF":
        prep_link.forget()
        return True

    summary = prep.check(context, targets)
    blocked = settings.prep_check == "BLOCK" and summary.errors > 0
    prep_link.remember(targets, summary, blocked)
    if blocked:
        op.report({"ERROR"}, f"Export stopped: Slick PREP found {summary.errors} "
                             f"error{'s' if summary.errors != 1 else ''}")
        return False
    if summary.errors or summary.warnings:
        shown = [l for l in summary.lines if l[0] in {"ERROR", "WARNING"}]
        for _sev, label, name, count in shown[:5]:
            op.report({"WARNING"}, f"Slick PREP: {name}: {label} ({count})")
        if len(shown) > 5:
            op.report({"WARNING"}, f"Slick PREP: {len(shown) - 5} more, see the PREP tab")
    return True


def _run(op, context, objects, skip_prep=False):
    settings = context.scene.slick_export
    if not skip_prep and not _prep_gate(op, context, objects, settings):
        return {"CANCELLED"}
    prep_link.status["blocked"] = False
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
    op.report(level, f"Slick EXPORT: {report.summary()} in {seconds:.1f} s")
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

    skip_prep: bpy.props.BoolProperty(options={"SKIP_SAVE", "HIDDEN"})

    def execute(self, context):
        objects = list(context.selected_objects)
        _remember(context.scene.slick_export, objects)
        return _run(self, context, objects, self.skip_prep)


class SLICK_OT_reexport(bpy.types.Operator):
    bl_idname = "slick.reexport"
    bl_label = "Re-Export"
    bl_description = "Export the same objects again with the current settings, whatever is selected now"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return any(item.obj for item in context.scene.slick_export.last_export)

    skip_prep: bpy.props.BoolProperty(options={"SKIP_SAVE", "HIDDEN"})

    def execute(self, context):
        objects = _last_objects(context)
        if not objects:
            self.report({"WARNING"}, "The last exported objects no longer exist")
            return {"CANCELLED"}
        return _run(self, context, objects, self.skip_prep)


def _last_objects(context):
    scene_objects = set(context.scene.objects)
    return [i.obj for i in context.scene.slick_export.last_export
            if i.obj is not None and i.obj in scene_objects]


class SLICK_OT_prep_check(bpy.types.Operator):
    bl_idname = "slick.prep_check"
    bl_label = "Check with Slick PREP"
    bl_description = "Check the assets that would be exported with Slick PREP"

    show: bpy.props.BoolProperty(options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        return prep_link.api() is not None and bool(context.selected_objects)

    def execute(self, context):
        prep = prep_link.api()
        settings = context.scene.slick_export
        targets = prep_link.export_objects(context, list(context.selected_objects), settings)
        if not targets:
            self.report({"WARNING"}, "Nothing to check")
            return {"CANCELLED"}
        summary = prep.check(context, targets)
        prep_link.remember(targets, summary)
        if self.show:
            prep.show_panel(context)
        return {"FINISHED"}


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


def _own_repo():
    """The extension repository this add-on was installed from, or None."""
    parts = __package__.split(".")
    if len(parts) < 3 or parts[0] != "bl_ext":
        return None, None
    repos = bpy.context.preferences.extensions.repos
    for index, repo in enumerate(repos):
        if repo.module == parts[1]:
            return index, repo
    return None, None


def _installed_version():
    import tomllib
    path = os.path.join(os.path.dirname(__file__), "blender_manifest.toml")
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh).get("version", "")
    except (OSError, ValueError):
        return ""


def _popup(title, text, icon="INFO"):
    wm = bpy.context.window_manager
    window = wm.windows[0] if wm.windows else None
    if window is None or bpy.app.background:
        print(f"{title}: {text}")
        return
    with bpy.context.temp_override(window=window):
        wm.popup_menu(lambda self, _ctx: self.layout.label(text=text), title=title, icon=icon)


def _update_now(repo_index, old_version):
    """Runs from a timer, after the button's operator has finished.

    Updating replaces this add-on's code, so it must not happen while one of
    its own operators is still running.
    """
    prefs = bpy.context.preferences.extensions
    wm = bpy.context.window_manager
    previous_active = prefs.active_repo
    try:
        prefs.active_repo = repo_index
        override = {"window": wm.windows[0]} if wm.windows else {}
        with bpy.context.temp_override(**override):
            bpy.ops.extensions.repo_sync_all("EXEC_DEFAULT", use_active_only=True)
            bpy.ops.extensions.package_upgrade_all("EXEC_DEFAULT", use_active_only=True)
    except RuntimeError as exc:
        _popup("Slick EXPORT", f"Update failed: {str(exc).strip().splitlines()[-1]}", "ERROR")
        return None
    finally:
        try:
            prefs.active_repo = previous_active
        except (TypeError, ValueError):
            pass

    new_version = _installed_version()
    if new_version and new_version != old_version:
        _popup("Slick EXPORT", f"Updated to {new_version}", "CHECKMARK")
    else:
        _popup("Slick EXPORT", f"Up to date ({old_version})", "CHECKMARK")
    return None


class SLICK_OT_check_updates(bpy.types.Operator):
    bl_idname = "slick.check_updates"
    bl_label = "Check for Updates"
    bl_description = "Look for a new version of the Slick tools and install it right away"

    def execute(self, context):
        if not bpy.app.online_access:
            self.report({"ERROR"}, "Turn on Allow Online Access in Preferences › System › Network")
            return {"CANCELLED"}
        index, repo = _own_repo()
        if repo is None or not repo.use_remote_url:
            self.report({"WARNING"}, "Installed from a file. Add the Slick Tools repository "
                                     "in Get Extensions to receive updates")
            return {"CANCELLED"}
        self.report({"INFO"}, "Checking for updates…")
        version = _installed_version()
        bpy.app.timers.register(lambda: _update_now(index, version), first_interval=0.1)
        return {"FINISHED"}


classes = (SLICK_OT_export, SLICK_OT_reexport, SLICK_OT_prep_check, SLICK_OT_refresh_presets, SLICK_OT_open_folder,
           SLICK_OT_check_updates)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

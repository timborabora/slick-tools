import os
import time

import bpy

from . import checks, core, presets


def _store_issues(context, issues, checked):
    state = context.window_manager.slick_check
    state.issues.clear()
    for issue in issues:
        item = state.issues.add()
        item.kind, item.obj_name, item.text = issue.kind, issue.obj_name, issue.text
    state.ran = True
    state.checked = checked


def _run_checks(context, objects):
    settings = context.scene.slick_export
    issues = checks.run(context, objects, settings)
    _store_issues(context, issues, len(core.collect_assets(objects, settings)))
    return issues


def _run(op, context, objects, skip_check=False):
    settings = context.scene.slick_export
    if settings.check_before_export and not skip_check:
        issues = _run_checks(context, objects)
        if issues:
            op.report({"WARNING"}, f"Export stopped: {len(issues)} issue"
                                   f"{'s' if len(issues) != 1 else ''} found, see Check")
            return {"CANCELLED"}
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

    skip_check: bpy.props.BoolProperty(options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        objects = list(context.selected_objects)
        _remember(context.scene.slick_export, objects)
        return _run(self, context, objects, self.skip_check)


class SLICK_OT_reexport(bpy.types.Operator):
    bl_idname = "slick.reexport"
    bl_label = "Re-Export"
    bl_description = "Export the same objects again with the current settings, whatever is selected now"
    bl_options = {"REGISTER"}

    skip_check: bpy.props.BoolProperty(options={"SKIP_SAVE", "HIDDEN"})

    @classmethod
    def poll(cls, context):
        return any(item.obj for item in context.scene.slick_export.last_export)

    def execute(self, context):
        objects = _last_objects(context)
        if not objects:
            self.report({"WARNING"}, "The last exported objects no longer exist")
            return {"CANCELLED"}
        return _run(self, context, objects, self.skip_check)


def _last_objects(context):
    scene_objects = set(context.scene.objects)
    return [i.obj for i in context.scene.slick_export.last_export
            if i.obj is not None and i.obj in scene_objects]


class SLICK_OT_check(bpy.types.Operator):
    bl_idname = "slick.check"
    bl_label = "Check Selection"
    bl_description = "Check the selected assets for common export problems"

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        issues = _run_checks(context, list(context.selected_objects))
        if issues:
            self.report({"WARNING"}, f"{len(issues)} issue{'s' if len(issues) != 1 else ''} found")
        else:
            self.report({"INFO"}, "All good")
        return {"FINISHED"}


class SLICK_OT_select_issue(bpy.types.Operator):
    bl_idname = "slick.select_issue"
    bl_label = "Select"
    bl_description = "Select this object"
    bl_options = {"UNDO"}

    obj_name: bpy.props.StringProperty(options={"HIDDEN"})

    def execute(self, context):
        obj = bpy.data.objects.get(self.obj_name)
        if obj is None or obj not in set(context.view_layer.objects):
            self.report({"WARNING"}, "Object not found in this view layer")
            return {"CANCELLED"}
        for o in context.selected_objects:
            o.select_set(False)
        obj.hide_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


_FIX_TEXT = {
    "DATA_NAME": "Rename the mesh to the object's name",
    "SCALE": "Apply the scale",
    "ROTATION": "Apply the rotation",
    "EMPTY_SLOTS": "Remove empty material slots",
}


class SLICK_OT_fix_issue(bpy.types.Operator):
    bl_idname = "slick.fix_issue"
    bl_label = "Fix"
    bl_description = "Fix this issue"
    bl_options = {"UNDO"}

    index: bpy.props.IntProperty(default=-1, options={"HIDDEN"})

    @classmethod
    def description(cls, context, props):
        issues = context.window_manager.slick_check.issues
        if props.index < 0 or props.index >= len(issues):
            return "Fix every issue that can be fixed automatically"
        return _FIX_TEXT.get(issues[props.index].kind, "Fix this issue")

    def execute(self, context):
        state = context.window_manager.slick_check
        targets = range(len(state.issues)) if self.index < 0 else [self.index]
        fixed, failed = [], []
        for i in targets:
            if i >= len(state.issues):
                continue
            item = state.issues[i]
            if not checks.can_fix(item.kind):
                continue
            obj = bpy.data.objects.get(item.obj_name)
            if obj is None:
                failed.append(f"{item.obj_name}: not found")
                continue
            error = checks.fix(context, item.kind, obj)
            if error:
                failed.append(f"{item.obj_name}: {error}")
            else:
                fixed.append(i)
        for i in sorted(fixed, reverse=True):
            state.issues.remove(i)
        for text in failed:
            self.report({"WARNING"}, text)
        if fixed:
            self.report({"INFO"}, f"Fixed {len(fixed)} issue{'s' if len(fixed) != 1 else ''}")
        return {"FINISHED"}


class SLICK_OT_clear_issues(bpy.types.Operator):
    bl_idname = "slick.clear_issues"
    bl_label = "Clear"
    bl_description = "Hide the check results"

    def execute(self, context):
        state = context.window_manager.slick_check
        state.issues.clear()
        state.ran = False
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
        _popup("Slick Export", f"Update failed: {str(exc).strip().splitlines()[-1]}", "ERROR")
        return None
    finally:
        try:
            prefs.active_repo = previous_active
        except (TypeError, ValueError):
            pass

    new_version = _installed_version()
    if new_version and new_version != old_version:
        _popup("Slick Export", f"Updated to {new_version}", "CHECKMARK")
    else:
        _popup("Slick Export", f"Up to date ({old_version})", "CHECKMARK")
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


classes = (SLICK_OT_export, SLICK_OT_reexport, SLICK_OT_check, SLICK_OT_select_issue,
           SLICK_OT_fix_issue, SLICK_OT_clear_issues, SLICK_OT_refresh_presets,
           SLICK_OT_open_folder, SLICK_OT_check_updates)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

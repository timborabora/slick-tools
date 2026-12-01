"""In-app update button: sync the Slick Tools repository and upgrade right away."""

import os

import bpy

TOOL_NAME = "Slick CLEAN"


def own_repo():
    """The extension repository this add-on was installed from, or (None, None)."""
    parts = __package__.split(".")
    if len(parts) < 3 or parts[0] != "bl_ext":
        return None, None
    for index, repo in enumerate(bpy.context.preferences.extensions.repos):
        if repo.module == parts[1]:
            return index, repo
    return None, None


def installed_version():
    import tomllib
    path = os.path.join(os.path.dirname(__file__), "blender_manifest.toml")
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh).get("version", "")
    except (OSError, ValueError):
        return ""


def _popup(text, icon="INFO"):
    wm = bpy.context.window_manager
    window = wm.windows[0] if wm.windows else None
    if window is None or bpy.app.background:
        print(f"{TOOL_NAME}: {text}")
        return
    with bpy.context.temp_override(window=window):
        wm.popup_menu(lambda self, _ctx: self.layout.label(text=text), title=TOOL_NAME, icon=icon)


def _update_now(repo_index, old_version):
    """Runs from a timer once the button's operator is done, because the
    update replaces this add-on's code."""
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
        _popup(f"Update failed: {str(exc).strip().splitlines()[-1]}", "ERROR")
        return None
    finally:
        try:
            prefs.active_repo = previous_active
        except (TypeError, ValueError):
            pass
    new_version = installed_version()
    if new_version and new_version != old_version:
        _popup(f"Updated to {new_version}", "CHECKMARK")
    else:
        _popup(f"Up to date ({old_version})", "CHECKMARK")
    return None


class SLICKCLEAN_OT_check_updates(bpy.types.Operator):
    bl_idname = "slick_clean.check_updates"
    bl_label = "Check for Updates"
    bl_description = "Look for a new version of the Slick tools and install it right away"

    def execute(self, context):
        if not bpy.app.online_access:
            self.report({"ERROR"}, "Turn on Allow Online Access in Preferences › System › Network")
            return {"CANCELLED"}
        index, repo = own_repo()
        if repo is None or not repo.use_remote_url:
            self.report({"WARNING"}, "Installed from a file. Add the Slick Tools repository "
                                     "in Get Extensions to receive updates")
            return {"CANCELLED"}
        self.report({"INFO"}, "Checking for updates…")
        version = installed_version()
        bpy.app.timers.register(lambda: _update_now(index, version), first_interval=0.1)
        return {"FINISHED"}


def register():
    bpy.utils.register_class(SLICKCLEAN_OT_check_updates)


def unregister():
    bpy.utils.unregister_class(SLICKCLEAN_OT_check_updates)

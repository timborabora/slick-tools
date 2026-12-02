import os
import re
import tempfile

import bpy

from . import link, uvio

LIVE_INTERVAL = 1.0   # seconds between checks while Live sync is on
_live = {"token": None, "pending": None}


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def exchange_path():
    name = bpy.path.display_name_from_filepath(bpy.data.filepath) or "untitled"
    name = re.sub(r"[^\w\-]+", "_", name)
    return os.path.join(tempfile.gettempdir(), "slick_rizom", f"{name}.obj")


def sent_objects(context):
    s = context.scene.slick_rizom
    return [bpy.data.objects[i.name] for i in s.sent
            if i.name in bpy.data.objects and bpy.data.objects[i.name].type == "MESH"]


def get_uvs(context, from_rizom=True):
    """Bring the UVs back. Returns (applied, failed list, edges marked)."""
    s = context.scene.slick_rizom
    objects = sent_objects(context)
    if not objects:
        raise link.LinkError("Nothing was sent to RizomUV from this scene yet")
    path = s.last_file or exchange_path()
    if from_rizom:
        link.save(path)
    if not os.path.isfile(path):
        raise link.LinkError("The exchange file is missing. Send the assets again")
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    transfer = uvio.Transfer(path)
    applied, failed, marked = 0, [], 0
    for obj in objects:
        ok, message = transfer.apply(obj, s.uv_map)
        if not ok:
            failed.append(f"{obj.name}: {message}")
            continue
        applied += 1
        if s.mark_seams or s.mark_sharp:
            marked += uvio.mark_from_islands(obj, s.uv_map, s.mark_seams, s.mark_sharp)
    return applied, failed, marked


class SLICKRIZOM_OT_send(bpy.types.Operator):
    bl_idname = "slick_rizom.send"
    bl_label = "Send to RizomUV"
    bl_description = "Send the selected meshes with their UVs to RizomUV. Starts RizomUV if needed"

    @classmethod
    def poll(cls, context):
        return any(o.type == "MESH" for o in context.selected_objects)

    def execute(self, context):
        s = context.scene.slick_rizom
        objects = [o for o in context.selected_objects if o.type == "MESH"]
        path = exchange_path()
        try:
            uvio.write_obj(context, objects, path, s.uv_map)
            link.load(path)
            if s.on_send == "UNFOLD":
                link.unfold()
        except (link.LinkError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        s.sent.clear()
        for obj in objects:
            s.sent.add().name = obj.name
        s.last_file = path
        _live["token"] = link.uv_token()
        self.report({"INFO"}, f"Sent {_plural(len(objects), 'mesh')} to RizomUV")
        return {"FINISHED"}


class SLICKRIZOM_OT_get(bpy.types.Operator):
    bl_idname = "slick_rizom.get"
    bl_label = "Get from RizomUV"
    bl_description = "Bring the UVs from RizomUV back onto the meshes you sent. "\
                     "Only the UVs change; modifiers, materials and names stay"
    bl_options = {"UNDO"}

    def execute(self, context):
        s = context.scene.slick_rizom
        try:
            applied, failed, marked = get_uvs(context, from_rizom=link.connected())
        except (link.LinkError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        for text in failed[:5]:
            self.report({"WARNING"}, text)
        if s.close_after_get and not failed:
            link.quit()
        self.report({"INFO"}, f"UVs updated on {_plural(applied, 'mesh')}"
                              + (f", {_plural(len(failed), 'skipped')}" if failed else ""))
        return {"FINISHED"}


class SLICKRIZOM_OT_reopen(bpy.types.Operator):
    bl_idname = "slick_rizom.reopen"
    bl_label = "Reopen Last"
    bl_description = "Load the last sent file into RizomUV again"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.slick_rizom.last_file)

    def execute(self, context):
        path = context.scene.slick_rizom.last_file
        if not os.path.isfile(path):
            self.report({"WARNING"}, "The last file is gone. Send the assets again")
            return {"CANCELLED"}
        try:
            link.load(path)
        except link.LinkError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class SLICKRIZOM_OT_close(bpy.types.Operator):
    bl_idname = "slick_rizom.close"
    bl_label = "Close RizomUV"
    bl_description = "Close the RizomUV that Slick RIZOM started"

    @classmethod
    def poll(cls, context):
        return link.connected()

    def execute(self, context):
        link.quit()
        context.scene.slick_rizom.live_sync = False
        return {"FINISHED"}


# --------------------------------------------------------------------------
# Live sync
# --------------------------------------------------------------------------

def _live_tick():
    scene = bpy.context.scene
    s = getattr(scene, "slick_rizom", None)
    if s is None or not s.live_sync:
        return None
    if not link.connected():
        return LIVE_INTERVAL * 3
    token = link.uv_token()
    if token is None or token == _live["token"]:
        _live["pending"] = None
        return LIVE_INTERVAL
    # Wait until the UVs stop changing for one interval, then fetch once.
    if _live["pending"] != token:
        _live["pending"] = token
        return LIVE_INTERVAL
    try:
        get_uvs(bpy.context, from_rizom=True)
        _live["token"] = token
    except (link.LinkError, RuntimeError) as exc:
        print(f"Slick RIZOM live sync: {exc}")
    _live["pending"] = None
    return LIVE_INTERVAL


def live_sync_update():
    if bpy.app.timers.is_registered(_live_tick):
        bpy.app.timers.unregister(_live_tick)
    s = bpy.context.scene.slick_rizom
    if s.live_sync:
        _live["token"] = link.uv_token()
        bpy.app.timers.register(_live_tick, first_interval=LIVE_INTERVAL)


classes = (SLICKRIZOM_OT_send, SLICKRIZOM_OT_get, SLICKRIZOM_OT_reopen, SLICKRIZOM_OT_close)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    if bpy.app.timers.is_registered(_live_tick):
        bpy.app.timers.unregister(_live_tick)
    link.forget()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

"""Pull pairs apart for baking, and put everything back afterwards."""

from mathutils import Matrix, Vector

from .pairs import world_bounds

MIN_GAP = 0.5   # m between pairs


def _roots(objects):
    """Objects whose parent is not moved too. Children follow their parent."""
    chosen = set(objects)
    roots = []
    for obj in objects:
        parent = obj.parent
        while parent is not None and parent not in chosen:
            parent = parent.parent
        if parent is None:
            roots.append(obj)
    return roots


def _animated_location(obj):
    ad = obj.animation_data
    if ad is None:
        return False
    if any(d.data_path == "location" for d in ad.drivers):
        return True
    action = ad.action
    if action is None:
        return False
    try:
        from bpy_extras.anim_utils import action_get_channelbag_for_slot
        bag = action_get_channelbag_for_slot(action, ad.action_slot)
        curves = bag.fcurves if bag else []
    except (ImportError, AttributeError):
        curves = getattr(action, "fcurves", [])
    return any(fc.data_path == "location" for fc in curves)


def marked(scene):
    return {m.name.lower() for m in scene.slick_bake.explode_marks}


def set_mark(scene, base, on):
    marks = scene.slick_bake.explode_marks
    for i, m in enumerate(marks):
        if m.name.lower() == base.lower():
            if not on:
                marks.remove(i)
            return
    if on:
        marks.add().name = base


def explode(scene, pairs):
    """Move only the marked pairs out of the assembly; everything else stays put,
    so ambient occlusion between the static parts stays correct.

    Marked pairs are lined up along +X next to the static parts. Remembers where
    everything was. Returns (moved objects, skipped object names).
    """
    settings = scene.slick_bake
    if settings.exploded:
        restore(scene)
    marks = marked(scene)
    complete = [p for p in pairs if p.complete]
    moving = [p for p in complete if p.base.lower() in marks]
    staying = [p for p in complete if p.base.lower() not in marks]
    if not moving:
        return [], []

    boxes = [(p, *world_bounds(p.objects)) for p in moving]
    every = [world_bounds(p.objects) for p in complete]
    biggest = max((hi - lo).length for lo, hi in every)
    gap = max(MIN_GAP, biggest * 0.25)

    if staying:
        cursor = max(world_bounds(p.objects)[1].x for p in staying) + gap
    else:
        cursor = boxes[0][1].x

    moved, skipped = [], []
    settings.saved.clear()
    for pair, lo, hi in boxes:
        offset = Vector((cursor - lo.x, 0, 0))
        cursor += (hi.x - lo.x) + gap
        if offset.length < 1e-9:
            continue
        for obj in _roots(pair.objects):
            if _animated_location(obj):
                skipped.append(obj.name)
                continue
            item = settings.saved.add()
            item.obj = obj
            item.matrix = [v for row in obj.matrix_world for v in row]
            world = obj.matrix_world.copy()
            world.translation += offset
            obj.matrix_world = world
            moved.append(obj)
    settings.exploded = bool(moved)
    return moved, skipped


def restore(scene):
    settings = scene.slick_bake
    count = 0
    for item in settings.saved:
        obj = item.obj
        if obj is None:
            continue
        m = item.matrix
        obj.matrix_world = Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
        count += 1
    settings.saved.clear()
    settings.exploded = False
    return count

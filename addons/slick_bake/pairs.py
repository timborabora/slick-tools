"""Find low/high pairs by name and check them before baking."""

import re

import bpy
from mathutils import Vector

GEOMETRY = {"MESH", "CURVE", "SURFACE", "FONT", "META"}

# "Crate_low", "Crate_high", "Crate_high_lid", "Crate_low.001" ...
_NAME = re.compile(r"^(?P<base>.+?)_(?P<kind>low|high)(?:[_.].*)?$", re.IGNORECASE)

ERROR, WARNING = "ERROR", "WARNING"


class Pair:
    def __init__(self, base):
        self.base = base
        self.lows = []
        self.highs = []
        self.issues = []    # (severity, text)

    @property
    def objects(self):
        return self.lows + self.highs

    @property
    def complete(self):
        return bool(self.lows and self.highs)

    @property
    def severity(self):
        levels = {s for s, _ in self.issues}
        if ERROR in levels:
            return ERROR
        if WARNING in levels:
            return WARNING
        return "OK"


def parse(name):
    """("Crate", "low") for "Crate_low", or None."""
    m = _NAME.match(name)
    if not m:
        return None
    return m.group("base"), m.group("kind").lower()


def scope_objects(context, scope):
    view_layer = context.view_layer
    if scope == "SELECTED":
        return list(context.selected_objects)
    if scope == "VISIBLE":
        return [o for o in view_layer.objects if o.visible_get(view_layer=view_layer)]
    return list(view_layer.objects)


def find(context, scope):
    """Pairs for the objects in scope. Partners are found in the whole view layer,
    so selecting only the lows is enough."""
    in_scope = scope_objects(context, scope)
    wanted = {parsed[0].lower() for o in in_scope
              if o.type in GEOMETRY and (parsed := parse(o.name))}
    pairs = {}
    for obj in context.view_layer.objects:
        if obj.type not in GEOMETRY:
            continue
        parsed = parse(obj.name)
        if not parsed or parsed[0].lower() not in wanted:
            continue
        key = parsed[0].lower()
        pair = pairs.setdefault(key, Pair(parsed[0]))
        (pair.lows if parsed[1] == "low" else pair.highs).append(obj)
    result = sorted(pairs.values(), key=lambda p: p.base.lower())
    for pair in result:
        pair.lows.sort(key=lambda o: o.name)
        pair.highs.sort(key=lambda o: o.name)
        _check(pair)
    return result


def world_bounds(objects):
    pts = []
    for obj in objects:
        pts.extend(obj.matrix_world @ Vector(c) for c in obj.bound_box)
    if not pts:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _check(pair):
    if not pair.highs:
        pair.issues.append((WARNING, "No high poly"))
    if not pair.lows:
        pair.issues.append((WARNING, "No low poly"))
    for low in pair.lows:
        if low.type == "MESH" and not low.data.uv_layers:
            pair.issues.append((ERROR, f"{low.name} has no UV map"))
    if pair.complete:
        a, b = world_bounds(pair.lows), world_bounds(pair.highs)
        size = max((a[1] - a[0]).length, (b[1] - b[0]).length, 1e-6)
        centre_gap = ((a[0] + a[1]) - (b[0] + b[1])).length / 2
        if centre_gap > size * 0.25:
            pair.issues.append((WARNING, "Low and high don't line up"))


# --------------------------------------------------------------------------
# Results shown in the panel (window manager, never saved)
# --------------------------------------------------------------------------

def store(context, pairs):
    state = context.window_manager.slick_bake
    state.pairs.clear()
    for pair in pairs:
        item = state.pairs.add()
        item.name = pair.base
        item.lows = len(pair.lows)
        item.highs = len(pair.highs)
        item.severity = pair.severity
        item.message = pair.issues[0][1] if pair.issues else ""
        item.more = max(len(pair.issues) - 1, 0)
        for obj in pair.objects:
            item.objects.add().name = obj.name
    state.ran = True


def objects_of(context, base):
    state = context.window_manager.slick_bake
    for item in state.pairs:
        if item.name == base:
            return [bpy.data.objects[e.name] for e in item.objects if e.name in bpy.data.objects]
    return []

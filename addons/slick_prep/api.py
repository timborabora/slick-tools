"""Small interface for other Slick tools (Slick EXPORT uses it).

Other add-ons find this module through ``sys.modules`` and only call it
when Slick PREP is enabled, so there is no hard dependency either way.
"""

import bpy

from . import engine
from .rules import BY_ID, ERROR, INFO, RULES, WARNING

API_VERSION = 1
TOOL_NAME = "Slick PREP"


class Summary:
    def __init__(self, found):
        self.counts = {ERROR: 0, WARNING: 0, INFO: 0}
        self.lines = []  # (severity, rule label, object name, count)
        for rule_id, per_object in found.items():
            rule = BY_ID[rule_id]
            for name, count in per_object.items():
                self.counts[rule.severity] += count
                self.lines.append((rule.severity, rule.label, name, count))

    @property
    def errors(self):
        return self.counts[ERROR]

    @property
    def warnings(self):
        return self.counts[WARNING]

    @property
    def notes(self):
        return self.counts[INFO]


def is_enabled():
    return getattr(bpy.types.WindowManager, "slick_prep", None) is not None


def check(context, objects):
    """Check these objects. The results also show up in the Slick PREP panel."""
    engine.ensure_object_mode(context)
    return Summary(engine.run(context, list(objects)))


def fix_safe(context, objects):
    """Run Fix All Safe on these objects. Returns (fixed count, error texts)."""
    engine.ensure_object_mode(context)
    engine.run(context, list(objects))
    return engine.fix(context, {r.id for r in RULES if r.safe})


def show_panel(context):
    """Switch the sidebar of the current 3D Viewport to the Slick PREP tab."""
    area = context.area
    if area is None or area.type != "VIEW_3D":
        return False
    for region in area.regions:
        if region.type == "UI":
            try:
                region.active_panel_category = TOOL_NAME
                return True
            except (TypeError, ValueError):
                return False
    return False

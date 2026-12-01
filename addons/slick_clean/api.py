"""Small interface for other Slick tools (Slick EXPORT uses it).

Other add-ons find this module through ``sys.modules`` and only call it
when Slick CLEAN is enabled, so there is no hard dependency either way.
"""

import bpy

from . import engine
from .rules import BY_ID, ERROR, INFO, WARNING

API_VERSION = 2
TOOL_NAME = "Slick CLEAN"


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
    return getattr(bpy.types.WindowManager, "slick_clean", None) is not None


def check(context, objects):
    """Check these objects. The results also show up in the Slick CLEAN panel."""
    engine.ensure_object_mode(context)
    return Summary(engine.run(context, list(objects)))


def clean(context, objects):
    """Press the Clean button for these objects. Returns a CleanReport."""
    return engine.clean(context, objects)


def show_panel(context):
    """Switch the sidebar of the current 3D Viewport to the Slick CLEAN tab."""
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

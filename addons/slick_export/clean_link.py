"""Optional link to Slick CLEAN. Everything here is skipped when CLEAN isn't enabled."""

import sys
import time

from . import core

# Last CLEAN check result, so the panel can show it without checking on every redraw.
status = {"key": None, "errors": 0, "warnings": 0, "notes": 0, "time": "", "blocked": False}


def api():
    """Slick CLEAN's interface module, or None when CLEAN isn't enabled."""
    for name, module in list(sys.modules.items()):
        if not name.endswith("slick_clean.api"):
            continue
        try:
            if getattr(module, "API_VERSION", 0) >= 2 and module.is_enabled():
                return module
        except Exception:  # a half-unloaded add-on must never break the export panel
            continue
    return None


def export_objects(context, objects, settings):
    """The objects that would end up in the exported files."""
    view_layer = context.view_layer
    in_layer = set(view_layer.objects)
    seen, result = set(), []
    for asset in core.collect_assets(objects, settings):
        for obj in asset.objects:
            if obj in seen or obj not in in_layer:
                continue
            if not settings.include_hidden and not obj.visible_get(view_layer=view_layer):
                continue
            seen.add(obj)
            result.append(obj)
    return result


def key_for(objects):
    return tuple(sorted(o.name for o in objects))


def remember(objects, summary, blocked=False):
    status.update(key=key_for(objects), errors=summary.errors, warnings=summary.warnings,
                  notes=summary.notes, time=time.strftime("%H:%M"), blocked=blocked)


def forget():
    status.update(key=None, blocked=False)

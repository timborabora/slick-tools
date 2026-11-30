"""Find and read Blender operator presets without executing them.

Blender stores export presets as small Python files with lines like
``op.use_selection = True``. Running those files would run arbitrary
code, so they are parsed with ``ast.literal_eval`` instead.
"""

import ast
import hashlib
import os
import time

import bpy

from .formats import FORMATS

ADDON_PRESET_DIR = os.path.join(os.path.dirname(__file__), "presets")
NONE_ID = "__NONE__"

_cache = {}          # format key -> (timestamp, [(id, label, path)])
_CACHE_SECONDS = 3.0


def _search_dirs(fmt):
    dirs = []
    prefs = _prefs()
    if prefs and prefs.extra_preset_dir:
        extra = bpy.path.abspath(prefs.extra_preset_dir)
        dirs.append(("Shared", os.path.join(extra, fmt.preset_subdir)))
        dirs.append(("Shared", os.path.join(extra, fmt.op_path)))
    dirs.append(("Slick", os.path.join(ADDON_PRESET_DIR, fmt.op_path)))
    for path in bpy.utils.preset_paths(fmt.preset_subdir):
        dirs.append(("", path))
    return dirs


def _prefs():
    addon = bpy.context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def list_presets(format_key, force=False):
    """Return [(id, label, filepath)] for a format, cached for a few seconds."""
    now = time.monotonic()
    cached = _cache.get(format_key)
    if cached and not force and now - cached[0] < _CACHE_SECONDS:
        return cached[1]

    fmt = FORMATS[format_key]
    found, seen = [], set()
    for source, folder in _search_dirs(fmt):
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            label = bpy.path.display_name(name[:-3], title_case=False)
            if label in seen:
                continue  # first folder wins, shared presets beat local ones
            seen.add(label)
            # The id is the preset name, not its path: paths differ per workstation.
            found.append((label, f"{label}  ({source})" if source else label, path))

    _cache[format_key] = (now, found)
    return found


def clear_cache():
    _cache.clear()


def resolve(format_key, name):
    """Preset name -> file path on this machine, or None."""
    if not name or name == NONE_ID:
        return None
    for preset_id, _label, path in list_presets(format_key):
        if preset_id == name:
            return path
    return None


def read_preset(path):
    """Return the operator settings stored in a preset file as a dict."""
    settings = {}
    if not path or path == NONE_ID or not os.path.isfile(path):
        return settings
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError:
        return settings
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                and target.value.id == "op"):
            try:
                settings[target.attr] = ast.literal_eval(node.value)
            except (ValueError, SyntaxError, TypeError):
                pass  # skip anything that is not a plain value
    return settings


def preset_fingerprint(path):
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "rb") as fh:
        return hashlib.blake2b(fh.read(), digest_size=8).hexdigest()

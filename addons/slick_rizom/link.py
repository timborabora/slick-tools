"""Connection to RizomUV through RizomUVLink.

RizomUVLink is the Python module Rizom Lab ships with RizomUV 2027 and newer
(MIT licence). It is loaded from the user's own RizomUV installation.
"""

import glob
import importlib
import os
import sys

_link = None        # the CRizomUVLink instance while connected
_module = None
_started_by_us = False


class LinkError(RuntimeError):
    pass


def _prefs():
    import bpy
    addon = bpy.context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def candidate_dirs():
    """RizomUVLink folders, newest RizomUV first."""
    found = []
    prefs = _prefs()
    if prefs and prefs.rizom_dir:
        import bpy
        base = bpy.path.abspath(prefs.rizom_dir)
        found += [os.path.join(base, "RizomUVLink"), base,
                  os.path.join(base, "Contents", "Resources", "RizomUVLink")]
    if sys.platform == "win32":
        found += _registry_dirs()
        for env in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            root = os.environ.get(env)
            if root:
                found += sorted(glob.glob(os.path.join(root, "Rizom Lab", "RizomUV*", "RizomUVLink")),
                                reverse=True)
    elif sys.platform == "darwin":
        found += sorted(glob.glob("/Applications/RizomUV*.app/Contents/Resources/RizomUVLink"),
                        reverse=True)
    seen, result = set(), []
    for path in found:
        path = os.path.normpath(path)
        if path not in seen and _import_root(path):
            seen.add(path)
            result.append(path)
    return result


def _import_root(folder):
    """Folder to put on sys.path so that "import RizomUVLink" works, or None.

    Handles both layouts: the folder is the package itself (has __init__.py),
    or it holds the module (RizomUVLink.py, a compiled RizomUVLink.*.pyd/.so,
    or a RizomUVLink package inside).
    """
    if not os.path.isdir(folder):
        return None
    if os.path.isfile(os.path.join(folder, "__init__.py")):
        return os.path.dirname(folder)
    inner = os.path.join(folder, "RizomUVLink")
    if os.path.isfile(inner + ".py") or os.path.isfile(os.path.join(inner, "__init__.py")):
        return folder
    for name in os.listdir(folder):
        if name.startswith("RizomUVLink") and name.endswith((".pyd", ".so")):
            return folder
    return None


def _registry_dirs():
    try:
        import winreg
    except ImportError:
        return []
    dirs = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            root = winreg.OpenKey(hive, r"SOFTWARE\Rizom Lab")
        except OSError:
            continue
        subkeys = []
        i = 0
        while True:
            try:
                subkeys.append(winreg.EnumKey(root, i))
            except OSError:
                break
            i += 1
        for name in sorted(subkeys, reverse=True):
            try:
                key = winreg.OpenKey(root, name)
            except OSError:
                continue
            j = 0
            while True:
                try:
                    _n, value, _t = winreg.EnumValue(key, j)
                except OSError:
                    break
                j += 1
                if isinstance(value, str) and value:
                    folder = value if os.path.isdir(value) else os.path.dirname(value)
                    if os.path.isdir(folder):
                        dirs.append(os.path.join(folder, "RizomUVLink"))
    return dirs


def module():
    """Import RizomUVLink from the RizomUV installation."""
    global _module
    if _module is not None:
        return _module
    dirs = candidate_dirs()
    if not dirs:
        raise LinkError("RizomUVLink not found. Set the RizomUV folder in the add-on preferences "
                        "(needs RizomUV 2027 or newer)")
    errors = []
    for folder in dirs:
        root = _import_root(folder)
        if root not in sys.path:
            sys.path.insert(0, root)
        try:
            mod = importlib.import_module("RizomUVLink")
            if not hasattr(mod, "CRizomUVLink"):
                raise ImportError("CRizomUVLink missing")
            _module = mod
            return _module
        except ImportError as exc:
            errors.append(f"{folder}: {exc}")
            sys.modules.pop("RizomUVLink", None)
            if root in sys.path:
                sys.path.remove(root)
    raise LinkError("Could not load RizomUVLink. " + "; ".join(errors[:2]))


_check = {"time": 0.0, "ok": False}


def connected(max_age=0.0):
    """Is RizomUV still there? The panel passes max_age so redraws stay cheap."""
    import time
    if _link is None:
        return False
    now = time.monotonic()
    if max_age and now - _check["time"] < max_age:
        return _check["ok"]
    try:
        _link.RizomUVVersion()
        ok = True
    except Exception:
        ok = False
    _check.update(time=now, ok=ok)
    return ok


def connect():
    """Return a live link, starting RizomUV if needed."""
    global _link, _started_by_us
    if connected():
        return _link
    mod = module()
    link = mod.CRizomUVLink()
    prefs = _prefs()
    kwargs = {}
    if prefs and prefs.rizom_exe:
        import bpy
        exe = bpy.path.abspath(prefs.rizom_exe)
        if os.path.isfile(exe):   # a folder here is a mistake: let RizomUV be found on its own
            kwargs["exePath"] = exe
    try:
        link.RunRizomUV(**kwargs)
    except Exception as exc:
        raise LinkError(f"Could not start RizomUV: {_short(exc)}") from exc
    _link = link
    _started_by_us = True
    _version["text"] = ""
    _check.update(time=0.0)
    return _link


_version = {"text": ""}


def version():
    if not _version["text"] and _link is not None:
        try:
            _version["text"] = str(_link.RizomUVVersion())
        except Exception:
            return ""
    return _version["text"]


def uv_token():
    """Number that changes whenever the UVs in RizomUV change."""
    try:
        return _link.GetVersion("Lib.Mesh.UVW")
    except Exception:
        return None


def load(path):
    link = connect()
    _call(link.Load, {"File": {"Path": path, "XYZUVW": True, "ImportGroups": True,
                               "UVWProps": True}})


def save(path):
    if not connected():
        raise LinkError("RizomUV is not connected. Send the assets first")
    _call(_link.Save, {"File": {"Path": path, "UVWProps": True}})


def unfold():
    _call(connect().Unfold, {"WorkingSet": "Visible", "PrimType": "Island"})


def quit():
    global _link, _started_by_us
    if _link is not None:
        try:
            _link.Quit({})
        except Exception:
            pass
    _link = None
    _started_by_us = False


def forget():
    """Drop the connection without closing RizomUV (e.g. on add-on unload)."""
    global _link
    _link = None


def _call(fn, args):
    try:
        return fn(args)
    except Exception as exc:
        raise LinkError(f"RizomUV: {_short(exc)}") from exc


def _short(exc):
    text = str(exc).strip()
    return text.splitlines()[-1] if text else type(exc).__name__

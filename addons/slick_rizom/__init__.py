"""Slick RIZOM: send meshes to RizomUV and bring only the UVs back.

Part of Slick Tools. Uses RizomUVLink from the user's RizomUV 2027+ installation.
"""

from . import ops, props, ui, updater

_modules = (props, updater, ops, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()

"""Slick Export: export each selected asset at the world origin with your own presets.

Part of Slick Addons.
"""

from . import ops, props, ui

_modules = (props, ops, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()

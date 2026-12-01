"""Slick BAKE: low/high pairs, explode and one low + one high FBX for baking.

Part of Slick Tools.
"""

from . import ops, props, ui, updater

_modules = (props, updater, ops, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()

"""Slick PREP: lists everything that could go wrong with your assets before export.

Part of Slick Tools.
"""

from . import api, highlight, ops, props, ui, updater  # noqa: F401  (api is used by Slick EXPORT)

_modules = (props, updater, ops, ui, highlight)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()

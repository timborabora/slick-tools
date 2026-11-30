"""Slick PREP: lists everything that could go wrong with your assets before export.

Part of Slick Tools.
"""

from . import highlight, ops, props, ui, updater

_modules = (props, updater, ops, ui, highlight)


def register():
    for module in _modules:
        module.register()


def unregister():
    for module in reversed(_modules):
        module.unregister()

# SPDX-License-Identifier: GPL-3.0-or-later
"""BlendProbe extension entry point. Keep protocol imports usable outside Blender."""


def register():
    from . import ui

    ui.register()


def unregister():
    from . import ui

    ui.unregister()

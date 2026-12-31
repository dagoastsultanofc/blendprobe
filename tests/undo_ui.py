"""Disposable GUI process only: blender --factory-startup -P tests/undo_ui.py -- result.txt"""

import os
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blendprobe
from blendprobe import bridge, ui

result = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
os.environ["BLENDPROBE_DIR"] = str(result.parent / "test-ipc")


def check():
    try:
        blendprobe.register()
        assert bpy.ops.blendprobe.report(images=False) == {"FINISHED"}
        assert (ui.last_folder / "audit.json").is_file()
        assert bpy.ops.blendprobe.session(action="START") == {"FINISHED"}
        assert bridge.session and not bridge.allow_edits
        assert bpy.ops.blendprobe.session(action="EDIT") == {"FINISHED"}
        assert bridge.allow_edits
        assert bpy.context.preferences.edit.use_global_undo
        area = next(a for a in bpy.context.window.screen.areas if a.type == "VIEW_3D")
        with bpy.context.temp_override(area=area):
            bpy.ops.ed.undo_push(message="Baseline")
        bridge.dispatch("edit_mesh", {"name": "Cube", "location": [3, 4, 5], "apply": True})
        assert bpy.data.objects["Cube"].location.z == 5
        with bpy.context.temp_override(area=area):
            assert bpy.ops.ed.undo() == {"FINISHED"}
            assert bpy.data.objects["Cube"].location.z == 0
            assert bpy.ops.ed.redo() == {"FINISHED"}
            assert bpy.data.objects["Cube"].location.z == 5
        assert len(bridge.dispatch("capture_views", {"size": 128})) == 4
        assert bpy.ops.blendprobe.report(images=True) == {"FINISHED"}
        assert len(list(ui.last_folder.glob("*.png"))) == 4
        assert bpy.context.window.scene.name == "Scene"
        assert bpy.ops.blendprobe.session(action="STOP") == {"FINISHED"}
        assert not bridge.allow_edits and bridge.session is None
        blendprobe.unregister()
        result.write_text("PASS: UI apply, undo, redo, capture and disable")
    except Exception:
        result.write_text(traceback.format_exc())
    bpy.ops.wm.quit_blender()


if bpy.data.filepath or bpy.data.is_dirty or bpy.app.background or result.exists():
    raise RuntimeError("Use a fresh GUI instance and a new output path")
bpy.app.timers.register(check, first_interval=1.0)

# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar operations are available even without the external MCP package."""

import json
import tempfile
from pathlib import Path

import bpy

from . import bridge
from .tools.context import inspect_scene
from .tools.mesh_audit import audit_meshes
from .tools.viewport import capture

last_folder = None
summary = ""


class BLENDPROBE_OT_report(bpy.types.Operator):
    """Use selected meshes, or all visible meshes if nothing is selected"""

    bl_idname = "blendprobe.report"
    bl_label = "Create Review"

    images: bpy.props.BoolProperty(default=False)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        global last_folder, summary
        try:
            names = [ob.name for ob in context.selected_objects if ob.type == "MESH"]
            if context.selected_objects and not names:
                raise ValueError("Select mesh objects or clear the selection")
            last_folder = Path(tempfile.mkdtemp(prefix="blendprobe-review-"))
            summary = ""
            if self.images:
                images = capture(last_folder, names or None)
                summary = f"{len(images)} PNG views ready"
            else:
                report = audit_meshes(names or None)
                count = sum(bool(row["issues"]) for row in report["objects"])
                summary = f"{count} of {len(report['objects'])} meshes flagged"
                report["context"] = inspect_scene(names or None, limit=50)
                (last_folder / "audit.json").write_text(
                    json.dumps(report, indent=2), encoding="utf8"
                )
            self.report({"INFO"}, f"{summary} in {last_folder}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class BLENDPROBE_OT_session(bpy.types.Operator):
    """Start read-only, toggle edit access, or end this local session"""

    bl_idname = "blendprobe.session"
    bl_label = "Local MCP Session"

    action: bpy.props.EnumProperty(
        items=[("START", "Start", ""), ("STOP", "Stop", ""), ("EDIT", "Toggle edit access", "")]
    )

    def execute(self, context):
        try:
            if self.action == "START":
                bridge.start()
            elif self.action == "STOP":
                bridge.stop()
            elif bridge.session:
                bridge.allow_edits = not bridge.allow_edits
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class BLENDPROBE_PT_review(bpy.types.Panel):
    bl_label = "BlendProbe"
    bl_idname = "BLENDPROBE_PT_review"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "BlendProbe"

    def draw(self, context):
        layout = self.layout
        layout.label(text="Selected meshes or all visible")
        layout.operator("blendprobe.report", text="Audit Meshes", icon="VIEWZOOM").images = False
        layout.operator(
            "blendprobe.report", text="Capture Four Views", icon="CAMERA_DATA"
        ).images = True
        if last_folder:
            if summary:
                layout.label(text=summary)
            layout.operator(
                "wm.path_open", text="Open Last Report Folder", icon="FILE_FOLDER"
            ).filepath = str(last_folder)
        box = layout.box()
        box.label(text="Local MCP bridge")
        if bridge.session:
            box.label(text="Edits allowed" if bridge.allow_edits else "Read only", icon="LINKED")
            text = "Disable Edits" if bridge.allow_edits else "Allow Edits"
            box.operator("blendprobe.session", text=text).action = "EDIT"
            box.operator("blendprobe.session", text="Stop Bridge").action = "STOP"
        else:
            box.operator("blendprobe.session", text="Start Bridge").action = "START"


CLASSES = (
    bridge.BLENDPROBE_OT_apply,
    BLENDPROBE_OT_report,
    BLENDPROBE_OT_session,
    BLENDPROBE_PT_review,
)


def register():
    registered = []
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
            registered.append(cls)
        bpy.app.handlers.load_pre.append(bridge.stop)
    except Exception:
        for cls in reversed(registered):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    bridge.stop()
    if bridge.stop in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(bridge.stop)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)

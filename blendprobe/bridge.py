# SPDX-License-Identifier: GPL-3.0-or-later
"""One bounded request per Blender timer tick. No bpy calls on worker threads."""

import base64
import json
import re
import tempfile
import time
import traceback
from uuid import uuid4

import bpy
from bpy.app.handlers import persistent

from . import protocol
from .tools.assembly import inspect_assembly
from .tools.context import inspect_scene
from .tools.edits import edit
from .tools.mesh_audit import audit_meshes
from .tools.viewport import capture

session = None
allow_edits = False
last_heartbeat = 0
outcome = None


class BLENDPROBE_OT_apply(bpy.types.Operator):
    """Apply one preflighted local edit with Blender Undo"""

    bl_idname = "blendprobe.apply"
    bl_label = "BlendProbe Edit"
    bl_options = {"UNDO", "INTERNAL"}

    payload: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        global outcome
        if not allow_edits or not context.preferences.edit.use_global_undo:
            outcome = "Enable edits and Global Undo first"
            return {"CANCELLED"}
        try:
            outcome = edit(**json.loads(self.payload), preview=False)
            return {"FINISHED"}
        except Exception as exc:
            outcome = str(exc)
            return {"CANCELLED"}


def dispatch(tool, params):
    global outcome
    if not isinstance(params, dict):
        raise ValueError("Expected an object of tool arguments")
    if tool == "inspect_scene":
        return inspect_scene(**params)
    if tool == "inspect_assembly":
        return inspect_assembly(**params)
    if tool == "audit_meshes":
        return audit_meshes(**params)
    if tool == "capture_views":
        with tempfile.TemporaryDirectory(prefix="blendprobe-") as directory:
            files = capture(directory, **params)
            return {
                key: base64.b64encode(path.read_bytes()).decode("ascii")
                for key, path in files.items()
            }
    if tool == "edit_mesh":
        apply = params.get("apply", False)
        if type(apply) is not bool:
            raise ValueError("apply must be boolean")
        args = {k: v for k, v in params.items() if k != "apply"}
        preview = edit(**args, preview=True)
        if not apply:
            return preview
        if not allow_edits:
            raise PermissionError("Read-only session. Enable edits in the BlendProbe panel")
        outcome = None
        status = bpy.ops.blendprobe.apply("EXEC_DEFAULT", True, payload=json.dumps(args))
        if "FINISHED" not in status:
            raise RuntimeError(outcome or "Edit cancelled")
        return outcome
    raise ValueError("Unknown tool")


def process(path):
    answer = path.with_suffix(".reply")
    try:
        request = protocol.read(path, protocol.MAX_REQUEST)
        if not 0 < request["expires"] - time.time() <= 16:
            raise ValueError("Expired request")
        path.unlink()  # Claim before execution. Never replay an edit on a failed response.
        result = dispatch(request["tool"], request["params"])
        protocol.publish(answer, {"result": result}, protocol.MAX_REPLY)
    except Exception as exc:
        path.unlink(missing_ok=True)
        protocol.publish(
            answer, {"error": f"{type(exc).__name__}: {str(exc)[:500]}"}, protocol.MAX_REPLY
        )


def tick():
    global last_heartbeat
    if session is None:
        return None
    try:
        if time.monotonic() - last_heartbeat > 2:
            (session / "alive").touch()
            last_heartbeat = time.monotonic()
            for reply in session.glob("*.reply"):
                if time.time() - reply.stat().st_mtime > 120:
                    reply.unlink(missing_ok=True)
        if not bpy.app.is_job_running("RENDER") and not bpy.app.is_job_running("COMPOSITE"):
            for path in session.glob("*.ask"):
                if re.fullmatch(r"[a-f0-9]{32}", path.stem):
                    process(path)
                    break
    except FileNotFoundError:
        if not session.is_dir():
            stop()
            return None
    except Exception:
        traceback.print_exc()
        stop()
        return None
    return 0.12


def start():
    global session, allow_edits
    if session is not None:
        return
    directory = protocol.root() / ("session-" + uuid4().hex)
    directory.mkdir(mode=0o700)
    session = directory
    allow_edits = False
    try:
        (session / "alive").touch()
        bpy.app.timers.register(tick, first_interval=0.1)
    except Exception:
        stop()
        raise


@persistent
def stop(*_):
    global session, allow_edits
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    folder, session, allow_edits = session, None, False
    if folder and folder.is_dir():
        for file in folder.iterdir():
            if file.name == "alive" or re.fullmatch(r"[a-f0-9]{32}\.(ask|reply)", file.name):
                file.unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass  # A concurrent client may still be cleaning up its temporary file.

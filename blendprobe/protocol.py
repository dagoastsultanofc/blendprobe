# SPDX-License-Identifier: GPL-3.0-or-later
"""Local, same-user message exchange shared by Blender and the stdio server.

One private directory per running session. Atomic renames prevent torn reads.
No listening socket, background thread, model credentials or remote file paths.
"""

import json
import os
import stat
import time
from pathlib import Path
from uuid import uuid4

MAX_REQUEST = 32 * 1024
MAX_REPLY = 24 * 1024 * 1024


def root():
    override = os.getenv("BLENDPROBE_DIR")
    if override:
        folder = Path(override)
    elif os.name == "nt":
        folder = Path(os.environ["LOCALAPPDATA"]) / "BlendProbe" / "ipc"
    else:
        folder = (
            Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "blendprobe" / "ipc"
        )
    if not folder.is_absolute():
        raise ValueError("Use an absolute local directory for BlendProbe")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise PermissionError("Expected a private directory, not a link")
    if os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise PermissionError("BlendProbe IPC directory must be user-owned and mode 0700")
    return folder


def publish(path, value, maximum):
    data = json.dumps(value, allow_nan=False, separators=(",", ":")).encode()
    if len(data) > maximum:
        raise ValueError("Message too large. Request fewer objects or smaller images")
    temp = path.with_suffix(".part-" + uuid4().hex)
    try:
        with temp.open("xb") as handle:
            handle.write(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def read(path, maximum):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Expected a regular file")
    with path.open("rb") as handle:
        data = handle.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Message exceeds size limit")
    return json.loads(data)


def active():
    live = []
    for path in root().glob("session-*"):
        try:
            if not path.is_symlink() and time.time() - (path / "alive").stat().st_mtime < 10:
                live.append(path)
        except FileNotFoundError:
            continue
    if len(live) != 1:
        raise RuntimeError(
            "Start the bridge in exactly one Blender window and wait for Blender to be idle"
        )
    return live[0]


def request(tool, **params):
    session = active()
    key = uuid4().hex
    query = session / (key + ".ask")
    answer = session / (key + ".reply")
    deadline = time.monotonic() + 90
    publish(query, {"tool": tool, "params": params, "expires": time.time() + 15}, MAX_REQUEST)
    try:
        while time.monotonic() < deadline:
            if answer.is_file():
                result = read(answer, MAX_REPLY)
                if "error" in result:
                    raise RuntimeError(result["error"])
                return result["result"]
            if not (session / "alive").exists():
                raise RuntimeError("Blender stopped the bridge. Inspect the scene before retrying")
            time.sleep(0.05)
        raise TimeoutError("Blender did not respond. Check the scene before retrying an edit")
    finally:
        query.unlink(missing_ok=True)
        answer.unlink(missing_ok=True)

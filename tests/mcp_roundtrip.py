"""Real stdio client -> server -> local Blender process -> text and PNGs."""

import asyncio
import os
import subprocess
import sys
import tempfile
import time
from base64 import b64decode
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


async def run_client(folder):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "mcp_server.py")],
        env={"BLENDPROBE_DIR": str(folder)},
    )
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()
        assert {t.name for t in (await client.list_tools()).tools} == {
            "inspect_scene",
            "audit_meshes",
            "capture_views",
            "edit_mesh",
        }
        for tool in ("inspect_scene", "audit_meshes"):
            result = await client.call_tool(tool, {"names": ["Cube"]})
            assert not result.isError and "Cube" in result.content[0].text, result
        args = {"name": "Cube", "location": [1, 2, 3]}
        result = await client.call_tool("edit_mesh", args)
        assert not result.isError, result
        denied = await client.call_tool("edit_mesh", dict(args, apply=True))
        assert denied.isError and "Read-only" in denied.content[0].text, denied
        result = await client.call_tool("capture_views", {"size": 256})
        assert not result.isError, result
        images = [item for item in result.content if item.type == "image"]
        assert len(images) == 4, [c.type for c in result.content]
        assert all(b64decode(item.data).startswith(b"\x89PNG") for item in images)


def run_blender():
    import bpy

    sys.path.insert(0, str(ROOT))
    import blendprobe
    from blendprobe import bridge

    folder = Path(os.environ["BLENDPROBE_DIR"])
    blendprobe.register()
    try:
        bridge.start()
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and not (folder / "done").exists():
            bridge.tick()
            time.sleep(0.03)
        assert bpy.data.objects["Cube"].location.x == 0
    finally:
        blendprobe.unregister()


if "--worker" in sys.argv:
    run_blender()
else:
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "ipc"
        worker = subprocess.Popen(
            [
                sys.argv[1],
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "-P",
                str(Path(__file__).resolve()),
                "--",
                "--worker",
            ],
            env=dict(os.environ, BLENDPROBE_DIR=str(folder)),
        )
        try:
            for _ in range(300):
                if list(folder.glob("session-*/alive")):
                    break
                assert worker.poll() is None, "Blender exited early"
                time.sleep(0.1)
            else:
                raise TimeoutError("Blender session did not start")
            asyncio.run(run_client(folder))
        finally:
            if folder.exists():
                (folder / "done").touch()
            try:
                status = worker.wait(timeout=20)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
                raise
        assert status == 0
    print("PASS: MCP negotiation, scene, audit, preview, refusal and four PNGs")

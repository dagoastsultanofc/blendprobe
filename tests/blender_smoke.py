"""Run in a factory-startup Blender or with the official bpy Python module."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import bpy  # isort: skip

import bmesh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import blendprobe
from blendprobe import bridge, protocol
from blendprobe.tools.shader_builder import build_pbr


def reject(fn):
    try:
        fn()
    except (ValueError, RuntimeError, PermissionError, TypeError, FileNotFoundError):
        return
    raise AssertionError("Operation should have failed")


def verify():
    cube = bpy.data.objects["Cube"]
    assert bridge.audit_meshes(["Cube"])["clean"]
    assert bridge.inspect_scene(limit=1)["next_offset"] == 1
    assert bridge.inspect_scene(["Cube"])["objects"][0]["world_bounds"][1] == [1, 1, 1]
    reject(lambda: bridge.inspect_scene(["Absent"]))
    reject(lambda: bridge.dispatch("execute_python", {}))
    reject(lambda: bridge.dispatch("capture_views", {"directory": "untrusted"}))
    reject(lambda: bridge.dispatch("edit_mesh", {"name": "Cube", "scale": [0, 1, 1]}))

    params = {"name": "Cube", "location": [2, 0, 1]}
    assert bridge.dispatch("edit_mesh", params)["preview"]
    params["apply"] = True
    reject(lambda: bridge.dispatch("edit_mesh", params))
    assert cube.location.x == 0
    bridge.allow_edits = True
    reject(lambda: bridge.dispatch("edit_mesh", dict(params, material={"name": "Fresh"})))
    cube.data.materials.clear()
    params["material"] = {"name": "Fresh", "coat": 0.6, "wear": 0.25}
    # Force a failure after attaching a new material and assigning the location.
    with patch(
        "blendprobe.tools.edits.update_view_layer", side_effect=RuntimeError("injected failure")
    ):
        reject(lambda: bridge.dispatch("edit_mesh", params))
    assert cube.location.x == 0 and not cube.material_slots
    assert bpy.data.materials.get("Fresh") is None
    assert not bridge.dispatch("edit_mesh", params)["preview"]
    assert cube.location.x == 2 and cube.active_material.name == "Fresh"
    assert any(n.type == "TEX_NOISE" for n in cube.active_material.node_tree.nodes)

    sample = ROOT / "docs" / "review" / "front.png"
    mat = build_pbr(
        "Coated",
        maps={k: sample for k in ("base_color", "roughness", "metallic", "normal")},
        wear=0.2,
    )
    images = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
    assert len(set(images)) == 4
    assert sorted(i.colorspace_settings.name for i in images) == ["Non-Color"] * 3 + ["sRGB"]
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    assert all(bsdf.inputs[k].is_linked for k in ("Base Color", "Metallic", "Roughness", "Normal"))
    cube.data.materials.append(mat)
    images[0].filepath = str(ROOT / "nonexistent-texture.png")
    cube.scale.x = -2
    cube.data.uv_layers.remove(cube.data.uv_layers.active)
    bm = bmesh.new()
    bm.from_mesh(cube.data)
    bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.to_mesh(cube.data)
    bpy.context.view_layer.update()
    issues = bridge.audit_meshes(["Cube"])["objects"][0]["issues"]
    assert all(
        issues[k]
        for k in (
            "unapplied_scale",
            "mirrored_world",
            "inverted_closed_shells",
            "missing_textures",
            "missing_uv",
        )
    ), issues
    bm.faces.ensure_lookup_table()
    bm.faces[0].normal_flip()
    bm.to_mesh(cube.data)
    assert (
        bridge.audit_meshes(["Cube"], False)["objects"][0]["issues"]["inconsistent_winding_edges"]
        == 4
    )
    bm.faces.remove(bm.faces[0])
    bm.to_mesh(cube.data)
    bm.free()
    issues = bridge.audit_meshes(["Cube"], False)["objects"][0]["issues"]
    assert issues["non_manifold_edges"] == issues["boundary_edges"] == 4
    assert "inverted_closed_shells" not in issues
    bridge.allow_edits = False
    bridge.start()
    assert protocol.active() == bridge.session
    bad = bridge.session / ("a" * 32 + ".ask")
    bad.write_text("{")
    bridge.tick()
    assert "error" in protocol.read(bad.with_suffix(".reply"), 1024)
    protocol.publish(bad, {"expires": 0, "tool": "edit_mesh", "params": params}, 1024)
    bridge.tick()
    assert "Expired" in protocol.read(bad.with_suffix(".reply"), 1024)["error"]


with tempfile.TemporaryDirectory() as work:
    os.environ["BLENDPROBE_DIR"] = str(Path(work) / "ipc")
    for _ in range(2):
        blendprobe.register()
        blendprobe.unregister()
        assert bridge.stop not in bpy.app.handlers.load_pre
    blendprobe.register()
    try:
        verify()
    finally:
        blendprobe.unregister()
    assert not bpy.app.timers.is_registered(bridge.tick)
    assert bridge.session is None
print("PASS: BlendProbe smoke", bpy.app.version)

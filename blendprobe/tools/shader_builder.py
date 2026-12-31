# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a fresh Principled graph. Existing materials and images are immutable."""

from math import isfinite
from pathlib import Path

import bpy


def socket(node, *names):
    for name in names:
        value = node.inputs.get(name)
        if value is not None and value.enabled:
            return value
    raise ValueError(f"{node.bl_idname} has no enabled input matching {names}")


def weight(value):
    if type(value) not in (float, int) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Material channels must be finite numbers in [0, 1]")
    return value


def build_pbr(
    name, color=(0.2, 0.35, 0.6), metallic=0.0, roughness=0.4, coat=0.0, wear=0.0, maps=None
):
    """Return an unassigned material. Color is scene-linear RGB, normals are +Y."""
    if not isinstance(name, str) or not name.strip() or len(name.encode()) > 63:
        raise ValueError("Use a material name of 1–63 bytes")
    if not isinstance(color, (tuple, list)) or len(color) != 3:
        raise ValueError("Expected RGB triplet")
    rgb = tuple(weight(v) for v in color)
    for v in (metallic, roughness, coat, wear):
        weight(v)
    roles = ("base_color", "metallic", "roughness", "normal")
    maps = maps or {}
    if set(maps) - set(roles):
        raise ValueError(f"Supported map roles: {roles}")
    paths = {k: Path(bpy.path.abspath(str(v))).resolve(strict=True) for k, v in maps.items()}
    images = []
    mat = bpy.data.materials.new(name)
    try:
        if mat.node_tree is None:
            mat.use_nodes = True
        mat.diffuse_color = (*rgb, 1)
        tree = mat.node_tree
        tree.nodes.clear()

        def node(kind, x, y):
            n = tree.nodes.new("ShaderNode" + kind)
            n.location = (x, y)
            return n

        link = tree.links.new
        bsdf = node("BsdfPrincipled", 0, 300)
        output = node("OutputMaterial", 360, 300)
        link(bsdf.outputs["BSDF"], socket(output, "Surface"))
        socket(bsdf, "Base Color").default_value = (*rgb, 1)
        socket(bsdf, "Metallic").default_value = metallic
        socket(bsdf, "Roughness").default_value = roughness
        socket(bsdf, "Coat Weight", "Clearcoat").default_value = coat
        channels = {}
        for i, role in enumerate(roles):
            if role not in paths:
                continue
            tex = node("TexImage", -1050, 560 - 340 * i)
            tex.label = role.replace("_", " ").title()
            image = bpy.data.images.load(str(paths[role]), check_existing=False)
            images.append(image)
            image.colorspace_settings.name = "sRGB" if role == "base_color" else "Non-Color"
            tex.image = image
            channels[role] = tex.outputs["Color"]
        if "normal" in channels:
            normal = node("NormalMap", -370, -520)
            link(channels["normal"], socket(normal, "Color"))
            channels["normal"] = normal.outputs["Normal"]
        if wear:
            # A sparse scuff mask adds rough patches over either scalar or map.
            noise = node("TexNoise", -1050, -900)
            socket(noise, "Scale").default_value = 45
            mask = node("Math", -800, -900)
            mask.operation = "GREATER_THAN"
            mask.inputs[1].default_value = 0.63
            link(noise.outputs["Fac"], mask.inputs[0])
            add = node("Math", -370, -120)
            add.operation = "MULTIPLY_ADD"
            add.use_clamp = True
            link(mask.outputs[0], add.inputs[0])
            add.inputs[1].default_value = wear
            add.inputs[2].default_value = roughness
            if "roughness" in channels:
                link(channels["roughness"], add.inputs[2])
            channels["roughness"] = add.outputs[0]
        for key, source in channels.items():
            link(source, socket(bsdf, key.replace("_", " ").title()))
        return mat
    except Exception:
        bpy.data.materials.remove(mat)
        for image in images:
            if not image.users:
                bpy.data.images.remove(image)
        raise

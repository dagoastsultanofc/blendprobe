# SPDX-License-Identifier: GPL-3.0-or-later
"""An allowlisted, single-object change with preflight and compensating rollback."""

from math import isfinite

import bpy

from .context import targets, vector
from .shader_builder import build_pbr, weight


def transform(value, scale=False):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Expected three numbers")
    for v in value:
        if type(v) not in (float, int) or not isfinite(v) or abs(v) > 100000:
            raise ValueError("Invalid or excessive transform")
        if scale and v < 0.0001:
            raise ValueError("Scale must be positive and at least 0.0001")
    return value


def update_view_layer():
    bpy.context.view_layer.update()


def edit(name, location=None, scale=None, material=None, preview=True):
    ob = targets([name], meshes=True)[0]
    if (
        not ob.is_editable
        or ob.library
        or ob.override_library
        or ob.animation_data
        or ob.constraints
    ):
        raise ValueError("Choose a local, editable, unanimated, unconstrained mesh")
    if not any(v is not None for v in (location, scale, material)):
        raise ValueError("Provide at least one change")
    changes = {}
    for key, value in (("location", location), ("scale", scale)):
        if value is not None:
            if any(getattr(ob, "lock_" + key)):
                raise ValueError(f"{key} is locked")
            changes[key] = {
                "before": vector(getattr(ob, key)),
                "after": transform(value, key == "scale"),
            }
    if material is not None:
        if not isinstance(material, dict) or set(material) - {
            "name",
            "color",
            "metallic",
            "roughness",
            "coat",
            "wear",
        }:
            raise ValueError("Unsupported material options")
        label = material.get("name")
        if not isinstance(label, str) or not label.strip() or len(label.encode()) > 63:
            raise ValueError("Supply a material name of 1–63 bytes")
        if (
            ob.data.users != 1
            or not ob.data.is_editable
            or ob.data.library
            or ob.data.override_library
            or ob.material_slots
            or bpy.data.materials.get(label)
        ):
            raise ValueError(
                "Use a fresh material name and a local, single-user mesh with no slots"
            )
        for key, value in material.items():
            if key == "color":
                if not isinstance(value, list) or len(value) != 3:
                    raise ValueError("Supply three color channels")
                for v in value:
                    weight(v)
            elif key != "name":
                weight(value)
        changes["material"] = {"before": None, "after": material}
    if not preview:
        old = (ob.location.copy(), ob.scale.copy())
        mat = None
        try:
            if material is not None:
                mat = build_pbr(**material)
                ob.data.materials.append(mat)
            if location is not None:
                ob.location = location
            if scale is not None:
                ob.scale = scale
            update_view_layer()
        except Exception:
            ob.location, ob.scale = old
            if mat is not None:
                bpy.data.materials.remove(mat, do_unlink=True)
                ob.data.materials.clear()
            raise
    return {"object": name, "preview": preview, "changes": changes}

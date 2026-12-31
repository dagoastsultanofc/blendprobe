# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact, paginated snapshots of the active view layer."""

import bpy
from mathutils import Vector


def vector(values):
    return [round(float(x), 6) for x in values]


def targets(names=None, *, meshes=False):
    ctx = bpy.context
    if ctx.mode != "OBJECT":
        raise ValueError("Switch to Object Mode first")
    if names is not None:
        if (
            not isinstance(names, list)
            or not 1 <= len(names) <= 100
            or not all(isinstance(n, str) and n for n in names)
            or len(set(names)) != len(names)
        ):
            raise ValueError("Supply 1–100 unique object names or omit names")
    visible = {}
    for ob in ctx.view_layer.objects:
        if ob.visible_get() and (not meshes or ob.type == "MESH"):
            if ob.name in visible:
                raise ValueError(f"Ambiguous linked object name: {ob.name}")
            visible[ob.name] = ob
    if names is None:
        return [visible[key] for key in sorted(visible)]
    missing = [name for name in names if name not in visible]
    if missing:
        raise ValueError(f"Missing, hidden or unsupported targets: {missing}")
    return [visible[name] for name in names]


def world_box(ob):
    corners = [ob.matrix_world @ Vector(v) for v in ob.bound_box]
    return [vector(map(fn, zip(*corners, strict=False))) for fn in (min, max)]


def material_summary(mat):
    if mat is None:
        return None
    tree = mat.node_tree
    return {
        "name": mat.name,
        "node_count": len(tree.nodes) if tree else 0,
        "nodes": [n.type for n in tree.nodes[:24]] if tree else [],
    }


def inspect_scene(names=None, offset=0, limit=20):
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Expected offset >= 0 and limit between 1 and 50")
    objects = targets(names)
    graph = bpy.context.evaluated_depsgraph_get()
    items = []
    for ob in objects[offset : offset + limit]:
        item = {
            "name": ob.name,
            "type": ob.type,
            "selected": ob.select_get(),
            "parent": ob.parent.name if ob.parent else None,
            "scale": vector(ob.scale),
            "world_location": vector(ob.matrix_world.translation),
            "location": vector(ob.location),
            "modifiers": [m.type for m in ob.modifiers[:16]],
            "modifier_count": len(ob.modifiers),
            "materials": [material_summary(s.material) for s in ob.material_slots[:8]],
            "slot_count": len(ob.material_slots),
        }
        if ob.type in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
            item["world_bounds"] = world_box(ob.evaluated_get(graph))
        if ob.type == "MESH":
            mesh = ob.data
            item.update(
                vertices=len(mesh.vertices),
                faces=len(mesh.polygons),
                uv_layers=[uv.name for uv in mesh.uv_layers],
            )
        items.append(item)
    scene = bpy.context.scene
    end = offset + len(items)
    return {
        "scene": scene.name,
        "frame": scene.frame_current,
        "units": scene.unit_settings.system,
        "meters_per_unit": scene.unit_settings.scale_length,
        "total": len(objects),
        "next_offset": end if end < len(objects) else None,
        "objects": items,
    }

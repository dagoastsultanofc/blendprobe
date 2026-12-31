# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-destructive topology and asset preflight for visible meshes."""

from math import isfinite
from pathlib import Path

import bmesh
import bpy

from .context import targets


def inverted_shells(bm):
    """Test signed volume separately for each closed, consistently wound island.

    Translate near the island before the triple product to reduce cancellation.
    Open or inconsistently oriented surfaces have no reliable 'inside'.
    """
    unseen = set(bm.faces)
    inverted = 0
    while unseen:
        stack = [unseen.pop()]
        origin = stack[0].verts[0].co
        closed = True
        volume6 = 0.0
        while stack:
            face = stack.pop()
            for edge in face.edges:
                if not edge.is_manifold or not edge.is_contiguous:
                    closed = False
                for neighbor in edge.link_faces:
                    if neighbor in unseen:
                        unseen.remove(neighbor)
                        stack.append(neighbor)
            if closed:
                a, b, *rest = (v.co - origin for v in face.verts)
                for c in rest:
                    volume6 += a.dot(b.cross(c))
                    b = c
        if closed and volume6 < 0:
            inverted += 1
    return inverted


def uv_checks(mesh):
    """Use triangles so a folded quad cannot cancel its own signed area."""
    if not mesh.uv_layers.active:
        return {"missing_uv": True}
    data = mesh.uv_layers.active.data
    invalid = outside = collapsed = 0
    for loop in data:
        u, v = loop.uv
        if not (isfinite(u) and isfinite(v)):
            invalid += 1
        elif min(u, v) < -1e-6 or max(u, v) > 1.000001:
            outside += 1
    for tri in mesh.loop_triangles:
        a, b, c = (data[i].uv for i in tri.loops)
        if abs((b - a).cross(c - a)) <= 1e-12:
            collapsed += 1
    return {
        "invalid_uv_corners": invalid,
        "uv_outside_unit_tile": outside,
        "collapsed_uv_triangles": collapsed,
    }


def repair_inverted(ob):
    """Flip a single consistently inverted, closed local shell only."""
    if not ob or ob.type != "MESH" or ob.mode != "OBJECT":
        raise ValueError("Choose one mesh in Object Mode")
    mesh = ob.data
    if (
        not ob.is_editable
        or not mesh.is_editable
        or mesh.users != 1
        or ob.library
        or mesh.library
        or ob.override_library
        or mesh.override_library
        or mesh.shape_keys
        or mesh.has_custom_normals
        or ob.modifiers
        or ob.matrix_world.to_3x3().determinant() <= 0
    ):
        raise ValueError(
            "Use an unmodified, local single-user mesh without custom normals, shape keys or mirroring"
        )
    checks = topology(mesh)
    if checks.pop("inverted_closed_shells") != 1 or any(checks.values()):
        raise ValueError("Expected one closed, consistently inverted shell")
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        visited = set()
        stack = [next(iter(bm.faces))]
        while stack:
            face = stack.pop()
            if face not in visited:
                visited.add(face)
                stack.extend(n for edge in face.edges for n in edge.link_faces if n not in visited)
        if len(visited) != len(bm.faces):
            raise ValueError("Multiple shells need manual review")
    finally:
        bm.free()
    mesh.flip_normals()
    mesh.update()


def topology(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return {
            "empty_surface": int(not bm.faces),
            "non_manifold_edges": sum(not e.is_manifold for e in bm.edges),
            "boundary_edges": sum(e.is_boundary for e in bm.edges),
            "non_manifold_vertices": sum(not v.is_manifold for v in bm.verts),
            "inconsistent_winding_edges": sum(
                e.is_manifold and not e.is_contiguous for e in bm.edges
            ),
            "inverted_closed_shells": inverted_shells(bm),
            "zero_area_faces": sum(f.calc_area() == 0 for f in bm.faces),
        }
    finally:
        bm.free()


def texture_issues(material):
    """Include nested groups, even if a group is reused or cyclic."""
    pending = [material.node_tree]
    seen = set()
    while pending:
        tree = pending.pop()
        if not tree or tree.as_pointer() in seen:
            continue
        seen.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type == "GROUP":
                pending.append(node.node_tree)
            if node.type not in {"TEX_IMAGE", "TEX_ENVIRONMENT"}:
                continue
            image = node.image
            tag = f"{material.name}/{tree.name}/{node.name}"
            if not image:
                yield "missing", tag
            elif image.source == "GENERATED":
                continue
            elif image.source != "FILE":
                yield "unchecked", tag
            elif not image.packed_file:
                path = bpy.path.abspath(image.filepath, library=image.library)
                if not path or not Path(path).is_file():
                    yield "missing", tag


def audit_meshes(names=None, evaluated=True):
    if type(evaluated) is not bool:
        raise ValueError("evaluated must be boolean")
    objects = targets(names, meshes=True)
    if not objects or len(objects) > 100:
        raise ValueError("Choose 1–100 visible meshes")
    graph = bpy.context.evaluated_depsgraph_get()
    rows = []
    for ob in objects:
        mesh = ob.evaluated_get(graph).data if evaluated else ob.data
        if len(mesh.polygons) + len(mesh.edges) + len(mesh.vertices) > 2500000:
            raise ValueError(f"{ob.name}: mesh exceeds the interactive audit budget")
        checks = topology(mesh)
        checks["unapplied_scale"] = any(abs(s - 1.0) > 1e-5 for s in ob.scale)
        checks["mirrored_world"] = ob.matrix_world.to_3x3().determinant() < 0
        checks.update(uv_checks(ob.data))
        checks["empty_slots"] = sum(not s.material for s in ob.material_slots)
        textures = {"missing": [], "unchecked": []}
        for mat in {slot.material for slot in ob.material_slots if slot.material}:
            for status, name in texture_issues(mat):
                textures[status].append(name)
        for key, values in textures.items():
            checks[f"{key}_textures"] = len(values)
        rows.append(
            {
                "name": ob.name,
                "triangles": len(mesh.loop_triangles),
                "issues": {k: v for k, v in checks.items() if v},
                "texture_examples": {k: sorted(v)[:8] for k, v in textures.items() if v},
            }
        )
    return {"evaluated": evaluated, "clean": all(not r["issues"] for r in rows), "objects": rows}

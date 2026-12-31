# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-destructive topology and asset preflight for visible meshes."""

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
        checks["missing_uv"] = not ob.data.uv_layers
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

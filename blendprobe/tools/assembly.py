# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative world-space contact hints for small multipart assets."""

from itertools import combinations
from math import dist, isfinite

import bpy
from mathutils.bvhtree import BVHTree

from .context import targets


def inspect_assembly(names=None, tolerance=0.0001):
    """Check evaluated surfaces. A box gap is a lower bound, not a repair distance."""
    if type(tolerance) not in (int, float) or not isfinite(tolerance) or tolerance < 0:
        raise ValueError("Use a finite nonnegative tolerance in Blender units")
    objects = targets(names, meshes=True)
    if not 2 <= len(objects) <= 32:
        raise ValueError("Select 2–32 visible meshes from the same assembly")
    graph = bpy.context.evaluated_depsgraph_get()
    boxes = {}
    trees = {}
    counts = {}
    triangles = 0
    for source in objects:
        ob = source.evaluated_get(graph)
        mesh = ob.data
        triangles += len(mesh.loop_triangles)
        counts[source.name] = len(mesh.loop_triangles)
        if not mesh.polygons or triangles > 150000 or len(mesh.vertices) > 200000:
            raise ValueError(
                "Choose mesh surfaces with at most 150,000 total triangles and 200,000 vertices per part"
            )
        matrix = ob.matrix_world
        vertices = [matrix @ vertex.co for vertex in mesh.vertices]
        boxes[source.name] = [(min(axis), max(axis)) for axis in zip(*vertices, strict=True)]
        trees[source.name] = BVHTree.FromPolygons(
            vertices, [tuple(t.vertices) for t in mesh.loop_triangles], all_triangles=True
        )

    nearest = {}
    contacts = []
    skipped = []
    for a, b in combinations(boxes, 2):
        offsets = [
            max(0, a0 - b1, b0 - a1) for (a0, a1), (b0, b1) in zip(boxes[a], boxes[b], strict=True)
        ]
        gap = dist(offsets, (0, 0, 0))
        for part, neighbor in ((a, b), (b, a)):
            nearest[part] = min(nearest.get(part, (float("inf"), "")), (gap, neighbor))
        if gap == 0:
            # Avoid materializing an unbounded list of triangle pairs on coincident meshes.
            if counts[a] * counts[b] > 2000000 or len(contacts) >= 100:
                skipped.append([a, b])
                continue
            if trees[a].overlap(trees[b]):
                contacts.append([a, b])
    detached = [
        {"name": part, "nearest_box": name, "gap_at_least": gap}
        for part, (gap, name) in sorted(nearest.items())
        if gap > tolerance
    ]
    return {
        "tolerance": tolerance,
        "triangles": triangles,
        "separated": detached,
        "surface_contacts": contacts,
        "unchecked_pairs": skipped,
        "units": "Blender units",
    }

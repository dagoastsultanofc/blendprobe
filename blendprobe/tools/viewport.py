# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproducible Workbench viewport-style PNGs, including in background mode."""

from contextlib import contextmanager
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from .context import targets

ANGLES = {
    "front": (0, -1, 0),
    "side": (1, 0, 0),
    "three_quarter": (1, -1.6, 0.85),
    "wireframe": (1, -1.6, 0.85),
}


@contextmanager
def review_scene(sources, size):
    """Copy evaluated geometry into a disposable scene. Never move the user's camera."""
    graph = bpy.context.evaluated_depsgraph_get()
    scene = bpy.data.scenes.new("BlendProbe review")
    created = [scene]
    try:
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.render.resolution_x = scene.render.resolution_y = size
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGB"
        scene.view_settings.view_transform = "Standard"
        scene.display.render_aa = "8"
        world = bpy.data.worlds.new("Review background")
        created.append(world)
        scene.world = world
        world.color = (0.045, 0.057, 0.08)
        shading = scene.display.shading
        shading.light = "STUDIO"
        shading.color_type = "OBJECT"
        shading.show_cavity = True
        shading.cavity_type = "BOTH"
        shading.show_object_outline = True

        camera = bpy.data.cameras.new("Review lens")
        created.append(camera)
        camera.type = "ORTHO"
        rig = bpy.data.objects.new("Review camera", camera)
        created.append(rig)
        scene.collection.objects.link(rig)
        scene.camera = rig

        corners, copies = [], []
        edges = 0
        for ob in sources:
            ev = ob.evaluated_get(graph)
            edges += len(ev.data.edges)
            if edges > 1500000:
                raise ValueError("Over 1.5M evaluated edges. Narrow the selection")
            if not ev.data.polygons:
                raise ValueError(f"{ob.name} has no surface to render")
            mesh = bpy.data.meshes.new_from_object(ev, depsgraph=graph)
            created.append(mesh)
            mesh.transform(ev.matrix_world)
            clone = bpy.data.objects.new("Review surface", mesh)
            created.append(clone)
            scene.collection.objects.link(clone)
            mat = ob.active_material
            clone.color = mat.diffuse_color if mat else (0.54, 0.64, 0.77, 1)
            copies.append(clone)
            corners.extend(ev.matrix_world @ Vector(v) for v in ev.bound_box)
        yield scene, copies, corners, edges
    finally:
        bpy.data.batch_remove(ids=created)


def capture(directory, names=None, views=None, size=512):
    """Write into a new or empty local folder. Return paths in requested order."""
    if type(size) is not int or not 128 <= size <= 1024:
        raise ValueError("size must be an integer from 128 to 1024")
    views = list(ANGLES) if views is None else views
    if (
        not isinstance(views, list)
        or not 1 <= len(views) <= 4
        or not all(isinstance(v, str) and v in ANGLES for v in views)
        or len(views) != len(set(views))
    ):
        raise ValueError(f"Choose distinct views from {list(ANGLES)}")
    sources = targets(names, meshes=True)
    if not 1 <= len(sources) <= 100:
        raise ValueError("Choose 1–100 visible meshes")
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("Choose an empty review folder")
    paths = {}
    with review_scene(sources, size) as (scene, copies, corners, edges):
        wire = "wireframe" in views
        if wire and edges > 150000:
            raise ValueError("Over 150k edges. Request solid views only or isolate a part")
        camera = scene.camera
        low = Vector(tuple(map(min, zip(*corners, strict=False))))
        high = Vector(tuple(map(max, zip(*corners, strict=False))))
        center = (low + high) * 0.5
        radius = (high - low).length * 0.5
        if radius < 1e-5:
            raise ValueError("Degenerate or very small review bounds")
        # Render wire last so modifiers never leak into the solid passes.
        for key in sorted(views, key=lambda k: k == "wireframe"):
            direction = Vector(ANGLES[key]).normalized()
            rotation = (-direction).to_track_quat("-Z", "Y")
            inverse = rotation.inverted()
            extent = max(
                max(abs(p.x), abs(p.y)) for p in (inverse @ (corner - center) for corner in corners)
            )
            camera.data.ortho_scale = max(extent * 2.25, 0.0001)
            camera.data.clip_start = max(0.000001, radius * 0.01)
            camera.data.clip_end = max(1.0, radius * 8)
            camera.matrix_world = (
                Matrix.Translation(center + direction * radius * 3) @ rotation.to_matrix().to_4x4()
            )
            if key == "wireframe":
                scene.display.shading.show_cavity = False
                scene.display.shading.show_object_outline = False
                for clone in copies:
                    clone.color = (0.74, 0.87, 1, 1)
                    mod = clone.modifiers.new("Review edges", "WIREFRAME")
                    mod.use_boundary = True
                    mod.use_even_offset = False
                    mod.thickness = camera.data.ortho_scale * 1.8 / size
            path = directory / f"{key}.png"
            scene.render.filepath = str(path)
            status = bpy.ops.render.render(scene=scene.name, write_still=True)
            if "FINISHED" not in status or not path.is_file():
                raise RuntimeError(f"Workbench failed to render {key}")
            paths[key] = path
    return {key: paths[key] for key in views}

"""Generate a small product fixture and verify all four image passes in a fresh file."""

import sys
from math import pi
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blendprobe.tools.viewport import capture

objects = []
body = (0.95, 0.38, 0.045)
black = (0.052, 0.078, 0.12)
silver = (0.55, 0.7, 0.76)


def part(name, pos, dims, tint, bevel, cylinder=False):
    if cylinder:
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, location=pos)
    else:
        bpy.ops.mesh.primitive_cube_add(location=pos)
    ob = bpy.context.object
    ob.name = name
    ob.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if cylinder:
        ob.rotation_euler.x = pi / 2
    mod = ob.modifiers.new("Radius", "BEVEL")
    mod.segments = 3
    mod.width = bevel
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*tint, 1)
    ob.data.materials.append(mat)
    objects.append(ob.name)


part("Body", (0, 0, 0), (3.8, 1.05, 2.4), body, 0.26)
part("Top", (-0.3, 0, 1.26), (1.65, 0.88, 0.48), black, 0.14)
part("Flash", (-0.3, -0.43, 1.3), (1.22, 0.1, 0.21), silver, 0.045)
part("Shutter", (1.21, 0, 1.24), (0.58, 0.58, 0.17), black, 0.05)
part("Grip", (1.44, -0.45, -0.1), (0.72, 0.48, 1.95), black, 0.16)
for i in range(5):
    part("Ridge", (1.44, -0.694, -0.64 + i * 0.21), (0.42, 0.055, 0.06), silver, 0.022)
for r, y, thickness, tint in [
    (1.02, -0.54, 0.26, black),
    (0.9, -0.71, 0.15, silver),
    (0.83, -0.9, 0.34, black),
    (0.71, -1.08, 0.08, body),
    (0.63, -1.12, 0.095, black),
    (0.49, -1.177, 0.055, (0.06, 0.36, 0.47)),
]:
    part("Lens", (-0.26, y, -0.04), (2 * r, 2 * r, thickness), tint, 0.027, True)
part("Glint", (-0.41, -1.214, 0.13), (0.2, 0.2, 0.03), silver, 0.012, True)
part("LED", (-1.48, -0.54, 0.72), (0.24, 0.24, 0.08), (1, 0.04, 0.025), 0.025, True)


def state():
    ctx = bpy.context
    return (
        ctx.scene.name,
        ctx.scene.camera.name,
        ctx.scene.render.engine,
        ctx.scene.render.filepath,
        ctx.object.name,
        sorted(o.name for o in ctx.selected_objects),
        tuple(
            len(group)
            for group in (
                bpy.data.objects,
                bpy.data.meshes,
                bpy.data.scenes,
                bpy.data.worlds,
                bpy.data.cameras,
                bpy.data.materials,
            )
        ),
    )


before = state()
folder = Path(sys.argv[sys.argv.index("--") + 1])
files = capture(folder, objects, size=384)
assert state() == before, (before, state())
assert len(files) == 4
for path in files.values():
    image = bpy.data.images.load(str(path))
    assert tuple(image.size) == (384, 384)
    pixels = image.pixels[:][::4]
    assert max(pixels) - min(pixels) > 0.15
    bpy.data.images.remove(image)
print("PASS: four nonblank PNGs and matching scene state")

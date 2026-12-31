# Python workflows

## Build a material in a Blender script

In a source checkout, put the repository root on Blender's Python path. With an installed extension, the module name includes Blender's extension repository prefix. The checkout form below is convenient for background jobs.

```python
import sys

sys.path.insert(0, "/absolute/path/to/blendprobe")

import bpy
from blendprobe.tools.shader_builder import build_pbr

target = bpy.context.scene.objects["Housing"]
if target.type != "MESH" or target.material_slots or target.data.users != 1:
    raise ValueError("Choose a slotless, single-user mesh")

paint = build_pbr(
    "Saffron",
    color=(0.9, 0.28, 0.03),
    coat=0.35,
    wear=0.12,
    maps={
        "base_color": "//textures/housing_color.png",
        "normal": "//textures/housing_normal_gl.png",
        "roughness": "//textures/housing_roughness.png",
        "metallic": "//textures/housing_metallic.png",
    },
)
target.data.materials.append(paint)
```

Omit unavailable maps. The helper returns a new material and never assigns it implicitly. It creates independent image IDs so a color-space change cannot alter another shader. Supply standard sRGB color images and separate Non-Color scalar maps. Tangent normals use OpenGL +Y. For an EXR or custom OCIO configuration, review the assigned color spaces. The optional wear control adds sparse noise-driven roughness, which needs baking for many real-time exporters. The MCP material schema accepts scalar settings and RGB only.

## Stage a reviewed script

Save the input first. Place this example in `move.py` and use a file with the default Cube.

```python
import bpy

bpy.context.scene.objects["Cube"].location.z += 0.25
```

```sh
python stage_script.py original.blend move.py proposed.blend --blender blender --timeout 120
```

Use the full Blender executable path when needed. The CLI copies the source beside the original so relative paths still resolve, runs a separate factory-startup Blender process, and publishes a fresh sibling file only after a successful save. The destination must be unused and the filesystem must support hard links. Review the JSON on stdout and open the proposed file before adopting it.

```json
{"added": [], "removed": [], "changed": {"Cube": ["world_matrix"]}}
```

The diff compares object names, parent names, world matrices, vertex and polygon counts, material slot names and modifier types in the active scene. A rename appears as removal and addition. Shape changes with identical counts, node internals, other scenes, animation and external writes are outside this diff. A failing script or timeout can still affect external files. Read [the trust model](../SECURITY.md).

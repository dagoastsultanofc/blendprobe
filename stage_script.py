"""Stage a reviewed bpy script on a sibling copy. Never expose this CLI through MCP.

Process separation protects the open session from most script failures. Code runs
as your user: it can access files, the network and other processes. Trusted code only.
"""

import argparse
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path


def snapshot():
    import bpy

    bpy.context.view_layer.update()
    return {
        ob.name_full: {
            "type": ob.type,
            "parent": ob.parent.name_full if ob.parent else None,
            "world_matrix": [round(n, 6) for row in ob.matrix_world for n in row],
            "mesh_counts": [len(ob.data.vertices), len(ob.data.polygons)]
            if ob.type == "MESH"
            else None,
            "materials": [slot.name for slot in ob.material_slots],
            "modifiers": [m.type for m in ob.modifiers],
        }
        for ob in bpy.context.scene.objects
    }


def worker():
    import bpy

    script, report, expected = sys.argv[sys.argv.index("--") + 2 :]
    if Path(bpy.data.filepath).resolve() != Path(expected):
        raise RuntimeError("Blender failed to load the working copy")
    before = snapshot()
    runpy.run_path(script, run_name="__main__")
    after = snapshot()
    changes = {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": {
            k: [field for field in after[k] if before[k][field] != after[k][field]]
            for k in sorted(before.keys() & after.keys())
            if before[k] != after[k]
        },
    }
    bpy.context.preferences.filepaths.save_version = 0
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=expected, check_existing=False):
        raise RuntimeError("Blender failed to save")
    Path(report).write_text(json.dumps(changes), encoding="utf8")


def stage(blender, source, script, destination, timeout=120):
    source = Path(source).resolve(strict=True)
    script = Path(script).resolve(strict=True)
    dest = Path(destination).absolute()
    if (
        source.suffix.lower() != ".blend"
        or dest.suffix.lower() != ".blend"
        or dest.parent.resolve() != source.parent
        or dest.exists()
        or dest.is_symlink()
    ):
        raise ValueError("Choose a new sibling .blend filename to preserve relative paths")
    # Keep the working copy beside its source so // textures and libraries resolve.
    working = source.with_name(f".blendprobe-{uuid.uuid4().hex}.blend")
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "diff.json"
        with working.open("xb") as handle:
            try:
                with source.open("rb") as original:
                    shutil.copyfileobj(original, handle)
            except BaseException:
                handle.close()
                working.unlink(missing_ok=True)
                raise
        try:
            cmd = [
                str(blender),
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                str(working),
                "--python-exit-code",
                "1",
                "--python",
                str(Path(__file__).resolve()),
                "--",
                "--worker",
                str(script),
                str(report),
                str(working),
            ]
            subprocess.run(cmd, check=True, timeout=timeout, stdout=sys.stderr)
            diff = json.loads(report.read_text(encoding="utf8"))
            if not working.stat().st_size:
                raise RuntimeError("Worker saved an empty file")
            # Atomic no-clobber publish. Fails closed on filesystems without hard links.
            os.link(working, dest)
            return diff
        finally:
            working.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("script")
    parser.add_argument("destination")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    print(json.dumps(stage(**vars(args)), indent=2))


if __name__ == "__main__":
    if "--" in sys.argv and sys.argv[sys.argv.index("--") + 1 :][:1] == ["--worker"]:
        worker()
    else:
        main()

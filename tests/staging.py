"""Prove failure and duplicate destination leave existing data alone."""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stage_script import stage

blender = sys.argv[1]
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    src = root / "source.blend"
    dest = root / "result.blend"
    script = root / "modify.py"
    subprocess.run(
        [
            blender,
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python-expr",
            f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(src)!r})",
        ],
        check=True,
    )
    original = src.read_bytes()
    script.write_text(
        "import bpy\nbpy.data.objects['Cube'].location.x = 8\nraise RuntimeError('intentional')\n"
    )
    try:
        stage(blender, src, script, dest)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("Broken script was accepted")
    assert not dest.exists() and original == src.read_bytes()
    script.write_text("import bpy\nbpy.data.objects['Cube'].location.x = 8\n")
    diff = stage(blender, src, script, dest)
    assert diff["changed"] == {"Cube": ["world_matrix"]}
    assert original == src.read_bytes() and dest.is_file()
    try:
        stage(blender, src, script, dest)
    except ValueError:
        pass
    else:
        raise AssertionError("Overwrite allowed")
    subprocess.run(
        [
            blender,
            "-b",
            "--factory-startup",
            str(dest),
            "--python-exit-code",
            "1",
            "--python-expr",
            "import bpy; assert bpy.data.objects['Cube'].location.x == 8",
        ],
        check=True,
    )
    assert not list(root.glob(".blendprobe-*"))
print("PASS: failure isolation, diff, no overwrite and fresh reopen")

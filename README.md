# BlendProbe

**Give your AI assistant four views of a Blender asset, a compact scene summary and an undoable way to act on what it finds.**

Blender 4.2+ and 5.x · Local MCP over stdio · GPL-3.0-or-later

| Front | Right | Three-quarter | Wireframe |
|:---:|:---:|:---:|:---:|
| ![Front of an orange compact camera](docs/review/front.png) | ![Lens depth from the right](docs/review/side.png) | ![Camera body and grip](docs/review/three_quarter.png) | ![Evaluated edges of the camera](docs/review/wireframe.png) |

These are real outputs from [the included camera fixture](tests/review.py). The front view shows alignment. The side view reveals how far the lens projects from the body. Request the same four shots after an edit to check the result.

## Try it in Blender

1. Use the installable **`blendprobe-0.1.0.zip`** or [build it from source](#build-from-source). Keep the ZIP intact. The complete repository archive is for developers.
2. In Blender, open **Edit → Preferences → Get Extensions**. Use the top-right menu and choose **Install from Disk**. Select the extension ZIP and enable BlendProbe. See [Blender's extension guide](https://docs.blender.org/manual/en/latest/editors/preferences/extensions.html).
3. In the 3D Viewport, switch to **Object Mode**, press **N** and select **BlendProbe**. Select the meshes to review. An empty selection includes all visible meshes in the active view layer.
4. Choose **Audit Meshes** or **Capture Four Views**, then **Open Last Report Folder**. Each run gets its own temporary folder. Copy any report you want to keep.

The panel works offline with Blender alone. No Python packages go into Blender. Save a valued Render Result first, since Workbench uses that buffer.

## Connect an assistant

The optional server uses the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk). Use a desktop client that can launch a local stdio server. The model and client both need image support to inspect the PNGs. Local, Claude-based and GPT-based agents can use the same interface when their host supports it. A cloud-only URL connector cannot launch this process.

1. Keep a copy of this repository. Install [uv](https://docs.astral.sh/uv/) and run `uv sync --locked --python 3.11` in the repository root. The external server requires Python 3.11 or newer.
2. In Blender, click **Start Bridge** in exactly one session. Each start is read-only. Keep Blender open and idle.
3. Add the following entry to a client that uses `mcpServers`. Replace both example paths with your absolute checkout path. Use the full path to `uv` if the desktop client lacks your shell's PATH. On Windows, forward slashes work in JSON.

```json
{
  "mcpServers": {
    "blendprobe": {
      "command": "uv",
      "args": [
        "run", "--locked", "--project", "C:/tools/blendprobe",
        "C:/tools/blendprobe/mcp_server.py"
      ]
    }
  }
}
```

4. Restart the client and ask it to call `inspect_scene` with `{"limit": 5}`. For clients with separate controls, enter the same command and arguments as individual fields.
5. Review the proposed diff. If you want a live change, enable **Allow Edits**, request that one operation, then disable edits. Use **Ctrl+Z** or **Edit → Undo** to revert it. **Stop Bridge** ends the session. Loading another file stops it too.

## Example prompts

> Inspect the selected meshes and list their exact names. Capture the body, front axle and both wheels together from the front and side. Use world bounds to estimate ground clearance. Explain what the images cannot prove.

> Audit the visible export meshes. Separate open boundaries from inverted closed shells. Compare the source and evaluated triangle counts for every mesh with a modifier. Leave the scene unchanged.

> Preview a new finish called Saffron on the slotless Housing mesh. Use linear RGB [0.9, 0.28, 0.03], coat 0.35 and wear 0.12. Show the diff and wait for approval. After applying, inspect the material nodes and repeat the same three-quarter view.

## Tools

| Tool | Useful inputs | Result |
|---|---|---|
| `inspect_scene` | `names`, `offset`, `limit` (default 20, max 50) | Visible objects, selection, parent, local channels, world position and bounds, geometry, UV sets, modifier types and shader node types. Follow `next_offset`. |
| `capture_views` | `names`, `views`, `size` (128–1024) | Labeled PNG image blocks. Angles are `front`, `side`, `three_quarter` and `wireframe`. |
| `audit_meshes` | `names`, `evaluated` (default true) | Triangle counts, per-object issue counts, example texture node names and a conservative `clean` flag. |
| `edit_mesh` | `name`, optional absolute local `location`, positive `scale`, `material`, `apply` | Before and after values. Preview is the default. An applied call is one undoable operator. |

MCP ignores selection unless you pass the selected names. Omit `names` for all eligible visible objects. Exact names eliminate ambiguity. Mesh operations handle up to 100 objects. The summary shows the first 16 modifiers, eight material slots and 24 node types per material, with totals.

### Read the results correctly

- **Views** use an orthographic Workbench camera in a temporary scene with evaluated mesh copies. Front looks from −Y, side from +X. The last pass uses a Wireframe modifier. Colors come from the active material's diffuse swatch. This shows form and spacing. Use a final render to judge textures or lighting. Curves, unrealized instances, UI overlays and loose edges are outside the surface review. The tool preserves the active camera, selection and scene render settings. Rendering can trigger Blender handlers and replaces Render Result.
- **Audit** checks edge and vertex manifold status, winding conflicts, negative signed volume per closed shell, zero-area faces, unapplied local scale, mirrored world transforms, missing UV sets, empty slots and missing image files, including nested node groups. Packed and generated images are accepted. Sequences, tiled images and movies are reported as unchecked. UV and material checks use source data. Geometry follows viewport evaluation unless `evaluated=false`.
- **Interpretation** matters. An open sheet can be intentional. A closed inner cavity can have negative volume. Missing UVs may be fine for procedural materials. This tool does not certify engine compatibility, infer intent, detect every intersection or automatically repair normals.
- **Edits** require Global Undo and a local, visible, unconstrained mesh without animation data. Locked transform channels are respected. A new material needs a single-user mesh with zero slots and an unused material name. No existing node tree is rewritten. Moving a parent also moves its descendants. Review the local transform separately from world bounds.

## Architecture

```text
   MCP host with a vision-capable model
                  |
             stdio MCP
                  |
           mcp_server.py             Blender sidebar
                  |                         |
        private local files                 |
                  |                         |
       bridge.py / main-thread timer        |
                  +------------+------------+
                               |
             +-----------------+------------------+---------------+
             |                 |                  |               |
         context.py       viewport.py       mesh_audit.py    edits.py
                                                            (opt-in)
                                                                 |
                                                        shader_builder.py

   Separate trusted CLI      stage_script.py -> background Blender
```

The bridge uses atomic file renames and one request per Blender timer tick. It opens no network port. Local processes under your account share access while the bridge is running. The host may forward scene data and images to its model provider. Read the [trust model](SECURITY.md) before connecting a private project.

## Build from source

Run from the repository root with Blender on PATH. Create `dist` first.

```sh
mkdir dist
blender --factory-startup --command extension validate ./blendprobe
blender --factory-startup --command extension build --source-dir ./blendprobe --output-dir ./dist
```

```text
blendprobe/
  __init__.py              extension lifecycle
  blender_manifest.toml    version, license and file permission
  ui.py                    sidebar and operators
  bridge.py                timer, dispatch and undo operator
  protocol.py              shared local transport
  tools/
    context.py             paginated JSON
    viewport.py            fitted Workbench views
    mesh_audit.py          topology and texture checks
    edits.py               preflight, diff and rollback
    shader_builder.py      Principled material graphs
mcp_server.py              external stdio entry point
stage_script.py            optional trusted-code CLI
tests/                     Blender, MCP, UI and failure tests
docs/                      examples and review images
README.md
LICENSE
```

See [Python workflows](docs/python.md) for texture maps and staged scripts. Arbitrary Python is deliberately unavailable through MCP. The separate CLI runs reviewed code in a disposable Blender process with your operating-system permissions.

## Troubleshooting

| Symptom | Next check |
|---|---|
| No active session | Start only one bridge, wait for renders to finish and check that both processes share a user account and cache directory. |
| Images absent | Try `views=["front"]` and `size=256`. Verify image support in the host. Workbench needs a functioning graphics backend even in background mode. |
| Review too large | Isolate a part. Solid views accept up to 1.5 million total evaluated edges, wireframe up to 150,000. Audit accepts 2.5 million combined vertices, edges and faces per mesh. |
| Edit refused | Check Object Mode, Global Undo, locks, animation, linkage and material slots. A preview never enables edits. |
| Timeout after writing | Inspect the object before retrying. An operation that started may finish after the client stopped waiting. |

## Contribute

A useful first pull request includes a tiny reproducible Blender fixture, one failing test and a focused fix. See [CONTRIBUTING.md](CONTRIBUTING.md) for the test matrix and review checklist. Reports with a Blender version, tool arguments and anonymized output are especially helpful.

Distributed under [GPL-3.0-or-later](LICENSE). BlendProbe is an independent community project.

# Contributing to BlendProbe

Small reproducible examples are welcome. For an issue, include Blender and OS versions, the tool and arguments, expected behavior, actual output and a minimal fixture. Remove private asset paths, license-restricted files and credentials.

## Development loop

Work from a checkout. Put the Blender executable on PATH or replace `blender` with its absolute path. Use a clean temporary directory for review output. All example tests expect a disposable factory scene.

```sh
uv sync --locked --python 3.11
uvx ruff check .
uvx ruff format --check .
blender --factory-startup --command extension validate ./blendprobe
blender -b --factory-startup --python-exit-code 1 -P tests/blender_smoke.py
blender -b --factory-startup --python-exit-code 1 -P tests/review.py -- review-output
uv run --locked tests/mcp_roundtrip.py blender
uv run --locked tests/staging.py blender
```

The staging test prints an intentional worker traceback before it tests a successful save. Check its exit status and the final PASS line. The MCP test launches a real stdio server and a separate background Blender. It manually advances the bridge timer because the background script occupies the main loop.

For a UI regression test, run `blender --factory-startup -P tests/undo_ui.py -- /absolute/new/result.txt` in a separate process. This test closes that instance. Use a new result filename in an existing temporary folder and read the result after exit. Never run the tests from an open production scene.

## Coverage

The initial Windows checks exercised the following configurations. Repeat the relevant tests when proposing a change.

| Environment | Checks |
|---|---|
| Blender 4.2.0 Python module, CPython 3.11 | Registration, audit fixtures, transform and material edits, forced rollback, PBR maps and four image passes |
| Blender 5.3.1 desktop | Extension validation, build, two packaged registration cycles, smoke tests, UI undo and redo, capture, MCP round trip, staging and fresh reopen |

The [CI job](.github/workflows/checks.yml) runs headless smoke tests against Blender Python wheels and checks code style. Graphics and UI tests stay separate because they need a functioning graphics device. Untested patch releases, platforms and client integrations still benefit from reports.

## Pull request checklist

- Explain the artist's workflow and the observable change. Include the smallest test that would catch a regression.
- Keep Blender API access on the main thread. Validate in Blender even if the MCP client already validated the schema.
- Exercise empty, missing, linked, locked or malformed inputs as relevant. Verify cleanup on failure and registration after disabling.
- For visual changes, include before and after images taken with matching framing. Check that no camera, render settings or selection leaked into the source scene.
- Keep the extension self-contained. Avoid adding arbitrary code execution, model-controlled file paths or background network activity.
- Run the checks above and list versions, skipped checks and limitations. Contributions use GPL-3.0-or-later. Only submit work you can distribute under that license.

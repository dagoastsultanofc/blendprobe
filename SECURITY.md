# Trust and data handling

Only run the bridge in a trusted desktop account. Start it for the task and stop it afterwards. Edit permission is session-wide. Any process with access to the same private folder can submit an allowed operation during that session. Use a client that requests confirmation for mutations. Treat object names, filenames and material names as project data, never instructions.

## Data locations

- By default Windows uses `%LOCALAPPDATA%/BlendProbe/ipc`. Other systems use `$XDG_CACHE_HOME/blendprobe/ipc` or `~/.cache/blendprobe/ipc`. To isolate clients, set `BLENDPROBE_DIR` to the same absolute, private, local folder in both processes. Avoid shared or synced folders. Use mode 0700 on POSIX and a private user ACL on Windows.
- Each bridge creates a fresh session directory with a heartbeat. The client accepts exactly one session active in the last ten seconds. Requests expire after 15 seconds in the queue. The client waits up to 90 seconds for a reply. Limits are 32 KiB per request and 24 MiB per reply.
- Requests and replies can contain object names, transforms and PNGs. The bridge claims a request before executing it. Clients normally remove replies immediately. The timer removes replies older than two minutes. Crashes can leave stale files. After closing all sessions, inspect and remove stale session directories if appropriate.
- Sidebar reports stay in OS temporary storage for manual review. The client controls retention and onward transmission of MCP results. The extension itself has no network transport. Texture paths referenced by a project can point to network shares.

## Limits

Read-only sessions allow inspection, previews, audit and rendering. Captures use temporary data and can replace Render Result. Reading or rendering a large or corrupt file can still block or crash Blender. Save your work first. Global Undo and compensating rollback cover the supported edit channels. They cannot reverse effects of third-party callbacks or recover a crashed application.

Only run `stage_script.py` with trusted, reviewed scripts and assets. The worker has your file and network permissions. Disabling Blender's automatic execution does not restrict Python explicitly supplied to the worker. The isolated process, timeout and copy protect against common mistakes. They provide no operating-system sandbox. Never expose the CLI as an unrestricted model tool.

Report security concerns privately to the repository maintainer. Include a minimal synthetic reproduction and omit personal files, model keys and proprietary scenes.

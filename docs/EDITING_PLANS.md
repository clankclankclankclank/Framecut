# Reviewable editing plans

The helper compiles a restricted set of English editing instructions into a JSON-RPC edit.apply request. It never executes commands or modifies files. The native editor's batch command performs its own validation and is designed as one undoable edit.

Write instructions in a UTF-8 text file, one per line:

```
split clip abc at 2.5s
duplicate clip xyz
set clip xyz speed to 1.5x
detach audio from clip abc
```

Run `python3 scripts/framecut_plan.py edit /path/to/project instructions.txt`. Review the JSON and send it to the configured local API using an existing API client. Clip IDs are explicit; natural-language requests outside this grammar are rejected. Use 'set clip abc rotation to 15 degrees' for absolute rotation. For imported caption segments or SRT Studio's Framecut JSON export: `python3 scripts/framecut_plan.py captions /path/to/project clip-id captions.json`. This does not cut video by transcript or perform AI inference.


## Persistent export queue (CLI)

Use `python3 scripts/framecut_queue.py --queue jobs.json add /path/to/project /path/to/new.mp4`, then `python3 scripts/framecut_queue.py --queue jobs.json run --binary /path/to/concat`. The worker starts the existing MCP headless server, opens and renders each queued project, and records status atomically. It never automatically overwrites an existing output. An interrupted job becomes needs_review rather than silently re-exporting. The queue file and output remain local. The application must not have the same project open; the existing engine enforces its project lock. The helper has fake-client tests; a native executable integration test remains required. This is a CLI queue, not a new desktop panel.

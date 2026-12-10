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


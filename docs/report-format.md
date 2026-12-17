# Report format

Every check, in any engine, writes the same two files and exits with the same codes. The dashboard,
the brief grader, the MCP server and the skills read only this, so they work for any engine adapter.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | passed: the check looked at something and found nothing failing |
| 1 | failed: at least one `fail` finding (or `warn`, with `"fail_on": "warn"`) |
| 2 | not run: it couldn't run, or it looked at nothing. **Never a pass.** |

## Files

`reports/gv/NAME.md`: a short human report. Its first line after the title is `Looked at ...`, saying
what was checked (`Looked at 12 area(s).`), so "nothing was checked" can't hide.

`reports/gv/NAME.json`:

```json
{
  "count": 12,
  "findings": [
    {"check": "door_clearance", "level": "fail", "fixer": "level",
     "text": "Door_A: the player stops 0.2 m into the doorway", "node": "Level/Door_A", "at": [3.0, 0.0, -7.5]}
  ]
}
```

- `count`: things looked at; 0 means not run.
- `findings[].level`: `fail`, `warn` or `note`. `check` is a stable id (skills and brief tags filter on it).
  `fixer` says who fixes it (`level`, `animation`, `code`, `art`, `audio`, `ui`, `gameplay`). `node` and `at`
  are optional, and let an editor select the node.
- Anything else the check knows goes beside these keys.

Images (render sheets, screenshot diffs) go anywhere under `reports/gv/`, named starting with the check's
name, or are named by absolute path in the `.md`.

`reports/gv/.last`: the absolute path of the `.json` report this run wrote. The wrapper's post-run step
(`core/postrun.py`) reads it to apply known findings (`verify/known/NAME.json`; `"known_handled": true`
in a report that did this itself) and append `reports/gv/trend.jsonl`
(`{"time", "report", "count", "fails", "warns"}`). Optional `"fail_on": "warn"` makes warnings fail.

`reports/gv/history.jsonl`: one line per run, appended by the wrapper:
`{"time": "2026-12-17T05:53:46Z", "command": "replay", "args": "res://verify/replay.json", "exit": 0}`.

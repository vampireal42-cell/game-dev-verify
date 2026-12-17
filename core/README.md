# core

The engine-neutral parts of Game-Dev-Verify. Standard-library Python 3 only, so every engine's wrapper
(`gv` for Godot today; `gv-unity` and `gv-unreal` planned) shares them:

| File | What it does |
|---|---|
| `dashboard.py` | `reports/gv/index.html` from the reports any engine writes ([report format](../docs/report-format.md)), with trend lines |
| `findings.py` | known-finding keys (check, node, text without numbers), `verify/known/NAME.json`, the trend line |
| `postrun.py` | run by the wrapper after each check: reads `reports/gv/.last`, applies `--accept-known` / `--new`, appends the trend, sets the exit code |
| `a11y.py` | the accessibility check: colour pairs under colour-blind vision, colour-blind views of PNGs, subtitle timing |
| `png.py` | minimal PNG read/write for `a11y.py` |

An engine's check takes part by writing its report and the report's absolute path to
`reports/gv/.last`. A report that already applied known findings itself (because its grades depend on
them) sets `"known_handled": true`.

Tests: `tests/core/` (`python -I tests/core/test_findings.py`), run by `gv.sh check`.

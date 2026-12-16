---
name: gv-brief
description: Grade a game's design brief or feature list line by line as built, broken, missing or unchecked, using game-dev-verify checks as the evidence. Tag each claim with the check that proves it, run the grader, and report what the brief promises that the game doesn't do yet. Use when asked "how far along is it", before a milestone or playtest, after a big change, or to turn a design doc into checks.
---

The brief is the user's: never reword its lines, only add tags at the end of a line. `tools/gv.sh` is the wrapper.

1. Find the brief (design doc, feature list, game brief: any Markdown list). Grading covers list items and tagged lines; prose and headings are left alone.
2. Tag each line you can prove with a check, as an HTML comment at the end of the line:
   `- Every door fits the player <!-- gv: level res://verify/level.json | check=door_clearance -->`
   - After `gv:` comes the check and its arguments, as in `gv.sh` (`level`, `anim`, `fit`, `ui`, `audio`, `assets`, `data`, `tiles`, `level2d`, `anim2d`, `pieces`, `coop`, `perf`, `soak`, `health`, `rpc`, `test --only NAME`), plus `exists res://path.tscn` or `exists res://path.tscn::Node/Path` for "there is a ...".
   - After `|` come filters choosing the findings that would break *this* line: `check=` (glob), `text=`, `node=`, `level=warn` (also count warnings). Without filters, any failing finding of that check breaks the line.
   - If no config fits yet, write the smallest one that does (in `verify/`), from the example configs; ask the user for any limit you'd be guessing.
   - Lines no check can prove ("feels fun", "the art is cohesive") stay untagged. Don't force a weak proxy; they're graded *unchecked* and go to `/gv-eyes` (run it, look, send a screenshot) or to the user.
3. Run `tools/gv.sh brief res://path/to/brief.md`. Each check runs once (as its own Godot process, time-limited by `--seconds`).
4. Report the table: built / broken (with the quoted finding) / missing (what isn't there) / unchecked. Give the counts first. For each broken line, the next step is the skill for that check (`/gv-level-audit`, `/gv-anim`, ...).

Rules:
- A line is only *built* when its check ran and looked at something. "Looked at nothing" is *missing*, never built.
- Never edit a config's limits so a line turns built. Never tag a line with a check that can't fail for it.
- A tag is a claim about what proves the line: if the user disagrees with a mapping, change the tag, not the brief.

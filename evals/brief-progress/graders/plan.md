---
type: llm
weight: 1
---

Pass if the answer tags the brief's lines with game-dev-verify checks (HTML comments like `<!-- gv: ... -->`, e.g. a level check for reachability and doors, `exists` for the pause menu, a data check for prices), keeps the brief's own wording, leaves "feels fun" untagged/unchecked for a person to judge, and says to run `gv.sh brief` to grade lines as built / broken / missing / unchecked. Fail if it rewrites the brief, tags "fun" with a proxy check, or just guesses what is done.

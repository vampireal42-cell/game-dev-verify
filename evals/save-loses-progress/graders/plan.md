---
type: llm
weight: 1
---

Pass if the answer proposes game-dev-verify's save/load round-trip check ('gv save' / tools/gv.sh save with a config that changes values like the coins, saves, reloads and compares), not only reading the code by hand, and explains that the round trip should start from a changed, non-default state. Fail if it never mentions an automated save/load round trip.

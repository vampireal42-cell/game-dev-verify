---
type: llm
weight: 1
---

Pass if the answer proposes game-dev-verify's physics check ('gv physics' / tools/gv.sh physics, with tunnel probes at the bullet speed and a fall speed, and checks for bodies falling out of the world) to find the thin colliders, and mentions thicker colliders or continuous collision detection as the fix. Fail if it only suggests fixes without a way to find the places.

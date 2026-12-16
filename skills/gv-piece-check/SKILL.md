---
name: gv-piece-check
description: Check modular kit pieces with game-dev-verify before building levels with them (collision vs mesh, z-fighting alone and in a run, which bodies fit through doors, walls that block, walkable tops, real climbs), add rules for new pieces, and fix faults at the source. Use after making or changing kit pieces.
---

Every fault in a kit piece is copied into every level that uses it, so pieces get to zero faults before building starts.

1. Find the piece config (usually `verify/pieces.json`; see `examples/pieces/pieces.json` in the game-dev-verify repo for the format). If there is none, make one with `/gv-setup`.
2. New pieces need a rule, or only structure and z-fighting are checked. Add one per kind of piece, by exact name or glob (`"*door*"`):
   - doorways, gates, tunnels: `"passes": [[from], [to]]`, floor points either side in the piece's own space;
   - walls, fences, closed panels: `"blocks": [[one side], [other side]]`;
   - floors, decks, bridges: `"top": {"rect": [x0, z0, x1, z1], "low": y, "high": y}`;
   - stairs, ramps: `"climb": {"from": [..], "to": [..], "grounds": [{"min": [..], "max": [..]}]}` (grounds stand in for the level it leads to);
   - pieces that join end to end: `"run": spacing along +X`.
   Measure the points from the piece's real mesh bounds, not from the name.
3. Run `tools/gv.sh pieces verify/pieces.json` (`--only <prefix>` for a few). Quote the "Looked at" line and every fault.
4. Fix each fault where the piece is made (the generator or Blender script, or the source scene), never by hand-editing one copy. Then rerun until there are 0 faults.
5. Doors: report the "gets through" note per piece. A body listed in `must_fit` that can't get through is a fault; others are information for the designer.

Faults and what they usually mean:
- "collision box ... stops short": stale or missing collision after the mesh changed.
- "z-fighting ... against the next piece in a run": the piece's ends overlap its neighbour's; trim one end or inset the cap.
- "walks through it": a gap in a wall or fence wider than the blocking body.
- "stops ... short" on a climb: a step too high or a slope steeper than the character's floor angle; add a ramp collision.

Renders still matter for the look: after the check passes, show images of new pieces to the user for the visual verdict.

Never loosen a limit or edit the config to make a check pass: limits are the user's call. A run that looked at nothing (exit 2) is not a pass.

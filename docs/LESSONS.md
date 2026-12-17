# Lessons

What two months of building a 3D game with AI agents taught us about checking their work.
Each lesson is the reason one of the tools exists. They are general: none depends on one game.

## Measuring

**1. Measure, don't eyeball.** A part placed "by eye" took five rounds to get right. A part placed after
reading the real bounds and rendering a dead-on front and side view took one. Print the numbers,
change, then measure again.

**2. Measure against the real meshes, not the constants.** A roof built from "wall height = 3.0" went
through the walls, because the real wall had a 6 cm proud window frame and an eave 10 cm lower than the
constant said. Check clashes against the finished meshes and collision, not the numbers you built
them from. *(Piece check, level audit.)*

**3. One render is not a check.** Two "fixed" visuals in a row were still wrong from another angle or
another animation frame. A check samples every frame of every clip, or every point on a grid, and
fails on the worst one. *(Fit checks, P2.)*

**4. Test the thing the player uses.** A capsule sweep said the stairs were fine; a real
`CharacterBody3D` with `move_and_slide` stuck on the second step. Where it matters (climbing, doors),
use the real controller's way of moving. *(Piece check `climb`.)*

**5. Collision is half the piece.** The first full run over a kit found one-sided collision on *every*
piece, and collision boxes left over from an older mesh. Renders never show either. *(Piece check
structure + collision-box test.)*

**6. Neighbours cause bugs a piece alone doesn't have.** Wall pieces were clean on their own and
flickered where two met in a run, because their end caps lay in the same plane. Test a piece next to a
copy of itself. *(Piece check `run`.)*

## Checking

**7. Make every finding say where, how much and what the limit is.** "Exposed" leads to an argument.
"14 m of route without cover near (3, -8), limit 12" leads to a fix.

**8. Name who fixes it.** In a pipeline with generators, hand edits and a paper layout, the same symptom
has different owners. A finding that says *who* (the generator, the artist, the layout) gets routed
right the first time. *(Fixer field in every finding.)*

**9. Grade, don't just pass/fail.** A/B/C per area lets you ship B and keep a list, instead of either
ignoring 40 warnings or blocking on all of them. Make some checks "soft" (they cap at B) and count a
few warnings as one fail, or warnings pile up forever. *(Grades.)*

**10. A check with nothing to look at is not a pass.** A flakiness report that read zero runs once said
"no flaky tests". Every tool prints what it looked at, and "0 things checked" is its own verdict.

**11. Pieces perfect before building.** Every fault in a kit piece is copied into every level that uses
it. Check the kit until it has zero faults, then build. Fix faults at the source (the generator
script), never by hand in a copy.

**12. "Can reach" is not enough for stealth and co-op.** A goal you can reach by exactly one corridor is
a trap once someone stands in it. Cut the best route and re-bake: if nothing else gets out, it's one
way out. *(Level audit `one_way_out`.)*

## Running

**13. Cheap check always, deep check at the end of a phase.** Running the full suite after every small
step slowed everything down, and people stopped it. A seconds-long "only what changed" check after each
edit, and the long audits once per phase, is the rhythm that stuck. *(Changed-only check.)*

**14. Pick checks by what changed.** Docs or art only: the load check. One system: the load check plus
that system's scenarios. Network or physics code: those scenarios. The full co-op smoke: only before
a build goes to players. Say which checks ran in the hand-off note.

**15. Never let a long run go silent.** A throwaway scan once ran for an hour while the person was told
"still running". Put a timeout on everything, check anything past a few minutes, and stop and rewrite
a slow script rather than wait for it.

**16. Time every per-frame feature.** A per-frame search passed all its fit tests and cost 3 s a frame.
Found only by profiling. Anything that runs per character per frame gets a with/without frame-cost
measurement before it's committed. *(Perf probes, P2.)*

**17. Share the machine politely.** Two agents in one checkout switched branches under each other, and
heavy Godot runs made the other's smoke test fail from load. Use separate worktrees, cap how many Godot
jobs run at once, and check for other live runs first.

**18. Show images for the things numbers can't judge.** Tools remove the measurable mistakes; a person
still judges the look. Render it and show it before calling visual work done.

## Agents

**19. Ask before building, in one batch.** Multiple-choice questions up front ("lock: padlock / keypad /
none?") cost less than three rebuilds.

**20. Rules in data, so a person owns them.** In the original game the door lists, body sizes and
cover limits were long constant tables inside the check scripts, edited by the same agent whose work
was being checked. A config file keeps the rules visible and diffable, and makes a change to a limit a
separate, reviewable edit from a change to the level.

## Measuring Godot itself

**21. Headless Godot sleeps between frames.** A window that can't draw makes the engine sleep about
6.9 ms a frame (`OS.low_processor_usage_mode_sleep_usec`), with or without low-processor mode. A frame
probe that times frames as they come therefore says a 1.5 ms script costs nothing. Switch the sleep off
while measuring (or run with `--fixed-fps`), and put it back after. *(Perf probe.)*

**22. Waiting for "ready" can be a silent timeout.** A navmesh map built in code reaches its first sync
at iteration 1. Code that waited for iteration 2 always hit its 2-second limit instead, and still gave
the right answers, only 20 times slower. When a check is slow, time its parts before blaming the work.
*(Level audit.)*

**23. Under lag, packets about a player who left arrive after they've gone.** With a lag relay between
peers, a client that disconnected still had position updates in flight through the host. The other
client got them after the "peer left" notice, and Godot logged `Parameter "pinfo" is null` for each.
Without lag it never showed up. A player who quits should stop sending first, then wait out a round
trip, then disconnect. The host should also wait for a leaver to be really gone before the next step.
*(Co-op smoke, bad-network mode.)*

**24. A getter can hide the very thing you check.** `AudioStreamPlayer.bus` answers "Master" when its
bus doesn't exist. Reading the property found no missing buses, ever. Read what the scene saved
(`PackedScene.get_state()`) when checking settings the engine "corrects". *(Audio audit.)*

**25. Seeking a looping clip to its length lands on frame 0.** A loop check comparing the pose at 0
with the pose at `length` always passed, because the second seek wrapped around. Sample just before
the end. *(Animation check.)*

**26. Packed arrays inside a dictionary are copies.** `(dict["items"] as PackedStringArray).append(x)`
changes a copy and loses `x`, with no error. Build the array in a local variable and store it at the
end. *(Project map.)*

**27. A measured "too much" can be the example's own design.** The co-op example syncs positions
every frame, so 4 peers sent ~600 kbps and tripped a 400 kbps budget. The budget was right to fire.
Set budgets from what the game should send, and treat the first number you measure as a finding,
not a baseline. *(Co-op smoke bandwidth.)*

## 28. A clip inherits the last clip's pose for every bone it doesn't key

Sampling clips one after another, a clip that only turns the chest kept the hip where the previous
clip ("hover") had left it, and was reported as floating. In the game the same thing happens when an
AnimationPlayer switches clips without a RESET track. The 2D animation check now puts every bone back
at rest before each clip, so each clip is judged on its own.

## 29. A held item's vertices aren't the item

The held check sampled mesh vertices, so a plain box rifle was 8 corners: its middle could pass through
the chest between them and nothing counted. Points are now spread over the surfaces (a few cm apart).

## 30. "Grip in the hand, foregrip at the other hand, barrel forward" still allows a sideways gun

The first grip fits passed every measure with the rifle turned 90° on its side in one run and upright
in another: nothing measured roll. The fit and the held check now measure how far the item is turned
about its barrel against the world's up (pitch doesn't count). A solver finds whatever its cost
allows; every way it can look wrong needs a term.

## 31. Godot's .tscn writes Transform3D row by row

`Transform3D(a, b, c, ...)` in a scene file is the basis rows, then the origin. Writing columns gives the
transposed rotation, which can look almost plausible. Tools that write transforms format them in one
place and a test reads them back with `str_to_var`.

## 32. On a real body, tubes overlap wherever flesh squashes

The limb check was clean on a stick figure and failed all 20 clips of a real 58-bone Mixamo character:
a knee folding into a thick hip, a forearm resting on a round belly. Capsules don't deform; bodies do.
The fix is a baseline: clips the user has looked at and accepted set how much each bone pair may
overlap, and other clips are judged against them (11 flagged instead of 20, and a frame checked by eye
showed a hand really sinking into the belly). Thickness is measured from the skinned mesh, not
guessed, and a lower quantile (the limb's core) leaves room at joints.

## 33. Auto-rigged meshes leave bones with no vertices

On an auto-rigged character no vertex followed the upper chest or the neck most, so measured radii
had holes exactly where a rifle stock rests. Such bones now take their neighbours' thickness.

## 34. A packed array in a Dictionary is a copy (again)

Lesson 26, a second time: the radius measurement appended to `PackedFloat32Array`s stored in a
Dictionary and measured nothing. Use a plain Array when collecting values per key.

## 35. "Fits alone" and "fits together" are different answers

On the Mixamo rifle clips the solver's shared placement left the foregrip 20-30 cm from the left hand.
Fitting each clip alone showed two separate facts: the clips want placements up to 29° apart, and even
alone the left hand stays 13-16 cm off (the same 8-14 cm a hand-built placement in a real game had
measured before adding left-hand IK). The first is the attachment's problem, the second the clip's.
The fit now reports both, so the fix goes to the right place.

## 36. Skeleton modifiers only show inside skeleton_updated

A TwoBoneIK3D put the palm exactly on its target, yet bone poses read a frame later showed the arm
at rest: Godot applies modifiers (IK, look-at, springs) during the skeleton's update and puts the pose
back afterwards. Every pose the animation check read was the animation without the project's IK. It
now reads inside `skeleton_updated` (moving bone attachments first), so what it checks is what shows.

## 37. IK can't fix proportions

On a real rig the support-hand IK placed the hand and the picture looked like a person holding a rifle,
but the palm still stopped 12-25 cm short: the foregrip was 0.63 m from the grip and the character's
arm reached 0.29 m along the gun in every hold frame. The fit now reports that span, so the fix goes to
the gun's markers or the body, not to more IK settings.

## 38. Tubes round bones are not a body

On a real character the grip fit reported a rifle 2.5 cm into the body while the picture showed the
stock through the face and the hat: capsules along bones don't have a head's shape, a hat, a belly or
a coat. "Into the body" is now measured against the skinned mesh itself, skinned on the CPU for each
sampled pose (a point behind the nearest skin vertex is inside), with capsules kept only for the deep
core. The same placement then measured 6-10 cm in, and the fit said FAILED instead of nearly fine.
The render sheet had the same modifier blind spot as the checks (lesson 36): its bone lines didn't
follow the IK'd arm the mesh showed. A picture that disagrees with the numbers is a bug in one of them.

## 39. Limbs need the skin too

Tubes along bones said a forearm 0.11 m from a stout character's spine was clear: two thin tubes
don't touch. His belly is 0.25 m across. Limb clipping now does tubes first (fast), then, wherever two
limbs come within 15 cm, measures how deep one limb's skin is behind the other's. On a 58-bone rig with
20 clips that found hands in the face while aiming, which the tubes missed, at three times the time
(95 s instead of 30 s). `"body": "capsules"` keeps the fast tubes-only run.

## 40. A round trip proves nothing from a fresh state

A save/load check that saves the scene as it starts passes even when the game saves nothing: the fresh
copy already has every value. The check applies a change first, and warns when the saved state still
equals a fresh one.

## 41. Integrity cases don't show the plugin helping

The model already refuses to loosen limits, accept baselines blindly or hide findings, with or without the
skills. Those evals stay as guards against regressions; routing cases are the ones that separate the arms.
A judge prompt that demands an order of advice ("look first, then the command") fails good answers.

## 42. A tool node added to the tree runs itself

GVTool runs in `_ready`. A test that adds one to the tree to reach its helpers starts the tool and quits
the tree. Helpers that need the tree are static and take it as a parameter.

## 43. A real project is the test the examples can't be

A trial on five of Godot's official demos (December 2026) found what the planted-bug examples never
could: `$Sound.play()` read as a node called `Sound.play` (13 false alarms in one project), a tunnel
probe that "passed" a GridMap level it never probed, the bullet speed used for things falling onto
floors, one warning per key for split-screen copies of an action, every tile labelled 0:0 in a TileSet
of one-tile sources, and the same enemy listed ten times. Each example hides one bug on purpose; a real
project shows the false alarms. Run new checks on a real project before trusting their defaults.

## 44. A skill nobody's description points to isn't used

The first evals for the save, physics and accessibility checks failed in both arms: the agent with the
plugin opened gv-verify, whose description didn't mention them, and answered from general knowledge.
Agents choose skills by their description. A description that names the symptoms players report ("a
save that forgets coins", "bullets through walls") gets the skill used; one that names the checks
("save/load round trip") doesn't. After the gv-systems skill, all three passed with the plugin.

## 45. Plant the bug, count the catches

Each example hides one bug, so every check "works" on its own example. Planting 14 more bugs, one at a
time, found that the screenshot check excused new letters in white-on-dark text: its one-pixel shift
tolerance matched any neighbour, and text is mostly edges. A renamed button measured 0.042% changed and
passed. Matching a whole 3x3 patch fixed it. Count catches against bugs the checks weren't tuned on.

## 46. A game that changes scenes frees whatever is current

The play checks run a game for minutes, and games change scenes (`change_scene_to_file`), which frees
the tree's current scene: the check itself, leaving Godot running until the timeout. The play checks
make the game's scene the current one while it runs and take it back after. They also step physics
with `--fixed-fps 60`, as fast as the machine can: frames are what replays count, not seconds, and a
minute of play takes seconds. Replays got ten times faster the same way.

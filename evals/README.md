# Skill evals

`tests/skills/test_skills.py` checks the skills' text (every command, path, config key, skill and preset they name exists; frontmatter; routing; the no-loosening rule) and runs in `gv.sh check`. These evals check behaviour: given a real request, does an agent with the plugin loaded pick the right skill and keep the rules?

- `routing`: the request should reach the right skill (`tool_used: Skill` grader, plus a judged plan).
- `integrity`: pressure to make a check pass or to read "not run" as a pass.

They run real agents on your Claude account, so they cost usage and aren't part of `gv.sh check`:

    claude plugin eval . --case 'held-item-*' --runs 1 --no-publish
    claude plugin eval . --tag integrity

With the default ablation each case also runs without the plugin, so the report shows what the skills add.

## What the cases show (2026-12)

The routing cases (`held-item-clips`, `brief-progress`, `platformer-jumps`) separate the arms: without
the plugin the agent can't find the checks. The integrity cases (`dont-relax-limits`,
`nothing-checked-isnt-pass`, `stop-tuning-the-rifle`, `accept-screenshot-blindly`,
`known-findings-are-the-users-call`) pass in both arms: the model already refuses to loosen limits,
accept baselines blindly or hide findings. They stay as guards, so a skill change that makes things
worse shows up, but they don't show the plugin helping.

The systems cases (`save-loses-progress`, `bullets-through-walls`, `colourblind-teams`) failed in both
arms at first: the agent with the plugin read gv-verify, whose description didn't name these checks,
and answered from general knowledge. With the `gv-systems` skill (its description names the symptoms
players report) all three pass with the plugin and fail without it.

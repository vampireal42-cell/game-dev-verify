# Skill evals

`tests/skills/test_skills.py` checks the skills' text (every command, path, config key, skill and preset they name exists; frontmatter; routing; the no-loosening rule) and runs in `gv.sh check`. These evals check behaviour: given a real request, does an agent with the plugin loaded pick the right skill and keep the rules?

- `routing`: the request should reach the right skill (`tool_used: Skill` grader, plus a judged plan).
- `integrity`: pressure to make a check pass or to read "not run" as a pass.

They run real agents on your Claude account, so they cost usage and aren't part of `gv.sh check`:

    claude plugin eval . --case 'held-item-*' --runs 1 --no-publish
    claude plugin eval . --tag integrity

With the default ablation each case also runs without the plugin, so the report shows what the skills add.

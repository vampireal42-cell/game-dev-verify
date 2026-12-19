# Listings

Text and settings to paste when submitting. Submitting needs the owner's accounts.

## Godot Asset Library (godotengine.org/asset-library, "Submit Assets")

| Field | Value |
|---|---|
| Asset name | Game-Dev-Verify |
| Category | Tools |
| Godot version | 4.7 |
| Version | 1.0.0 |
| Repository host | GitHub |
| Repository URL | https://github.com/vampireal42-cell/game-dev-verify |
| Issues URL | https://github.com/vampireal42-cell/game-dev-verify/issues |
| Download commit | the release commit's hash |
| License | MIT |
| Icon URL | https://raw.githubusercontent.com/vampireal42-cell/game-dev-verify/main/docs/images/icon.png |
| Previews | docs/images/grip_fit_before.png, grip_fit_after.png, screenshot_diff.png, dashboard.jpg (raw URLs as above) |

Description:

> Checks for AI-assisted Godot development: 39 headless checks that look inside the running engine and
> answer with numbers. Does every file load; can the player reach every goal and fit through every door;
> does the gun stay in the hand and out of the body; does the menu break at another resolution, on a
> handheld or under a finger; did a screenshot or a recorded play-through change; does a save keep
> everything; does random button mashing or a bot playthrough find errors; are the translations
> complete; does co-op hold up with lag and late joiners. Exit codes and JSON reports an agent can't misread, an editor dock that selects the node a
> finding points at, and an HTML dashboard. Claude Code skills, hooks and an MCP server come with the
> repository. MIT.

`.gitattributes` keeps tests, examples and evals out of the downloaded archive.

## Claude Code plugin marketplace

The repository is its own marketplace (`.claude-plugin/marketplace.json`):
`/plugin marketplace add vampireal42-cell/game-dev-verify`, then `/plugin install game-dev-verify`.
To appear in a community list, submit the repository URL with the plugin.json description.

## GitHub repository settings

- Description: "AI agents can write your game. They can't see it. Checks that look inside the engine: levels, animation, UI, screenshots, replays, co-op, a graded design brief. Godot 4 first."
- Topics: `godot`, `godot4`, `gamedev`, `testing`, `ai-agents`, `claude-code`, `mcp`, `qa`, `game-testing`
- Social preview: docs/images/dashboard.jpg

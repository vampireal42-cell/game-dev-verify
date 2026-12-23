# Releasing

What the owner does, in order. Steps marked *owner* need the GitHub account; the rest anyone can run.

1. **Check everything passes** (about 40 minutes, the Unity and Unreal editors closed on the examples):
   `python bin/nightly.py` writes `reports/nightly/<date>.md`; every line must say passed.
2. **Versions** are in `.claude-plugin/plugin.json`, `addons/game_dev_verify/plugin.cfg`,
   `unity/Packages/com.gamedevverify.unity/package.json`, `unreal/Plugins/GameDevVerify/GameDevVerify.uplugin`
   and `docs/listing.md`; the CHANGELOG has a section for the version with its date.
3. **Tag** the release commit and push the tag:
   `git tag -a v1.0.0 -m "Game-Dev-Verify 1.0.0"` then `git push origin v1.0.0`.
4. *owner* **Make the repository public** (Settings > General > Danger Zone > Change visibility).
5. *owner* **Create the GitHub release** from the tag (Releases > Draft a new release): title
   "Game-Dev-Verify 1.0.0", body from [notes-1.0.0.md](notes-1.0.0.md).
6. *owner* **Polish the repository page:**
   - Settings > General > Social preview: upload `docs/images/social.png`.
   - About (the cog beside it): description "AI agents can write your game. They can't see it. Checks that look
     inside Unreal, Unity and Godot and answer with numbers.", and topics `gamedev`, `unreal-engine`, `unity`,
     `godot`, `testing`, `ai-agents`, `claude-code`, `mcp`, `qa`.
7. *owner* **Listings**, optional: the Godot Asset Library entry in [listing.md](listing.md).

Pictures are generated, so they stay true: `python tools_dev/gen_readme_art.py` (the README's),
`python tools_dev/gen_engines_svg.py` (from the planted suites),
`python tools_dev/gen_social_png.py` (needs Pillow), `python tools_dev/gen_demo_svg.py` (runs the demo).

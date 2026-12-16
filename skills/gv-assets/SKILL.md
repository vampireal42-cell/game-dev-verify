---
name: gv-assets
description: Audit imported models and textures with game-dev-verify (real size per asset type, pivot at the base, upright, mirrored or unapplied scale, triangle and material budgets, collision present and simple, texture size, power of two and mipmaps) and check every asset has a credits row naming any AI tool used, with an AI-disclosure summary. Use after importing or regenerating any model, texture or sound, and before a release.
---

1. Config: usually `verify/assets.json` (`examples/assets/assets.json` in game-dev-verify is a working one). Asset types come from the game: what a prop, a building piece or a character may measure. Take the sizes from the design and the player's size, not from the assets being checked.
2. Run `tools/gv.sh import` after new files arrive, then `tools/gv.sh assets verify/assets.json`. Quote the "Looked at" line.
3. Read the per-file lines (size, triangles, materials, collision shapes) as well as the findings. A size that's 100× off is almost always units (cm vs m); one that's on its side is a Z-up export. Fix those in the export or the import settings (scale, root type, "apply root scale"), not by scaling nodes in scenes.
4. For a look at a model, render a sheet: list it in a sheet config and run `tools/gv.sh sheet verify/sheet.json` (opens a window). The sheet shows its bounds and size from the front, side and top.
5. Credits: every model, texture and sound needs a row in the credits file with its author, licence and AI tool ("none" if none). Missing rows FAIL; an empty AI cell warns. The "AI disclosure" line counts files per AI tool, which is what store forms (for example Steam's AI content survey) ask for. Never fill in the AI column by guessing: ask the user where an asset came from.
6. Don't raise budgets or widen size ranges to pass; report and let the user decide.

# Example brief

A small brief for the Unity example, tagged so `gv-unity brief` can grade it. Some lines are built, some broken on
purpose, one names something that isn't there, and one has no tag.

## Look and feel

- No tile is an invisible wall <!-- gv: tiles verify/tiles.json | check=tile_invisible -->
- Tiles' collision stays inside the tile <!-- gv: tiles verify/tiles.json | check=tile_bounds -->
- The 2D hero's run doesn't bob <!-- gv: anim2d verify/anim2d.json | check=frame_baseline | level=warn -->

## Content

- There is a menu scene <!-- gv: exists Assets/Scenes/Menu.unity -->
- There is a pause menu <!-- gv: exists Assets/Scenes/Pause.unity -->
- The hero has a rig <!-- gv: exists Assets/Prefabs/Hero.prefab::Armature -->
- Every item has a title and a sane weight <!-- gv: data verify/data.json -->
- The network code checks who sent each RPC <!-- gv: rpc | check=rpc_sender | level=warn -->

## Rules

- The game feels fun to play

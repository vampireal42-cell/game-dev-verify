# Example brief

A small brief for the examples in this repo, tagged so `gv.sh brief` can grade it. Some lines are
built, some broken on purpose, one names something that isn't there, and one has no tag.

## Look and feel

- The tile set has no invisible walls <!-- gv: tiles res://examples/tileset/tiles.json | check=tile_invisible -->
- Every tile's collision stays inside its tile <!-- gv: tiles res://examples/tileset/tiles.json | check=tile_bounds -->
- The walker's idle animation doesn't jitter <!-- gv: anim2d res://examples/anim2d/anim2d.json | text="idle" -->
- The walker's walk cycle doesn't bob <!-- gv: anim2d res://examples/anim2d/anim2d.json | check=frame_baseline | text="walk" | level=warn -->

## Content

- There is a menu screen <!-- gv: exists res://examples/ui/menu.tscn -->
- There is a pause menu <!-- gv: exists res://examples/ui/pause_menu.tscn -->
- The menu has a credits button <!-- gv: exists res://examples/ui/menu.tscn::Credits -->
- The rifle holder can hold a rifle <!-- gv: exists res://examples/fit/holder.tscn::Skeleton3D/HandAttachment/Rifle -->
- Every item has a unique id and a price in range <!-- gv: data res://examples/data/data.json -->

## Rules

- A rifle's roll is measured about its barrel <!-- gv: test --only test_grip_fit -->
- The game feels fun to play

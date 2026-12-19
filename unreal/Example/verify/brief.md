# Example brief

A small brief for the Unreal example, tagged so `gv-unreal brief` can grade it. Some lines are built, some broken
on purpose, one names something that isn't there, and one has no tag.

## Look and feel

- Kit pieces don't flicker <!-- gv: pieces verify/pieces.json | check=piece_zfight -->
- Walls stop the player <!-- gv: pieces verify/pieces.json | check=piece_blocks -->

## Content

- There is a play map <!-- gv: exists /Game/Maps/L_Play -->
- There is a pause menu <!-- gv: exists /Game/UI/WBP_Pause -->
- The crate kit piece exists <!-- gv: exists /Game/Kit/SM_Kit_Crate -->
- Every item has a title and a sane weight <!-- gv: data verify/data.json -->
- Server calls are validated <!-- gv: rpc | check=rpc_validate | level=warn -->

## Rules

- The game feels fun to play

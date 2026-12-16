extends Node3D
## The example character's script: footstep() is what the walk clip's method track calls.

var steps: int = 0


func footstep() -> void:
	steps += 1

extends Node3D
## Example per-frame script: cheap, many copies.

@export var speed: float = 1.0


func _process(delta: float) -> void:
	rotate_y(speed * delta)

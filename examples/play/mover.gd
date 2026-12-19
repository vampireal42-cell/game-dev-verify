extends AnimatableBody2D
## A moving platform for the bot example: slides between `left` and `right` (its centre's x) and back.

@export var left: float = 0.0
@export var right: float = 200.0
@export var speed: float = 60.0
var _direction: float = 1.0


func _physics_process(delta: float) -> void:
	var x: float = position.x + _direction * speed * delta
	if x >= right or x <= left:
		_direction = -_direction
		x = clampf(x, left, right)
	position.x = x

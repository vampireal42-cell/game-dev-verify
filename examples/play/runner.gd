extends CharacterBody2D
## A small platformer runner for the play examples (monkey, bot). Its bug: a dash (ui_cancel) moves a
## trail node that's only looked up on the ground, so dashing in the air hits a null.

@export var speed: float = 200.0
@export var jump_velocity: float = -420.0
@export var gravity: float = 980.0
var _trail: Node2D
var coins: int = 0


func _physics_process(delta: float) -> void:
	velocity.x = Input.get_axis(&"ui_left", &"ui_right") * speed
	if is_on_floor():
		_trail = get_node_or_null("Trail") as Node2D
		if Input.is_action_pressed(&"ui_accept"):
			velocity.y = jump_velocity
	else:
		velocity.y += gravity * delta
		_trail = null
	if Input.is_action_just_pressed(&"ui_cancel"):
		_trail.position = Vector2(-velocity.x * 0.05, 0.0)
		velocity.x *= 3.0
	move_and_slide()

extends CharacterBody3D
## The eyes example: moves right while ui_right is held, and plays "bob" while moving.

const SPEED: float = 3.0


func _physics_process(_delta: float) -> void:
	var going: float = Input.get_action_strength("ui_right") - Input.get_action_strength("ui_left")
	velocity = Vector3(going * SPEED, 0, 0)
	move_and_slide()
	var anim := $AnimationPlayer as AnimationPlayer
	if absf(going) > 0.0 and anim.current_animation != "bob":
		anim.play("bob")
	elif going == 0.0 and anim.current_animation == "bob":
		anim.stop()


func ping(text: String) -> String:
	return "pong: " + text

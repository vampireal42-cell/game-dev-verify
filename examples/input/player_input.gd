extends Node
## Example code for the input check: it asks for "crouch", which the input map doesn't have.


func _physics_process(_delta: float) -> void:
	if Input.is_action_just_pressed("jump"):
		print("jump")
	if Input.is_action_pressed("interact") or Input.is_action_pressed(&"crouch"):
		print("use")
	var x: float = Input.get_axis("move_left", "move_left")
	if Input.is_action_just_pressed("dash") and x != 0.0:
		print("dash")

extends CharacterBody2D
## Walks left and right on the ui_left / ui_right actions, for the replay example and tests.

@export var speed: float = 200.0


func _physics_process(_delta: float) -> void:
	velocity = Vector2(Input.get_axis(&"ui_left", &"ui_right") * speed, 0.0)
	move_and_slide()

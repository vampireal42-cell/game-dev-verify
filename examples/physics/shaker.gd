extends RigidBody3D
## A crate a buggy script keeps nudging left and right: it never settles.

var _flip: float = 1.0


func _physics_process(_delta: float) -> void:
	_flip = -_flip
	linear_velocity.x = _flip * 0.5

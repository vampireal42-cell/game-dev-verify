extends Node3D
## Fixture for test_health.gd: one good node path, one broken, one made at runtime.

@onready var good: Node3D = $Body
@onready var gone: Node3D = $OldName/Lamp
@onready var unique_ok: Node = %Panel


func _ready() -> void:
	var later: Node = get_node_or_null("MadeLater")
	print(good, gone, unique_ok, later)


func on_pressed() -> void:
	pass

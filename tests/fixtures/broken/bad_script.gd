extends Node
## Deliberately broken: an undeclared name. Used by test_load_check.gd.


func _ready() -> void:
	var count: int = undeclared_thing
	print(count)

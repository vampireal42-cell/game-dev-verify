extends Node
## Fixture scenario for test_scenarios.gd.


func _ready() -> void:
	print("FAIL the door never opened")
	get_tree().quit(1)

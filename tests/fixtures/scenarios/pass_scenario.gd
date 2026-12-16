extends Node
## Fixture scenario for test_scenarios.gd.


func _ready() -> void:
	print("SCENARIO pass_scenario ok")
	get_tree().quit(0)

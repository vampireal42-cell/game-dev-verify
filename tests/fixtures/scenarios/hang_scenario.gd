extends Node
## Fixture scenario for test_scenarios.gd.
## Never quits: the runner must stop it at the time limit.


func _ready() -> void:
	print("waiting forever")

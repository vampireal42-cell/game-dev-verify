extends Node2D
## For the determinism example: crates spawned and nudged with the global random numbers (seeded, so
## every run is the same) and one "Wind" node whose generator is seeded from the clock (the bug).

@export var crates: int = 5
var _wind: RandomNumberGenerator = RandomNumberGenerator.new()


func _ready() -> void:
	_wind.randomize()
	for i: int in crates:
		var crate := Node2D.new()
		crate.position = Vector2(randf_range(0.0, 400.0), randf_range(0.0, 200.0))
		crate.add_to_group(&"crates")
		add_child(crate)


func _physics_process(_delta: float) -> void:
	for crate: Node in get_tree().get_nodes_in_group(&"crates"):
		(crate as Node2D).position += Vector2(randf_range(-1.0, 1.0), randf_range(-1.0, 1.0))
	($Wind as Node2D).position.x += _wind.randf_range(-1.0, 1.0)

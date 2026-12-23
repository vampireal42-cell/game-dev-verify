extends Node3D
## The town. Its bugs: it hands out the new game's gold every time it opens, and its chest forgets it was opened.

@onready var progress: Node = get_node("/root/ExampleProgress")


func _ready() -> void:
	progress.set("gold", 100)  # planted: should only happen in a new game
	progress.set("visits", int(progress.get("visits")) + 1)


func leave() -> void:
	get_tree().change_scene_to_file("res://examples/travel/cave.tscn")

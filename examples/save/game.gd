extends Node3D
## A tiny game with its own save and load. Its bug: save_game() forgets the player's gold.

const PATH: String = "user://gv_example_save.json"

@onready var player: Node3D = $Player


func save_game() -> void:
	var chests: Dictionary = {}
	for chest: Node in get_tree().get_nodes_in_group("persist"):
		chests[str(get_path_to(chest))] = chest.get("opened")
	var data: Dictionary = {"health": player.get("health"), "pos": [player.position.x, player.position.y, player.position.z], "chests": chests}
	var f := FileAccess.open(PATH, FileAccess.WRITE)
	f.store_string(JSON.stringify(data))


func load_game() -> void:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(PATH)) as Dictionary
	player.set("health", int(data["health"]))
	var p: Array = data["pos"] as Array
	player.position = Vector3(p[0], p[1], p[2])
	var chests: Dictionary = data["chests"] as Dictionary
	for path: Variant in chests:
		get_node(str(path)).set("opened", bool(chests[path]))

extends GVSmokeAdapter
## Example adapter: the smallest "game". The host spawns one box player per peer (a
## MultiplayerSpawner), each player's position is synced from its owner (a MultiplayerSynchronizer),
## and "move" moves this peer's own box 5 m along X. State: how many players this peer sees, and the
## smallest X among the boxes it does not own (so "others_min_x >= 4.9" means it saw everyone move,
## including clients seeing other clients, which goes through the host's relay).
## Actions: "spawn" (host: a box for every peer without one, and none for peers gone), "move" (any peer).

const STEP: float = 5.0

var _world: Node3D
var _spawner: MultiplayerSpawner


func _ready() -> void:
	_world = Node3D.new()
	_world.name = "World"
	add_child(_world)
	_spawner = MultiplayerSpawner.new()
	_spawner.name = "Spawner"
	add_child(_spawner)
	_spawner.spawn_path = _spawner.get_path_to(_world)
	_spawner.spawn_function = _make_player


func smoke_step(action: String, _args: Dictionary) -> void:
	match action:
		"spawn":
			if multiplayer.is_server():
				var ids: Array[int] = [multiplayer.get_unique_id()]
				ids.append_array(Array(multiplayer.get_peers()))
				for child: Node in _world.get_children():
					if not ids.has(int(str(child.name))):
						child.queue_free()
				for id: int in ids:
					if _world.get_node_or_null(str(id)) == null:
						_spawner.spawn(id)
		"move":
			var mine := _world.get_node_or_null(str(multiplayer.get_unique_id())) as Node3D
			if mine != null:
				mine.position.x += STEP
		_:
			super.smoke_step(action, _args)


## Before leaving: stop sending this peer's position, as a game should when a player quits.
func smoke_leave() -> void:
	var mine := _world.get_node_or_null(str(multiplayer.get_unique_id()))
	if mine != null:
		(mine.get_node("Sync") as MultiplayerSynchronizer).public_visibility = false
	await get_tree().process_frame


func smoke_state() -> Dictionary:
	var others_min_x: float = INF
	for child: Node in _world.get_children():
		var box := child as Node3D
		if box.get_multiplayer_authority() != multiplayer.get_unique_id():
			others_min_x = minf(others_min_x, box.position.x)
	var boxes: Dictionary = {}
	for child: Node in _world.get_children():
		boxes[str(child.name)] = snappedf((child as Node3D).position.x, 0.001)
	return {"players": _world.get_child_count(), "others_min_x": others_min_x if not is_inf(others_min_x) else -1.0, "boxes": boxes}


func _make_player(owner_id: Variant) -> Node:
	var box := Node3D.new()
	box.name = str(owner_id)
	var sync := MultiplayerSynchronizer.new()
	sync.name = "Sync"
	var replication := SceneReplicationConfig.new()
	replication.add_property(NodePath(".:position"))
	sync.replication_config = replication
	box.add_child(sync)
	# After the synchronizer is a child: authority set earlier does not reach children added later.
	box.set_multiplayer_authority(int(owner_id))
	return box

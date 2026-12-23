extends Node3D
## A tiny networked game: the server spawns one runner per client (and one for itself unless it's a dedicated server),
## and owns a door every peer can see. Its bugs: an alert for one player reaches everyone for a moment, the paint never replicates, any client can still rename itself after
## the roster is locked, and the round number reaches only the peers connected when it changed.

const RUNNER: PackedScene = preload("res://examples/multiplayer/runner.tscn")

@export var dedicated: bool = false
var painted: bool = false
var round_number: int = 0
var locked: bool = false
var hud: bool = true
var alerted: bool = false
@onready var runners: Node3D = $Runners
@onready var door: Node3D = $Door


func _ready() -> void:
	var spawner: MultiplayerSpawner = $Spawner
	spawner.spawn_function = _make
	if not multiplayer.is_server():
		return
	if not dedicated:
		spawner.spawn(1)
	multiplayer.peer_connected.connect(func(id: int) -> void: spawner.spawn(id))
	multiplayer.peer_disconnected.connect(func(id: int) -> void:
		var gone: Node = runners.get_node_or_null(str(id))
		if gone != null:
			gone.queue_free())


func _make(id: Variant) -> Node:
	var runner: Node3D = RUNNER.instantiate() as Node3D
	runner.name = str(id)
	runner.set("peer", int(id))
	runner.position = Vector3(runners.get_child_count() * 2.0, 0, 0)
	return runner


## A client asks the server for another name.
@rpc("any_peer", "call_local", "reliable")
func ask_name(wanted: String) -> void:
	if not multiplayer.is_server():
		return
	# planted: doesn't look at locked
	var runner: Node = runners.get_node_or_null(str(multiplayer.get_remote_sender_id()))
	if runner != null:
		runner.set("player_name", wanted)


## The server tells one client to hide its HUD.
@rpc("authority", "call_remote", "reliable")
func hide_hud() -> void:
	hud = false


## The server alerts one player.
@rpc("authority", "call_remote", "reliable")
func alert(id: int) -> void:
	alerted = true  # planted: before asking who it's for
	if id != multiplayer.get_unique_id():
		for i: int in 3:
			await get_tree().physics_frame
		alerted = false


@rpc("any_peer", "call_remote", "reliable")
func ask_open() -> void:
	if multiplayer.is_server() and not locked:
		door.set("open", true)


@rpc("authority", "call_local", "reliable")
func next_round(number: int) -> void:
	round_number = number  # planted: a client that joins later never hears of it

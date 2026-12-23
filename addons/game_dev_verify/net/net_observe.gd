extends Node
## One peer of gv multiplayer or gv dedicated: the server or a client, in its own headless Godot. It starts the network,
## opens the config's scene, does what the run folder's files tell it (the protocol is in core/net_run.py) and writes
## down what it sees. Not meant to be started by hand.
##
## Config: "scene", "adapter" (a GVPlayAdapter), and to compare the players: "players", which finds them ("group:players",
## or a node whose children they are), with "player_name" (the property that holds a player's name, default
## "player_name") and "player_owner" (the property that holds its owner's peer ID, when the server has authority over
## the players; default: the node's multiplayer authority).

var collector := GVErrorCollector.new()
var config: Dictionary = {}
var adapter: GVPlayAdapter = null
var dir: String = ""
var label: String = ""
var step: int = 0
var ready_sent: bool = false
var busy: bool = false
var leaving: bool = false
var room: int = 32  # clients the server takes


func _ready() -> void:
	_start.call_deferred()


func _start() -> void:
	OS.add_logger(collector)
	var args: PackedStringArray = OS.get_cmdline_user_args()
	dir = GVConfig.arg(args, "--dir")
	label = GVConfig.arg(args, "--label")
	step = int(GVConfig.arg(args, "--first", "0"))
	room = int(GVConfig.arg(args, "--room", "32"))
	var errors: PackedStringArray = []
	config = GVConfig.load_json(GVConfig.arg(args, "--config"), errors)
	if not errors.is_empty():
		_fail("; ".join(errors))
		return
	var path: String = str(config.get("adapter", ""))
	if not path.is_empty():
		var script := load(path) as GDScript if ResourceLoader.exists(path) else null
		adapter = script.new() as GVPlayAdapter if script != null and script.can_instantiate() else null
		if adapter == null:
			_fail("the adapter %s can't be loaded or doesn't extend GVPlayAdapter" % path)
			return
		adapter.role = GVConfig.arg(args, "--role")
		adapter.index = int(GVConfig.arg(args, "--index", "0"))
	var packed := load(str(config.get("scene", ""))) as PackedScene if ResourceLoader.exists(str(config.get("scene", ""))) else null
	if packed == null:
		_fail("can't load %s" % config.get("scene", ""))
		return
	get_tree().current_scene = null
	# The network first, then at once the scene: its _ready() can ask is_server(), and nothing arrives in between.
	var problem: String = _connect(GVConfig.arg(args, "--role"), int(GVConfig.arg(args, "--port")))
	if not problem.is_empty():
		_fail(problem)
		return
	GVPlay.start(get_tree(), packed, 1)
	get_tree().physics_frame.connect(_tick)


func _connect(role: String, port: int) -> String:
	if adapter != null and adapter.connect_to(role, "127.0.0.1", port, room):
		return ""
	var peer := ENetMultiplayerPeer.new()
	var code: Error = peer.create_server(port, room) if role == "host" else peer.create_client("127.0.0.1", port)
	if code != OK:
		return "can't %s port %d: %s" % ["listen on" if role == "host" else "connect to", port, error_string(code)]
	multiplayer.multiplayer_peer = peer
	return ""


func _fail(why: String) -> void:
	_put("error_%s.txt" % label, why)
	get_tree().quit(2)


func _put(file: String, text: String) -> void:
	var path: String = dir.path_join(file)
	var f := FileAccess.open(path + ".tmp", FileAccess.WRITE)
	f.store_string(text)
	f.close()
	DirAccess.rename_absolute(path + ".tmp", path)


func _online() -> bool:
	return multiplayer.multiplayer_peer != null and multiplayer.multiplayer_peer.get_connection_status() == MultiplayerPeer.CONNECTION_CONNECTED


func _tick() -> void:
	if FileAccess.file_exists(dir.path_join("stop")):
		get_tree().quit(0)
		return
	if leaving or busy:
		return
	if not ready_sent:
		if _online():
			ready_sent = true
			_put("ready_%s.json" % label, JSON.stringify({"id": str(multiplayer.get_unique_id())}))
		return
	var file: String = dir.path_join("do_%d.json" % step)
	if FileAccess.file_exists(file):
		busy = true
		await _run(JSON.parse_string(FileAccess.get_file_as_string(file)) as Dictionary)
		step += 1
		busy = false


func _run(todo: Dictionary) -> void:
	if not (todo["peers"] as Array).has(label):
		return
	var tree: SceneTree = get_tree()
	var before: Dictionary = _sample(todo)
	var early: Array[Dictionary] = []
	_put("before_%d_%s.json" % [step, label], JSON.stringify(before))
	while not FileAccess.file_exists(dir.path_join("go_%d" % step)):
		if FileAccess.file_exists(dir.path_join("stop")):
			return
		await tree.physics_frame
		if int(todo["keep"]) == int(todo["frames"]):
			_note(early, before, _sample(todo))
	var action: String = str((todo["do"] as Dictionary).get(label, ""))
	var problem: String = ""
	if action == "_gv_leave":
		leaving = true
	elif not action.is_empty():
		var said: Variant = await adapter.step(tree.current_scene, action, todo["args"] as Dictionary) if adapter != null else "no adapter"
		problem = str(said) if said is String else ""
	var samples: Array[Dictionary] = []
	for i: int in int(todo["frames"]):
		await tree.physics_frame
		if i >= int(todo["frames"]) - int(todo["keep"]):
			samples.append(_sample(todo))
	if not _online() and problem.is_empty():
		problem = "it lost its connection"
	_put("state_%d_%s.json" % [step, label], JSON.stringify({"samples": samples, "early": early, "errors": collector.take(), "problem": problem}))
	if leaving:
		multiplayer.multiplayer_peer.close()
		await tree.create_timer(0.2).timeout  # let ENet say goodbye
		tree.quit(0)


## Another peer may be told to go, and act, a moment before this one: what changed here meanwhile counts too.
func _note(early: Array[Dictionary], before: Dictionary, now: Dictionary) -> void:
	if now["values"] != before["values"] or now["actor"] != before["actor"] or now["roster"] != before["roster"]:
		if early.is_empty() or early[-1] != now:
			early.append(now)


func _sample(todo: Dictionary) -> Dictionary:
	var out: Dictionary = {"values": {}, "actor": null, "roster": null, "peers": []}
	var tree: SceneTree = get_tree()
	var state: Variant = null
	for key_v: Variant in todo["keys"] as Array:
		var key: String = str(key_v)
		if key.contains(":"):
			out["values"][key] = GVPlayAdapter.read_in(tree, key)
		elif adapter != null:
			if state == null:
				state = GVPlayAdapter.plain(adapter.state(tree.current_scene))
			out["values"][key] = GVPlayAdapter.dig(state, key)
	if todo.get("roster", false):
		out["roster"] = _roster()
	if todo.get("actor") != null:
		out["actor"] = _actor(str(todo["actor"]))
	if multiplayer.is_server():
		for id: int in multiplayer.get_peers():
			(out["peers"] as Array).append(str(id))
	return out


func _players() -> Array[Node]:
	var spec: String = str(config.get("players", "group:players"))
	var out: Array[Node] = []
	if spec.begins_with("group:"):
		out.assign(get_tree().get_nodes_in_group(spec.substr(6)))
	else:
		var parent: Node = GVPlayAdapter.find_in(get_tree(), spec)
		if parent != null:
			out.assign(parent.get_children())
	return out.filter(func(n: Node) -> bool: return not n.is_queued_for_deletion())


func _owner_of(player: Node) -> int:
	var prop: String = str(config.get("player_owner", ""))
	return int(player.get(prop)) if not prop.is_empty() and prop in player else player.get_multiplayer_authority()


func _roster() -> Dictionary:
	var out: Dictionary = {}
	var named: String = str(config.get("player_name", "player_name"))
	for n: Node in _players():
		var at: Variant = GVPlay.position_of(n)
		var script := n.get_script() as Script
		var id: String = str(_owner_of(n))
		if out.has(id):
			id += " (again)"  # two players of one owner: the roster won't match the connected IDs
		out[id] = {"name": GVPlayAdapter.plain(n.get(named)) if named in n else null, "local": _owner_of(n) == multiplayer.get_unique_id(),
			"pawn": n.scene_file_path if not n.scene_file_path.is_empty() else script.resource_path if script != null else n.get_class(),
			"position": GVPlayAdapter.plain(at) if at != null else [0, 0, 0]}
	return out


## Who decides about a node here, and whether anything replicates it (a synchronizer for it, or a spawner that made it).
func _actor(path: String) -> Dictionary:
	var n: Node = null
	if path.begins_with("player:"):
		for p: Node in _players():
			if str(_owner_of(p)) == path.substr(7):
				n = p
	else:
		n = GVPlayAdapter.find_in(get_tree(), path)
	if n == null:
		return {"authority": null, "replicates": false}
	var replicates: bool = false
	for s: Node in get_tree().root.find_children("*", "MultiplayerSynchronizer", true, false):
		replicates = replicates or s.get_node_or_null((s as MultiplayerSynchronizer).root_path) == n
	for s: Node in get_tree().root.find_children("*", "MultiplayerSpawner", true, false):
		replicates = replicates or s.get_node_or_null((s as MultiplayerSpawner).spawn_path) == n.get_parent()
	return {"authority": n.is_multiplayer_authority(), "replicates": replicates}

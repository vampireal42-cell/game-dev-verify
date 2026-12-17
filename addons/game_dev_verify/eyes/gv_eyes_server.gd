class_name GVEyesServer
extends Node
## Eyes on a running game: a bridge an agent talks to while the game runs. Listens on 127.0.0.1 only
## and answers newline-delimited JSON requests that carry the token it was started with:
##   {"token": "...", "id": 1, "cmd": "snapshot", "paths": ["Player"]}  ->  {"id": 1, "ok": true, "result": {...}}
## Commands:
##   ping                                   engine, scene, fps, headless
##   tree {path, depth}                     node names, types and scripts under a node
##   get {path, props}  set {path, prop, value}  call {path, method, args}
##   input {action, pressed, strength} | {key: "W", pressed} | {mouse_button: 1, pressed, position: [x, y]}
##   hold {action, seconds}                 press, wait, release
##   wait {frames | seconds}
##   snapshot {paths, props}                position, rotation, velocity, visible, playing animation,
##                                          AnimationTree state, plus any props named
##   screenshot {camera, file}              PNG from the main view or a given camera (needs a window)
##   record_start {file}  record_stop       record the player's input events (with timing) to JSON
##   replay {file}                          play recorded input back at its timing
##   quit
## Paths are relative to the current scene, or absolute ("/root/...").

var token: String = ""
var port: int = 0
var _server := TCPServer.new()
var _clients: Array[Dictionary] = []
var _recording: Array[Dictionary] = []
var _record_file: String = ""
var _record_started: int = 0
var _shots: int = 0


func _init(access_token: String = "") -> void:
	token = access_token if not access_token.is_empty() else new_token()
	name = "GVEyes"
	process_mode = Node.PROCESS_MODE_ALWAYS


static func new_token() -> String:
	var crypto := Crypto.new()
	return crypto.generate_random_bytes(16).hex_encode()


## Listens on 127.0.0.1:`wanted` (0 = any free port). Returns OK or an error.
func start(wanted: int = 0) -> Error:
	var code: Error = _server.listen(wanted, "127.0.0.1")
	if code == OK:
		port = _server.get_local_port()
	return code


func _process(_delta: float) -> void:
	while _server.is_connection_available():
		var peer: StreamPeerTCP = _server.take_connection()
		_clients.append({"peer": peer, "buffer": "", "busy": false})
	for client: Dictionary in _clients:
		var peer: StreamPeerTCP = client["peer"]
		peer.poll()
		if peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
			continue
		var available: int = peer.get_available_bytes()
		if available > 0:
			client["buffer"] = str(client["buffer"]) + peer.get_utf8_string(available)
		if bool(client["busy"]):
			continue
		var buffer: String = client["buffer"]
		var nl: int = buffer.find("\n")
		if nl >= 0:
			client["buffer"] = buffer.substr(nl + 1)
			client["busy"] = true
			_serve(client, buffer.substr(0, nl))
	_clients = _clients.filter(func(c: Dictionary) -> bool: return (c["peer"] as StreamPeerTCP).get_status() == StreamPeerTCP.STATUS_CONNECTED)


func _serve(client: Dictionary, line: String) -> void:
	var reply: Dictionary = await handle_line(line)
	var peer: StreamPeerTCP = client["peer"]
	peer.put_data((JSON.stringify(reply) + "\n").to_utf8_buffer())
	client["busy"] = false


## Answers one request line (public so tests can call it without a socket).
func handle_line(line: String) -> Dictionary:
	var parsed: Variant = JSON.parse_string(line)
	if not parsed is Dictionary:
		return {"id": null, "ok": false, "error": "not a JSON object"}
	var req: Dictionary = parsed
	var id: Variant = req.get("id")
	if str(req.get("token", "")) != token:
		return {"id": id, "ok": false, "error": "bad token"}
	var result: Variant = await run(str(req.get("cmd", "")), req)
	if result is Dictionary and (result as Dictionary).has("error"):
		return {"id": id, "ok": false, "error": (result as Dictionary)["error"]}
	return {"id": id, "ok": true, "result": result}


func _node(path: String) -> Node:
	if path.begins_with("/"):
		return get_tree().root.get_node_or_null(path)
	var scene: Node = get_tree().current_scene
	if scene == null:
		return null
	return scene if path.is_empty() or path == "." else scene.get_node_or_null(path)


func run(cmd: String, req: Dictionary) -> Variant:
	match cmd:
		"ping":
			var scene: Node = get_tree().current_scene
			return {"engine": Engine.get_version_info()["string"], "scene": scene.scene_file_path if scene != null else "",
				"fps": Engine.get_frames_per_second(), "headless": DisplayServer.get_name() == "headless", "frame": Engine.get_process_frames()}
		"tree":
			var root: Node = _node(str(req.get("path", ".")))
			return {"error": "no node at %s" % req.get("path", ".")} if root == null else tree(root, int(req.get("depth", 3)))
		"get":
			var node: Node = _node(str(req.get("path", ".")))
			if node == null:
				return {"error": "no node at %s" % req.get("path", ".")}
			var out: Dictionary = {}
			for prop: Variant in req.get("props", []) as Array:
				out[str(prop)] = to_json(node.get_indexed(NodePath(str(prop))))
			return out
		"set":
			var node: Node = _node(str(req.get("path", ".")))
			if node == null:
				return {"error": "no node at %s" % req.get("path", ".")}
			var prop: String = str(req.get("prop", ""))
			node.set_indexed(NodePath(prop), from_json(req.get("value"), typeof(node.get_indexed(NodePath(prop)))))
			return to_json(node.get_indexed(NodePath(prop)))
		"call":
			var node: Node = _node(str(req.get("path", ".")))
			var method: String = str(req.get("method", ""))
			if node == null or not node.has_method(method):
				return {"error": "can't call %s on %s" % [method, req.get("path", ".")]}
			var value: Variant = await node.callv(method, req.get("args", []) as Array)
			return to_json(value)
		"input":
			return send_input(req)
		"hold":
			var action: String = str(req.get("action", ""))
			if not InputMap.has_action(action):
				return {"error": "no input action '%s'" % action}
			Input.action_press(action, float(req.get("strength", 1.0)))
			await _wait_seconds(float(req.get("seconds", 0.5)))
			Input.action_release(action)
			return {"held": action}
		"wait":
			if req.has("frames"):
				for i: int in int(req["frames"]):
					await get_tree().process_frame
			else:
				await _wait_seconds(float(req.get("seconds", 0.5)))
			return {"frame": Engine.get_process_frames()}
		"snapshot":
			var out: Dictionary = {}
			for p: Variant in req.get("paths", ["."]) as Array:
				var node: Node = _node(str(p))
				out[str(p)] = snapshot(node, req.get("props", []) as Array) if node != null else null
			return out
		"screenshot":
			return await screenshot(str(req.get("camera", "")), str(req.get("file", "")))
		"record_start":
			_recording.clear()
			_record_file = str(req.get("file", "user://eyes/input.json"))
			_record_started = Time.get_ticks_msec()
			set_process_input(true)
			return {"recording": _record_file}
		"record_stop":
			set_process_input(false)
			var events: Array[Dictionary] = _recording.duplicate()
			GVReport.write_json(_record_file, events)
			return {"file": ProjectSettings.globalize_path(_record_file), "events": events.size()}
		"replay":
			return await replay(str(req.get("file", "user://eyes/input.json")))
		"quit":
			get_tree().quit.call_deferred(int(req.get("code", 0)))
			return {"quitting": true}
	return {"error": "unknown command '%s'" % cmd}


func _wait_seconds(seconds: float) -> void:
	var started: int = Time.get_ticks_msec()
	while (Time.get_ticks_msec() - started) / 1000.0 < seconds:
		await get_tree().process_frame


static func tree(node: Node, depth: int) -> Dictionary:
	var out: Dictionary = {"name": str(node.name), "type": node.get_class()}
	var script := node.get_script() as Script
	if script != null and not script.resource_path.is_empty():
		out["script"] = script.resource_path
	if not node.scene_file_path.is_empty():
		out["scene"] = node.scene_file_path
	if depth > 0 and node.get_child_count() > 0:
		var kids: Array[Dictionary] = []
		for child: Node in node.get_children():
			kids.append(tree(child, depth - 1))
		out["children"] = kids
	elif node.get_child_count() > 0:
		out["child_count"] = node.get_child_count()
	return out


## The usual things to know about a node, plus `props`.
static func snapshot(node: Node, props: Array) -> Dictionary:
	var out: Dictionary = {"type": node.get_class()}
	if node is Node3D:
		var n := node as Node3D
		out["position"] = to_json(n.global_position)
		out["rotation_deg"] = to_json(n.global_rotation_degrees)
		out["visible"] = n.is_visible_in_tree()
	elif node is CanvasItem:
		out["visible"] = (node as CanvasItem).is_visible_in_tree()
		if node is Node2D:
			out["position"] = to_json((node as Node2D).global_position)
			out["rotation_deg"] = snappedf((node as Node2D).global_rotation_degrees, 0.01)
	for key: String in ["velocity", "linear_velocity"]:
		if key in node:
			out["velocity"] = to_json(node.get(key))
	var players: Array[Node] = node.find_children("*", "AnimationPlayer", true, false)
	if node is AnimationPlayer:
		players.push_front(node)
	if not players.is_empty():
		var ap := players[0] as AnimationPlayer
		out["animation"] = {"playing": str(ap.current_animation), "position": snappedf(ap.current_animation_position, 0.01)}
	var trees: Array[Node] = node.find_children("*", "AnimationTree", true, false)
	if not trees.is_empty():
		var playback: Variant = (trees[0] as AnimationTree).get("parameters/playback")
		if playback is AnimationNodeStateMachinePlayback:
			out["state"] = str((playback as AnimationNodeStateMachinePlayback).get_current_node())
	for p: Variant in props:
		out[str(p)] = to_json(node.get_indexed(NodePath(str(p))))
	return out


func send_input(req: Dictionary) -> Variant:
	var pressed: bool = bool(req.get("pressed", true))
	if req.has("action"):
		var action: String = str(req["action"])
		if not InputMap.has_action(action):
			return {"error": "no input action '%s'" % action}
		if pressed:
			Input.action_press(action, float(req.get("strength", 1.0)))
		else:
			Input.action_release(action)
		return {"action": action, "pressed": pressed}
	if req.has("key"):
		var ev := InputEventKey.new()
		ev.keycode = OS.find_keycode_from_string(str(req["key"]))
		ev.physical_keycode = ev.keycode
		ev.pressed = pressed
		Input.parse_input_event(ev)
		return {"key": str(req["key"]), "pressed": pressed}
	if req.has("mouse_button"):
		var mb := InputEventMouseButton.new()
		mb.button_index = int(req["mouse_button"]) as MouseButton
		mb.pressed = pressed
		var at: Array = req.get("position", [0, 0]) as Array
		mb.position = Vector2(float(at[0]), float(at[1]))
		mb.global_position = mb.position
		Input.parse_input_event(mb)
		return {"mouse_button": int(req["mouse_button"]), "pressed": pressed}
	if req.has("mouse_motion"):
		var mm := InputEventMouseMotion.new()
		var rel: Array = req["mouse_motion"] as Array
		mm.relative = Vector2(float(rel[0]), float(rel[1]))
		Input.parse_input_event(mm)
		return {"mouse_motion": rel}
	return {"error": "input needs action, key, mouse_button or mouse_motion"}


func _ready() -> void:
	set_process_input(false)


func _input(event: InputEvent) -> void:
	_recording.append({"ms": Time.get_ticks_msec() - _record_started, "event": var_to_str(event)})


func replay(file: String) -> Variant:
	var data: Variant = JSON.parse_string(FileAccess.get_file_as_string(file))
	if not data is Array:
		return {"error": "no recording at %s" % file}
	var started: int = Time.get_ticks_msec()
	var played: int = 0
	for item: Variant in data as Array:
		var entry: Dictionary = item as Dictionary
		while Time.get_ticks_msec() - started < int(entry.get("ms", 0)):
			await get_tree().process_frame
		var ev := str_to_var(str(entry.get("event", ""))) as InputEvent
		if ev != null:
			Input.parse_input_event(ev)
			played += 1
	return {"played": played}


func screenshot(camera_path: String, file: String) -> Variant:
	if DisplayServer.get_name() == "headless":
		return {"error": "headless: start the game with a window (eyes_start windowed) for screenshots"}
	var previous: Node = get_viewport().get_camera_3d()
	var cam: Node = null
	if not camera_path.is_empty():
		cam = _node(camera_path)
		if cam is Camera3D:
			(cam as Camera3D).make_current()
		elif cam is Camera2D:
			previous = get_viewport().get_camera_2d()
			(cam as Camera2D).make_current()
		else:
			return {"error": "no Camera3D or Camera2D at %s" % camera_path}
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	if cam != null and previous is Camera3D:
		(previous as Camera3D).make_current()
	elif cam != null and previous is Camera2D:
		(previous as Camera2D).make_current()
	_shots += 1
	var path: String = file if not file.is_empty() else "user://eyes/shot_%03d.png" % _shots
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(path).get_base_dir())
	img.save_png(path)
	return {"file": ProjectSettings.globalize_path(path), "size": [img.get_width(), img.get_height()]}


## A value as JSON-friendly data (vectors become lists, objects their class and path).
static func to_json(value: Variant) -> Variant:
	match typeof(value):
		TYPE_VECTOR2, TYPE_VECTOR2I:
			return [snappedf(value.x, 0.001), snappedf(value.y, 0.001)]
		TYPE_VECTOR3, TYPE_VECTOR3I:
			return [snappedf(value.x, 0.001), snappedf(value.y, 0.001), snappedf(value.z, 0.001)]
		TYPE_COLOR:
			return [value.r, value.g, value.b, value.a]
		TYPE_OBJECT:
			if value == null:
				return null
			var obj: Object = value
			return {"class": obj.get_class(), "path": str((obj as Node).get_path()) if obj is Node else (obj as Resource).resource_path if obj is Resource else ""}
		TYPE_NIL, TYPE_BOOL, TYPE_INT, TYPE_FLOAT, TYPE_STRING:
			return value
		TYPE_STRING_NAME, TYPE_NODE_PATH:
			return str(value)
		TYPE_ARRAY:
			return (value as Array).map(func(v: Variant) -> Variant: return to_json(v))
		TYPE_DICTIONARY:
			var out: Dictionary = {}
			for k: Variant in value as Dictionary:
				out[str(k)] = to_json((value as Dictionary)[k])
			return out
	return var_to_str(value)


## JSON data back to a value of `type` (lists become vectors when the property is a vector).
static func from_json(value: Variant, type: int) -> Variant:
	if value is Array:
		var a: Array = value
		match type:
			TYPE_VECTOR2:
				return Vector2(float(a[0]), float(a[1]))
			TYPE_VECTOR3:
				return Vector3(float(a[0]), float(a[1]), float(a[2]))
			TYPE_COLOR:
				return Color(float(a[0]), float(a[1]), float(a[2]), float(a[3]) if a.size() > 3 else 1.0)
	if type == TYPE_INT and value is float:
		return int(value)
	return value

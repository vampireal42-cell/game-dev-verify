class_name GVPlay
extends RefCounted
## Shared by the play checks (monkey, determinism, bot): runs a game scene as the current scene, presses
## input actions frame by frame (as InputEventActions, so both Input.is_action_pressed and _input see
## them), logs every input in the replay format (GVReplay), and reads tracked nodes.
## Frames, not seconds: run Godot with --fixed-fps 60 (gv does) and a minute of play takes seconds.


## Starts `packed` as the tree's current scene, so a game that changes scenes (change_scene_to_file)
## replaces it instead of freeing the check. Returns the root.
static func start(tree: SceneTree, packed: PackedScene, run_seed: int) -> Node:
	seed(run_seed)
	release_all()
	var root: Node = packed.instantiate()
	tree.root.add_child(root)
	tree.current_scene = root
	return root


## Frees whatever scene the game is on now and hands the tree back to `tool`.
static func stop(tree: SceneTree, tool: Node) -> void:
	release_all()
	tree.paused = false
	var scene: Node = tree.current_scene
	if scene != null and scene != tool and is_instance_valid(scene):
		scene.queue_free()
	tree.current_scene = tool
	await tree.process_frame
	await tree.process_frame


static func release_all() -> void:
	for action: StringName in InputMap.get_actions():
		Input.action_release(action)
	Input.flush_buffered_events()


## The project's own actions: those in `wanted` if given, else every action without the built-in "ui_"
## prefix, minus those matching `skip` (a regex: quitting or pausing would end the run).
static func actions(wanted: Array, skip: String) -> PackedStringArray:
	var out: PackedStringArray = []
	var skip_re := RegEx.create_from_string(skip) if not skip.is_empty() else null
	for a: StringName in InputMap.get_actions():
		var name: String = str(a)
		if not wanted.is_empty():
			if wanted.has(name):
				out.append(name)
		elif not name.begins_with("ui_") and (skip_re == null or skip_re.search(name) == null):
			out.append(name)
	out.sort()
	return out


## The node at `path` under the current scene, or null.
static func node(tree: SceneTree, path: String) -> Node:
	var scene: Node = tree.current_scene
	if scene == null or path.is_empty():
		return null
	return scene.get_node_or_null(NodePath(path))


## global_position of a Node2D/Node3D, else null.
static func position_of(n: Node) -> Variant:
	if n is Node3D:
		return (n as Node3D).global_position
	if n is Node2D:
		return (n as Node2D).global_position
	return null


static func bad_number(v: Variant) -> bool:
	if v is float:
		return is_nan(v) or is_inf(v)
	if v is Vector2:
		return not (v as Vector2).is_finite()
	if v is Vector3:
		return not (v as Vector3).is_finite()
	return false


## Tracked values under the current scene: "Player" is a node path; "group:enemies" is every node of
## that group, keyed by place in tree order (spawned names like @Node2D@41 differ from run to run).
static func snapshot(tree: SceneTree, track: Array, props: Array) -> Dictionary:
	var out: Dictionary = {}
	var scene: Node = tree.current_scene
	if scene == null:
		return out
	for t: Variant in track:
		var spec: String = str(t)
		var nodes: Array[Node] = []
		if spec.begins_with("group:"):
			for n: Node in tree.get_nodes_in_group(spec.substr(6)):
				if scene.is_ancestor_of(n):
					nodes.append(n)
			out["%s count" % spec] = nodes.size()
		else:
			var n: Node = scene.get_node_or_null(NodePath(spec))
			if n != null:
				nodes.append(n)
		for i: int in nodes.size():
			var key: String = spec if not spec.begins_with("group:") else "%s[%d]" % [spec, i]
			for p: Variant in props:
				out["%s:%s" % [key, p]] = GVReplay.to_json(nodes[i].get(str(p)))
	return out


## Presses and releases actions and logs them; `frame` is the number of physics frames done so far.
class Driver extends RefCounted:
	var held: Dictionary = {}
	var events: Array[Dictionary] = []
	var checkpoints: Array[Dictionary] = []
	var frame: int = 0

	func send(event: InputEvent) -> void:
		Input.parse_input_event(event)
		events.append({"f": frame, "e": var_to_str(event)})

	func press(action: String) -> void:
		if held.has(action):
			return
		held[action] = true
		var e := InputEventAction.new()
		e.action = StringName(action)
		e.pressed = true
		e.strength = 1.0
		send(e)

	func release(action: String) -> void:
		if not held.has(action):
			return
		held.erase(action)
		var e := InputEventAction.new()
		e.action = StringName(action)
		e.pressed = false
		send(e)

	## Holds exactly `wanted` among `among`.
	func hold_only(wanted: Array, among: Array) -> void:
		for a: Variant in among:
			if wanted.has(a):
				press(str(a))
			else:
				release(str(a))

	func release_everything() -> void:
		for a: Variant in held.keys():
			release(str(a))

	## Flushes this frame's input and waits one physics step.
	func step(tree: SceneTree) -> void:
		Input.flush_buffered_events()
		await tree.physics_frame
		frame += 1

	## The run as a replay file (GVReplay), so `gv replay` can play it again.
	func as_replay(scene: String, run_seed: int, track: Array) -> Dictionary:
		return {"version": GVReplay.VERSION, "scene": scene, "physics_fps": Engine.physics_ticks_per_second, "frames": frame,
			"track": track, "props": ["global_position"], "every": 15, "events": events, "checkpoints": checkpoints, "seed": run_seed}

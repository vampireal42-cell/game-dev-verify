class_name GVReplay
extends RefCounted
## Input replay: a person plays once while the recorder writes down every input event and the
## physics frame it came in, plus where the tracked nodes were every few frames ("checkpoints").
## Later, after changes, the replay feeds the same events at the same physics frames and compares:
## if the player ends somewhere else, falls, or gets stuck, the change broke the route.
## Frames, not milliseconds: a physics step is the same 1/60 s on any machine, so a replay is
## repeatable even headless and under load.
##
## Replay file (JSON):
##   {"version": 1, "scene": "res://...", "physics_fps": 60, "frames": 600,
##    "track": ["Player"], "props": ["global_position"], "every": 15,
##    "events": [{"f": 12, "e": "<var_to_str(InputEvent)>"}],
##    "checkpoints": [{"f": 15, "values": {"Player:global_position": [x, y, z]}}]}

const VERSION: int = 1


## "Node/Path:property" of every tracked value.
static func keys(track: Array, props: Array) -> PackedStringArray:
	var out: PackedStringArray = []
	for n: Variant in track:
		for p: Variant in props:
			out.append("%s:%s" % [n, p])
	return out


## The value at "Node/Path:property" under root, as JSON (vectors become arrays), or null.
static func value_at(root: Node, key: String) -> Variant:
	var node: Node = root.get_node_or_null(NodePath(key.get_slice(":", 0)))
	if node == null:
		return null
	return to_json(node.get(key.get_slice(":", 1)))


static func to_json(v: Variant) -> Variant:
	if v is Vector3:
		return [snappedf(v.x, 0.0001), snappedf(v.y, 0.0001), snappedf(v.z, 0.0001)]
	if v is Vector2:
		return [snappedf(v.x, 0.0001), snappedf(v.y, 0.0001)]
	if v is float:
		return snappedf(v, 0.0001)
	return v


## How far apart two tracked values are: distance for vectors, difference for numbers, 0/1 otherwise.
static func distance(a: Variant, b: Variant) -> float:
	if a is Array and b is Array and (a as Array).size() == (b as Array).size():
		var sum: float = 0.0
		for i: int in (a as Array).size():
			sum += pow(float(a[i]) - float(b[i]), 2)
		return sqrt(sum)
	if (a is float or a is int) and (b is float or b is int):
		return absf(float(a) - float(b))
	return 0.0 if a == b else 1.0


## Records while it is in the tree. Add it as the scene tree's LAST child so it sees each input
## event before the game can mark it handled.
class Recorder extends Node:
	var root: Node
	var keys_list: PackedStringArray = []
	var every: int = 15
	var events: Array[Dictionary] = []
	var checkpoints: Array[Dictionary] = []
	var frames: int = 0

	func _ready() -> void:
		process_mode = Node.PROCESS_MODE_ALWAYS
		get_tree().physics_frame.connect(_on_physics_frame)

	signal stop_requested

	func _input(event: InputEvent) -> void:
		var key := event as InputEventKey
		if key != null and key.keycode == KEY_F12:
			if key.pressed:
				stop_requested.emit()
			return
		events.append({"f": frames, "e": var_to_str(event)})

	func _on_physics_frame() -> void:
		frames += 1
		if frames % every == 0:
			checkpoints.append(GVReplay.sample(root, keys_list, frames))

	func result(scene: String, track: Array, props: Array) -> Dictionary:
		return {"version": GVReplay.VERSION, "scene": scene, "physics_fps": Engine.physics_ticks_per_second,
			"frames": frames, "track": track, "props": props, "every": every, "events": events, "checkpoints": checkpoints}


static func sample(root: Node, wanted: PackedStringArray, frame: int) -> Dictionary:
	var values: Dictionary = {}
	for k: String in wanted:
		values[k] = value_at(root, k)
	return {"f": frame, "values": values}


## Plays `data`'s events into the running scene under `root`, one physics frame at a time, and
## samples the tracked values at the recorded checkpoint frames. Returns the new checkpoints.
static func play(root: Node, data: Dictionary, tree: SceneTree) -> Array[Dictionary]:
	var by_frame: Dictionary = {}
	for ev: Variant in data.get("events", []) as Array:
		var d: Dictionary = ev as Dictionary
		var f: int = int(d["f"])
		if not by_frame.has(f):
			by_frame[f] = []
		(by_frame[f] as Array).append(str_to_var(str(d["e"])))
	var wanted: PackedStringArray = keys(data.get("track", []) as Array, data.get("props", []) as Array)
	var every: int = maxi(1, int(data.get("every", 15)))
	var total: int = int(data.get("frames", 0))
	var out: Array[Dictionary] = []
	var frame: int = 0
	# A recording starts with nothing held; so does a replay, whatever ran before it.
	_release_all()
	while frame < total:
		# Events that came in after `frame` physics steps go in before the next one, as they did live.
		for e: Variant in by_frame.get(frame, []) as Array:
			if e is InputEvent:
				Input.parse_input_event(e as InputEvent)
		Input.flush_buffered_events()
		await tree.physics_frame
		frame += 1
		if frame % every == 0:
			out.append(sample(root, wanted, frame))
	_release_all()
	return out


static func _release_all() -> void:
	for action: StringName in InputMap.get_actions():
		Input.action_release(action)
	Input.flush_buffered_events()


## Compares a replay's checkpoints with the recording's. Returns findings as dictionaries:
## {"check": "replay_diverged" | "replay_stuck" | "replay_missing", "frame": int, "key": String, "text": String}.
static func compare(recorded: Array, now: Array, tolerance: float, stuck_frames: int, fps: int) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var diverged: Dictionary = {}
	var still: Dictionary = {}
	for i: int in mini(recorded.size(), now.size()):
		var r: Dictionary = (recorded[i] as Dictionary)["values"]
		var n: Dictionary = (now[i] as Dictionary)["values"]
		var f: int = int((recorded[i] as Dictionary)["f"])
		for k: Variant in r:
			var key: String = str(k)
			if n.get(key) == null and r[key] != null:
				if not diverged.has(key):
					diverged[key] = true
					out.append({"check": "replay_missing", "frame": f, "key": key, "text": "%s is gone at %.2f s (it was there when recorded)" % [key, f / float(fps)]})
				continue
			var off: float = distance(r[key], n.get(key))
			if off > tolerance and not diverged.has(key):
				diverged[key] = true
				out.append({"check": "replay_diverged", "frame": f, "key": key,
					"text": "%s left the recorded route at %.2f s: %s, was %s (%.2f off)" % [key, f / float(fps), n.get(key), r[key], off]})
			# Stuck: the recording moved on between checkpoints, the replay didn't.
			if i > 0:
				var moved_then: float = distance(r[key], ((recorded[i - 1] as Dictionary)["values"] as Dictionary).get(key))
				var moved_now: float = distance(n.get(key), ((now[i - 1] as Dictionary)["values"] as Dictionary).get(key))
				var run: int = int(still.get(key, 0))
				run = run + (f - int((recorded[i - 1] as Dictionary)["f"])) if moved_then > tolerance * 0.2 and moved_now < tolerance * 0.05 else 0
				still[key] = run
				if run >= stuck_frames and not out.any(func(o: Dictionary) -> bool: return o["check"] == "replay_stuck" and o["key"] == key):
					out.append({"check": "replay_stuck", "frame": f, "key": key, "text": "%s is stuck at %s from %.2f s while the recording kept moving" % [key, n.get(key), (f - run) / float(fps)]})
	if now.size() < recorded.size():
		out.append({"check": "replay_missing", "frame": -1, "key": "", "text": "the replay stopped after %d of %d checkpoints" % [now.size(), recorded.size()]})
	return out

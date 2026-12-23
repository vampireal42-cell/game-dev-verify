extends Node
## Plays a gameplay, travel or ai config and writes down what it saw. It judges nothing: gv checks the config before
## (core/play_rules.py) and judges the file this writes. Run by gv with --fixed-fps 60, so a frame is 1/60 s of game:
##   observe.tscn -- --check gameplay|travel|ai --plan PLAN.json --obs OUT.json
## A key is "Node:property": a path under the scene ("Player:health", "Guard/Brain:state"), an absolute path for an
## autoload ("/root/Game:gold"), or "group:guards:hp" for the first node of a group. A key without ":" comes from the
## adapter's state(). "call" is "Node:method".
##
## The adapter ("adapter": "res://verify/my_adapter.gd") is optional: a script extending GVPlayAdapter, new for each run.

var collector := GVErrorCollector.new()
var plan: Dictionary = {}
var adapter: GVPlayAdapter = null


func _ready() -> void:
	_main.call_deferred()


func _main() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var errors: PackedStringArray = []
	plan = GVConfig.load_json(GVConfig.arg(args, "--plan"), errors)
	if not errors.is_empty():
		for e: String in errors:
			printerr("  ", e)
		get_tree().quit(2)
		return
	OS.add_logger(collector)
	# The game may change scenes: this node must not be the current scene, or it would go with it.
	get_tree().current_scene = null
	var seen: Dictionary = {}
	if GVConfig.arg(args, "--check") == "travel":
		seen = await _travel()
	else:
		var runs: Array[Dictionary] = []
		for spec_v: Variant in plan.get("runs", []) as Array:
			var spec: Dictionary = spec_v as Dictionary
			var got: Dictionary = {}
			if GVConfig.arg(args, "--check") == "gameplay":
				got = await _gameplay(spec)
			else:
				got = await _ai(spec)
			got["engine_errors"] = collector.take()
			runs.append(got)
		seen = {"runs": runs}
	OS.remove_logger(collector)
	var ok: bool = GVReport.write_json(GVConfig.arg(args, "--obs"), seen)
	get_tree().quit(0 if ok else 2)


# ------------------------------------------------------------------ gameplay

func _gameplay(spec: Dictionary) -> Dictionary:
	var out: Dictionary = {"steps": [], "error": "", "frame": 0}
	out["error"] = await _open(spec)
	if out["error"] != "":
		return out
	var driver := GVPlay.Driver.new()
	var limit: int = int(float(spec.get("timeout_seconds", 60)) * 60.0)
	for step_v: Variant in spec["steps"] as Array:
		var step: Dictionary = step_v as Dictionary
		var keys: Array = []
		var deltas: Array = []
		for want: Variant in step["expect"] as Array:
			keys.append((want as Dictionary)["key"])
			if (want as Dictionary).get("op", "==") == "delta":
				deltas.append((want as Dictionary)["key"])
		var before: Dictionary = _read_all(deltas)
		var wait: int = int(step.get("wait_frames", 1))
		var problem: String = ""
		if step.has("input"):
			problem = await _press(driver, step, limit)
		elif step.has("call"):
			problem = await _call_key(str(step["call"]))
		else:
			problem = await _adapter_step(str(step["do"]), step.get("args", {}) as Dictionary)
		if problem.is_empty():
			for i: int in wait:
				await driver.step(get_tree())
			if get_tree().current_scene == null:
				problem = "the game has no scene any more"
		out["frame"] = driver.frame
		if not problem.is_empty() or driver.frame > limit:
			out["error"] = problem
			break
		(out["steps"] as Array).append({"frame": driver.frame, "before": before, "after": _read_all(keys)})
	driver.release_everything()
	await _close()
	return out


## Holds an input action for hold_frames, then lets go.
func _press(driver: GVPlay.Driver, step: Dictionary, limit: int) -> String:
	var action: String = str(step["input"])
	if not InputMap.has_action(action):
		return "the project has no input action '%s'" % action
	var strength: Variant = step.get("value", 1.0)
	if strength is Array:
		return "input '%s': a Godot action takes one number, not a vector (press left/right/up/down actions instead)" % action
	var press := InputEventAction.new()
	press.action = StringName(action)
	press.pressed = true
	press.strength = float(strength)
	driver.send(press)
	for i: int in mini(int(step.get("hold_frames", 1)), limit):
		await driver.step(get_tree())
	var release := InputEventAction.new()
	release.action = StringName(action)
	release.pressed = false
	driver.send(release)
	return ""


# ------------------------------------------------------------------ travel

func _travel() -> Dictionary:
	var out: Dictionary = {"initial": {}, "changed": {}, "steps": [], "error": ""}
	out["error"] = await _open(plan)
	var change: Dictionary = plan.get("change", {}) as Dictionary
	if out["error"] == "":
		out["initial"] = _read_all(change.keys())
		for key: Variant in change:
			var problem: String = write(str(key), change[key])
			if not problem.is_empty():
				out["error"] = problem
		out["changed"] = _read_all(change.keys())
	if out["error"] == "":
		for step_v: Variant in plan["steps"] as Array:
			var got: Dictionary = await _depart(step_v as Dictionary)
			if got.has("error"):
				out["error"] = got["error"]
				break
			(out["steps"] as Array).append(got)
	await _close()
	out["engine_errors"] = collector.take()
	return out


func _depart(step: Dictionary) -> Dictionary:
	var out: Dictionary = {"from": _scene_path(), "trace": []}
	var problem: String = ""
	if step.has("call"):
		problem = await _call_key(str(step["call"]))
	else:
		var code: Error = get_tree().change_scene_to_file(str(step["to"]))
		if code != OK:
			problem = "can't change to %s: %s" % [step["to"], error_string(code)]
	if not problem.is_empty():
		return {"error": problem}
	var keys: Array = (step.get("expect", {}) as Dictionary).keys() + (step.get("preserve", []) as Array)
	var trace: Array = []
	var last: Dictionary = {}
	var still: int = 0
	var frames: int = int(step.get("frames", 300))
	var arrived: bool = false
	for frame: int in range(1, frames + 1):
		await get_tree().physics_frame
		var now: Dictionary = {"scene": _scene_path(), "player": _player(), "values": _read_all(keys)}
		# A pawn that stands still is the same moment: note only what changed, and the end.
		still = still + 1 if now == last else 0
		if now != last or frame == frames:
			var row: Dictionary = now.duplicate()
			row["frame"] = frame
			trace.append(row)
		last = now
		arrived = arrived or now["scene"] == step["to"]
		# Long after arriving nothing changes any more: no need to sit out every frame.
		if arrived and still >= maxi(60, int(step.get("stable_frames", 5))):
			var end: Dictionary = now.duplicate()
			end["frame"] = frame
			trace.append(end)
			break
	out["trace"] = trace
	return out


func _scene_path() -> String:
	var scene: Node = get_tree().current_scene
	return scene.scene_file_path if scene != null else ""


## The player's kind: its own scene file, else its script, else its class. null without one.
func _player() -> Variant:
	if not plan.has("player"):
		return null
	var n: Node = find(str(plan["player"]))
	if n == null:
		return null
	var script := n.get_script() as Script
	return {"type": n.scene_file_path if not n.scene_file_path.is_empty() else script.resource_path if script != null else n.get_class()}


# ------------------------------------------------------------------ ai

func _ai(spec: Dictionary) -> Dictionary:
	var out: Dictionary = {"trace": [], "error": ""}
	out["error"] = await _open(spec)
	if out["error"] != "":
		return out
	var tree: SceneTree = get_tree()
	if adapter != null:
		await adapter.setup(tree.current_scene, spec.get("args", {}) as Dictionary)
	var enemy: Node = find(str(spec["enemy"]))
	var target: Node = find(str(spec["target"]))
	if GVPlay.position_of(enemy) == null or GVPlay.position_of(target) == null or enemy == target:
		out["error"] = "expected two different Node2D or Node3D nodes: enemy %s, target %s" % [spec["enemy"], spec["target"]]
		await _close()
		return out
	# In 2D, "pixels_per_metre" turns distances into metres.
	var scale: float = 1.0 / maxf(0.001, float(spec.get("pixels_per_metre", 1.0)))
	if (spec["checks"] as Dictionary).has("pathfinding"):
		# A map is empty until the server has read its regions, a few frames in. The game waits meanwhile.
		tree.paused = true
		for i: int in 30:
			out["path"] = _path(enemy, target, scale)
			if int((out["path"] as Dictionary)["points"]) > 0:
				break
			await tree.physics_frame
		tree.paused = false
	# Frame 0 is the moment before the game runs: damage and distance are counted from it.
	(out["trace"] as Array).append(_moment(0, enemy, target, scale, spec))
	for frame: int in int(spec["frames"]):
		if adapter != null:
			adapter.tick(tree.current_scene, frame)
		await tree.physics_frame
		if not is_instance_valid(enemy) or not is_instance_valid(target):
			out["error"] = "the %s was freed at frame %d" % ["enemy" if not is_instance_valid(enemy) else "target", frame]
			break
		(out["trace"] as Array).append(_moment(frame + 1, enemy, target, scale, spec))
	await _close()
	return out


func _moment(frame: int, enemy: Node, target: Node, scale: float, spec: Dictionary) -> Dictionary:
	return {"frame": frame, "enemy": _metres(enemy, scale), "target": _metres(target, scale),
		"values": _read_all(spec.get("keys", []) as Array)}


static func _metres(n: Node, scale: float) -> Array:
	var p: Variant = GVPlay.position_of(n)
	if p is Vector2:
		return [(p as Vector2).x * scale, (p as Vector2).y * scale]
	return [(p as Vector3).x * scale, (p as Vector3).y * scale, (p as Vector3).z * scale]


## The path the navigation server gives from the enemy to its target, on the enemy's own map and layers when it has a
## NavigationAgent.
func _path(enemy: Node, target: Node, scale: float) -> Dictionary:
	var layers: int = 1
	for child: Node in enemy.find_children("*", "", true, false):
		if child is NavigationAgent3D or child is NavigationAgent2D:
			layers = int(child.get("navigation_layers"))
	if enemy is Node3D:
		var map: RID = (enemy as Node3D).get_world_3d().navigation_map
		var agents: Array[Node] = enemy.find_children("*", "NavigationAgent3D", true, false)
		if not agents.is_empty():
			map = (agents[0] as NavigationAgent3D).get_navigation_map()
		var goal: Vector3 = (target as Node3D).global_position
		var points: PackedVector3Array = NavigationServer3D.map_get_path(map, (enemy as Node3D).global_position, goal, true, layers)
		if points.is_empty():
			return {"points": 0}
		# The goal as the navigation mesh sees it: a target's origin is often a metre above its floor.
		var end: Vector3 = points[points.size() - 1]
		var gap: float = Vector2(end.x - goal.x, end.z - goal.z).length()
		return {"points": points.size(), "gap_m": (gap if absf(end.y - goal.y) < 2.0 else end.distance_to(goal)) * scale}
	var map2: RID = (enemy as Node2D).get_world_2d().navigation_map
	var goal2: Vector2 = (target as Node2D).global_position
	var points2: PackedVector2Array = NavigationServer2D.map_get_path(map2, (enemy as Node2D).global_position, goal2, true, layers)
	return {"points": points2.size(), "gap_m": points2[points2.size() - 1].distance_to(goal2) * scale if not points2.is_empty() else 0.0}


# ------------------------------------------------------------------ shared

## Opens the run's scene fresh, with a fresh adapter. Returns a problem, or "".
func _open(spec: Dictionary) -> String:
	adapter = null
	var path: String = str(spec.get("adapter", ""))
	if not path.is_empty():
		var script := load(path) as GDScript if ResourceLoader.exists(path) else null
		if script == null or not script.can_instantiate():
			return "can't load the adapter %s" % path
		adapter = script.new() as GVPlayAdapter
		if adapter == null:
			return "the adapter %s doesn't extend GVPlayAdapter" % path
	var packed := load(str(spec["scene"])) as PackedScene if ResourceLoader.exists(str(spec["scene"])) else null
	if packed == null:
		return "can't load %s" % spec["scene"]
	GVPlay.start(get_tree(), packed, int(spec.get("seed", 1)))
	for i: int in int(spec.get("warmup_frames", 5)):
		await get_tree().physics_frame
	return "" if get_tree().current_scene != null else "%s closed itself while starting" % spec["scene"]


func _close() -> void:
	GVPlay.release_all()
	get_tree().paused = false
	var scene: Node = get_tree().current_scene
	if scene != null:
		scene.queue_free()
	get_tree().current_scene = null
	adapter = null
	await get_tree().process_frame
	await get_tree().process_frame


func _adapter_step(action: String, args: Dictionary) -> String:
	if adapter == null:
		return "no adapter for '%s'" % action
	var problem: Variant = await adapter.step(get_tree().current_scene, action, args)
	return str(problem) if problem is String else ""


## A node by path under the scene, absolute path, or "group:NAME" (the first in the scene).
func find(path: String) -> Node:
	return GVPlayAdapter.find_in(get_tree(), path)


## Each key's value. A key that names nothing is left out, which isn't the same as one that holds null.
func _read_all(keys: Array) -> Dictionary:
	var out: Dictionary = {}
	var state: Variant = null
	for key_v: Variant in keys:
		var key: String = str(key_v)
		if key.contains(":"):
			if GVPlayAdapter.has_in(get_tree(), key):
				out[key] = GVPlayAdapter.read_in(get_tree(), key)
		elif adapter != null and get_tree().current_scene != null:
			if state == null:
				state = GVPlayAdapter.plain(adapter.state(get_tree().current_scene))
			var at: Variant = state
			var known: bool = true
			for part: String in key.split(".", false):
				known = known and at is Dictionary and (at as Dictionary).has(part)
				at = (at as Dictionary)[part] if known else null
			if known:
				out[key] = at
	return out


## Sets "Node:property", turned into the property's own type. Returns a problem, or "".
func write(key: String, value: Variant) -> String:
	var cut: int = key.rfind(":")
	var n: Node = find(key.substr(0, cut))
	var prop: String = key.substr(cut + 1)
	if n == null:
		return "no node %s" % key.substr(0, cut)
	if not prop in n:
		return "%s has no property %s" % [n.name, prop]
	var now: Variant = n.get(prop)
	var a: Array = value as Array if value is Array else []
	if now is Vector3 and a.size() == 3:
		value = Vector3(a[0], a[1], a[2])
	elif now is Vector2 and a.size() == 2:
		value = Vector2(a[0], a[1])
	elif now is int and value is float:
		value = int(value)
	n.set(prop, value)
	return ""


func _call_key(key: String) -> String:
	var cut: int = key.rfind(":")
	var n: Node = find(key.substr(0, cut))
	var method: String = key.substr(cut + 1)
	if n == null:
		return "no node %s" % key.substr(0, cut)
	if not n.has_method(method):
		return "%s has no method %s()" % [n.name, method]
	await n.call(method)
	return ""

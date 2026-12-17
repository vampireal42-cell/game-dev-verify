class_name GVPerf
extends RefCounted
## Frame-cost probes for a running scene: how long frames take, what switching one thing off saves,
## which scripts cost the most per frame, where the hitches are, and whether memory or object counts
## grow. Works headless (CPU only: process, physics and scripts; draw numbers need a window).
##
## While measuring, the engine's sleep between frames is switched off, then put back: low-processor
## mode, and the sleep a window that can't draw (headless) always takes (about 6.9 ms, which would
## hide any cost smaller than that), and any frame cap.
##
## Numbers are noisy, so a saving is measured in rounds (on, off, on, off, ...) and the median of each
## side is compared. Run under `--fixed-fps 60` (bin/gv.sh perf does) so every frame steps physics once.
##
## Config (JSON object):
##   "scene": "res://level.tscn"
##   "settle": 30, "frames": 90, "rounds": 3          frames to wait, frames per measure, rounds per saving
##   "budget_ms": 8.0                                  average frame (CPU) above this fails
##   "hitch_ms": 33.0, "max_hitches": 0                a frame above hitch_ms is a hitch
##   "toggles": [{"name": "shadows", "class": "Light3D", "property": "shadow_enabled", "value": false},
##               {"name": "crowd", "group": "crowd"},
##               {"name": "particles", "class": "GPUParticles3D"}]
##              matched by "group", "class" (engine or class_name) and optionally "match" (node name glob);
##              a toggle with "property" sets it on every match; without, it pauses and hides them
##   "per_script": {"top": 10, "min_nodes": 1}        time pausing every node of each per-frame script
##   "tour": {"markers": "Tour_", "speed": 4.0, "eye": 1.7}   a camera walks the markers in name order
##   "growth": {"seconds": 0, "warn_share": 0.2}       objects/nodes/memory at start vs end (0 = skip)

var host: Node


func _init(host_node: Node) -> void:
	host = host_node


## Waits `frames` frames and returns {"avg_ms", "p95_ms", "max_ms", "process_ms", "physics_ms", "frames"}.
## avg/p95/max are wall time between frames; process/physics are the engine's own averages.
func measure(frames: int) -> Dictionary:
	var tree: SceneTree = host.get_tree()
	var pacing: Array = unpace()
	await tree.process_frame
	var times: Array[float] = []
	var process: float = 0.0
	var physics: float = 0.0
	var last: int = Time.get_ticks_usec()
	for i: int in frames:
		await tree.process_frame
		var now: int = Time.get_ticks_usec()
		times.append((now - last) / 1000.0)
		last = now
		process += Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0
		physics += Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0
	repace(pacing)
	return summary(times, process / frames, physics / frames)


## Switches off what makes the engine wait between frames; returns the old settings for repace().
static func unpace() -> Array:
	var old: Array = [OS.low_processor_usage_mode, Engine.max_fps, OS.low_processor_usage_mode_sleep_usec]
	OS.low_processor_usage_mode = false
	Engine.max_fps = 0
	OS.low_processor_usage_mode_sleep_usec = 0
	return old


static func repace(old: Array) -> void:
	OS.low_processor_usage_mode = bool(old[0])
	Engine.max_fps = int(old[1])
	OS.low_processor_usage_mode_sleep_usec = int(old[2])


static func summary(times: Array[float], process_ms: float, physics_ms: float) -> Dictionary:
	if times.is_empty():
		return {"avg_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0, "process_ms": 0.0, "physics_ms": 0.0, "frames": 0}
	var total: float = 0.0
	for t: float in times:
		total += t
	var sorted: Array[float] = times.duplicate()
	sorted.sort()
	return {"avg_ms": snappedf(total / times.size(), 0.001), "p95_ms": snappedf(sorted[mini(int(sorted.size() * 0.95), sorted.size() - 1)], 0.001),
		"max_ms": snappedf(sorted[sorted.size() - 1], 0.001), "process_ms": snappedf(process_ms, 0.001),
		"physics_ms": snappedf(physics_ms, 0.001), "frames": times.size()}


static func median(values: Array[float]) -> float:
	if values.is_empty():
		return 0.0
	var sorted: Array[float] = values.duplicate()
	sorted.sort()
	var mid: int = sorted.size() / 2
	return sorted[mid] if sorted.size() % 2 == 1 else (sorted[mid - 1] + sorted[mid]) * 0.5


## What switching something off saves: `off` and `on` are callables that switch it. Measures in
## alternating rounds and compares medians of the average frame. Leaves it on.
## Returns {"on_ms", "off_ms", "saved_ms"}.
func saving(off: Callable, on: Callable, frames: int, rounds: int) -> Dictionary:
	var with_it: Array[float] = []
	var without: Array[float] = []
	for r: int in rounds:
		with_it.append(float((await measure(frames))["avg_ms"]))
		off.call()
		without.append(float((await measure(frames))["avg_ms"]))
		on.call()
	var on_ms: float = median(with_it)
	var off_ms: float = median(without)
	return {"on_ms": snappedf(on_ms, 0.001), "off_ms": snappedf(off_ms, 0.001), "saved_ms": snappedf(on_ms - off_ms, 0.001)}


# ------------------------------------------------------------------ toggles

## The nodes a toggle spec matches under `root`: by "group" and/or "class", narrowed by "match" (a
## node name glob). A spec with neither group nor class matches nothing.
static func toggle_nodes(root: Node, spec: Dictionary) -> Array[Node]:
	var out: Array[Node] = []
	var group: String = str(spec.get("group", ""))
	var cls: String = str(spec.get("class", ""))
	var pattern: String = str(spec.get("match", ""))
	for node: Node in [root] + root.find_children("*", "", true, false):
		if not group.is_empty() and not node.is_in_group(group):
			continue
		if not cls.is_empty() and not node.is_class(cls) and not _script_class_is(node, cls):
			continue
		if group.is_empty() and cls.is_empty():
			continue
		if not pattern.is_empty() and not String(node.name).match(pattern):
			continue
		out.append(node)
	return out


static func _script_class_is(node: Node, cls: String) -> bool:
	var script := node.get_script() as Script
	return script != null and script.get_global_name() == cls


## Callables [off, on] for a toggle: set a property (and put the old values back), or pause and hide.
static func toggle_callables(nodes: Array[Node], spec: Dictionary) -> Array[Callable]:
	var saved: Dictionary[Node, Variant] = {}
	if spec.has("property"):
		var property: String = str(spec["property"])
		var value: Variant = spec.get("value")
		var off := func() -> void:
			for node: Node in nodes:
				if is_instance_valid(node):
					saved[node] = node.get(property)
					node.set(property, value)
		var on := func() -> void:
			for node: Node in saved:
				if is_instance_valid(node):
					node.set(property, saved[node])
			saved.clear()
		return [off, on]
	var off_pause := func() -> void:
		for node: Node in nodes:
			if is_instance_valid(node):
				saved[node] = [node.process_mode, (node as Node3D).visible if node is Node3D else true]
				node.process_mode = Node.PROCESS_MODE_DISABLED
				if node is Node3D:
					(node as Node3D).visible = false
	var on_pause := func() -> void:
		for node: Node in saved:
			if is_instance_valid(node):
				var old: Array = saved[node]
				node.process_mode = old[0] as Node.ProcessMode
				if node is Node3D:
					(node as Node3D).visible = bool(old[1])
		saved.clear()
	return [off_pause, on_pause]


## Nodes under `root` whose script runs every frame (_process or _physics_process), by script path.
static func per_frame_scripts(root: Node) -> Dictionary[String, Array]:
	var out: Dictionary[String, Array] = {}
	for node: Node in [root] + root.find_children("*", "", true, false):
		var script := node.get_script() as Script
		if script == null or script.resource_path.is_empty():
			continue
		var runs: bool = (node.has_method("_process") and node.is_processing()) or (node.has_method("_physics_process") and node.is_physics_processing())
		if not runs:
			continue
		if not out.has(script.resource_path):
			out[script.resource_path] = []
		out[script.resource_path].append(node)
	return out


# ------------------------------------------------------------------ tour and growth

## Moves a camera along `points` at `speed` m/s, one frame at a time, and returns every frame slower
## than hitch_ms: [{"ms", "at": [x, y, z]}], plus the whole walk's summary under "summary".
func tour(points: PackedVector3Array, speed: float, hitch_ms: float) -> Dictionary:
	var tree: SceneTree = host.get_tree()
	var camera := Camera3D.new()
	camera.name = "GVPerfCamera"
	host.add_child(camera)
	camera.make_current()
	var hitches: Array[Dictionary] = []
	var times: Array[float] = []
	var pacing: Array = unpace()
	if points.size() >= 1:
		camera.global_position = points[0]
	await tree.process_frame
	var last: int = Time.get_ticks_usec()
	for i: int in range(1, points.size()):
		var from: Vector3 = points[i - 1]
		var to: Vector3 = points[i]
		var steps: int = maxi(ceili(from.distance_to(to) / speed * 60.0), 1)
		for k: int in steps:
			var at: Vector3 = from.lerp(to, float(k + 1) / steps)
			camera.global_position = at
			if at.distance_to(to) > 0.01:
				camera.look_at(to)
			await tree.process_frame
			var now: int = Time.get_ticks_usec()
			var ms: float = (now - last) / 1000.0
			last = now
			times.append(ms)
			if ms > hitch_ms:
				hitches.append({"ms": snappedf(ms, 0.1), "at": [snappedf(at.x, 0.1), snappedf(at.y, 0.1), snappedf(at.z, 0.1)]})
	camera.queue_free()
	repace(pacing)
	return {"hitches": hitches, "summary": summary(times, 0.0, 0.0)}


static func counts() -> Dictionary:
	return {"objects": int(Performance.get_monitor(Performance.OBJECT_COUNT)), "nodes": int(Performance.get_monitor(Performance.OBJECT_NODE_COUNT)),
		"resources": int(Performance.get_monitor(Performance.OBJECT_RESOURCE_COUNT)),
		"memory_mb": snappedf(Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0, 0.1)}


## How many other Godot processes are running (they skew timings). -1 if it can't tell.
static func other_godot_processes() -> int:
	var output: Array = []
	var code: int = -1
	if OS.get_name() == "Windows":
		code = OS.execute("tasklist", ["/FO", "CSV", "/NH"], output)
	else:
		code = OS.execute("ps", ["-A", "-o", "comm="], output)
	if code != 0 or output.is_empty():
		return -1
	# The Windows console build is a small wrapper that starts the real Godot process: count each run
	# once by leaving the wrappers out.
	var count: int = 0
	for line: String in str(output[0]).split("\n", false):
		var lowered: String = line.to_lower()
		if lowered.contains("godot") and not lowered.contains("console"):
			count += 1
	return maxi(count - 1, 0)  # minus this one

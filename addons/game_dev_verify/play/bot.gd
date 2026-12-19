extends GVTool
## Bot playtest: a simple bot plays the scene with the game's own controls (the same input actions a
## player presses, through the real movement code and physics) and heads for each goal in turn. It says
## which goals it reached and how fast, and where it got stuck. The level audits measure reach on paper
## (navmesh, jump arcs); this is the controller and the level together.
## It steers by the navigation mesh when the scene has one (topdown and 3d), else straight at the goal;
## in platformer mode it jumps at walls, ledges and gaps. A bot that gets stuck hasn't proven a goal
## can't be reached: a person may still find the way. Its route is saved as a replay file either way.
##   gv.sh bot CONFIG [--only NAME]
## Config (verify/bot.json):
##   {"runs": [{"name": "level1", "scene": "res://levels/level1.tscn", "player": "Player",
##              "mode": "platformer" | "topdown" | "3d",
##              "goals": ["Markers/Goal_A", "Markers/Goal_B"] (node paths, in order),
##              "actions": {"left": "move_left", "right": "move_right", "up": "move_up", "down": "move_down",
##                          "jump": "jump"} (3d: up is forward, down is back),
##              "camera_relative": false (3d: the controls move relative to the active camera),
##              "reach": 24 (px in 2D, m in 3D: this close counts as reached; default 24 px / 0.75 m),
##              "seconds_per_goal": 20, "stuck_seconds": 3, "seed": 1,
##              "effects": {"Coin": [{"node": "Player", "property": "coins"}],
##                          "Goal_Door": [{"node": "Door", "property": "position:y", "equals": 3.0}]},
##              "effect_seconds": 1.0,
##              "hazards": ["Hazards", "group:enemies"] (platformer: what the bot jumps over as if it were a gap:
##                         node paths from the scene root, every collision shape under them, or a group),
##              "movers": ["Movers"] (platformer: moving platforms that close gaps: at a gap with one nearby the bot
##                        waits until it closes the gap, walks on, rides it and walks off at the far side)}]}
## Effects: what reaching a goal should change, not only that the bot got there. Each watched property is read
## when the bot sets off for the goal and again effect_seconds after it arrives: unchanged (or not "equals")
## is bot_no_effect, FAIL.


func tool_name() -> String:
	return "bot"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var count: int = 0
	var only: String = GVConfig.arg(args, "--only")
	for spec_v: Variant in config.get("runs", []) as Array:
		var spec: Dictionary = spec_v as Dictionary
		var scene: String = str(spec.get("scene", ""))
		var name: String = str(spec.get("name", scene.get_file().get_basename()))
		if not only.is_empty() and name != only:
			continue
		var packed: PackedScene = load(scene) as PackedScene if ResourceLoader.exists(scene) else null
		if packed == null:
			findings.append(GVFinding.new("bot_scene", GVFinding.FAIL, "", "%s: can't load %s" % [name, scene]))
			continue
		var missing: PackedStringArray = []
		for a: Variant in (spec.get("actions", {}) as Dictionary).values():
			if not InputMap.has_action(StringName(str(a))):
				missing.append(str(a))
		if not missing.is_empty():
			findings.append(GVFinding.new("bot_actions", GVFinding.FAIL, "", "%s: the input map has no action %s" % [name, ", ".join(missing)]))
			continue
		count += 1
		var r: Dictionary = await _run(packed, spec, name)
		for f: GVFinding in r["findings"] as Array[GVFinding]:
			findings.append(f)
		lines.append("%-16s %s" % [name, r["summary"]])
		data[name] = {"goals": r["goals"], "replay": r["replay"]}
	return {"count": count, "findings": findings, "lines": lines, "data": data,
		"looked_at": "Looked at %d bot run(s)." % count}


func _run(packed: PackedScene, spec: Dictionary, name: String) -> Dictionary:
	var tree: SceneTree = get_tree()
	var fps: int = Engine.physics_ticks_per_second
	var mode: String = str(spec.get("mode", "platformer"))
	var acts: Dictionary = spec.get("actions", {}) as Dictionary
	var among: Array = acts.values()
	var player_path: String = str(spec.get("player", "Player"))
	var reach: float = float(spec.get("reach", 0.75 if mode == "3d" else 24.0))
	var per_goal: int = roundi(float(spec.get("seconds_per_goal", 20)) * fps)
	var stuck_limit: int = roundi(float(spec.get("stuck_seconds", 3)) * fps)
	var run_seed: int = int(spec.get("seed", 1))
	_camera_relative = bool(spec.get("camera_relative", false))
	_hazard_specs = spec.get("hazards", []) as Array
	_mover_specs = spec.get("movers", []) as Array
	var waited: int = 0
	var collector := GVErrorCollector.new()
	OS.add_logger(collector)
	GVPlay.start(tree, packed, run_seed)
	var drv := GVPlay.Driver.new()
	await drv.step(tree)  # let navigation maps sync
	await drv.step(tree)
	var problems: Array[GVFinding] = []
	var goals_out: Array[Dictionary] = []
	var parts: PackedStringArray = []
	for goal_v: Variant in spec.get("goals", []) as Array:
		var goal_path: String = str(goal_v)
		var goal: Node = GVPlay.node(tree, goal_path)
		var player: Node = GVPlay.node(tree, player_path)
		if goal == null or player == null or GVPlay.position_of(player) == null:
			problems.append(GVFinding.new("bot_missing", GVFinding.FAIL, "", "%s: no %s in the scene" % [name, player_path if player == null else goal_path]))
			break
		var started: int = drv.frame
		var best: float = INF
		var best_frame: int = drv.frame
		var reached: bool = false
		var collected: bool = false
		var escape: int = 0  # frames left of an escape move
		var escape_dir: int = 1
		var jump_left: int = 0
		var history: Array[Variant] = []
		var path: PackedVector3Array = _nav_path(player, goal, mode)
		var waypoint: int = 0
		var watches: Array = (spec.get("effects", {}) as Dictionary).get(goal_path, []) as Array
		var before: Array = []
		for w: Variant in watches:
			before.append(_watch(tree, w as Dictionary))
		while drv.frame - started < per_goal:
			player = GVPlay.node(tree, player_path)
			if player == null:
				break
			if not is_instance_valid(goal) or not goal.is_inside_tree():
				# The goal went away: picked up (a coin, a key) the moment the player touched it.
				reached = true
				collected = true
				break
			var pos: Variant = GVPlay.position_of(player)
			var target: Variant = GVPlay.position_of(goal)
			var dist: float = _flat_distance(pos, target, mode)
			if dist <= reach:
				reached = true
				break
			if dist < best - reach * 0.25:
				best = dist
				best_frame = drv.frame
			if drv.frame - best_frame >= stuck_limit:
				break
			history.append(pos)
			if history.size() > 12:
				history.pop_front()
			# The next waypoint of the navigation path, if there is one.
			while waypoint < path.size() and _flat_distance(pos, _from3(path[waypoint], pos), mode) < reach * 0.75:
				waypoint += 1
			var aim: Variant = _from3(path[waypoint], pos) if waypoint < path.size() else target
			var moved: float = _flat_distance(history[0], pos, mode) if history.size() >= 12 else INF
			var blocked: bool = moved < reach * 0.1
			# No progress for half the stuck time: back off and try again (and jump, in a platformer).
			if escape == 0 and drv.frame - best_frame >= stuck_limit / 2 and (drv.frame - best_frame) % (stuck_limit / 2) == 0:
				escape = roundi(0.4 * fps)
				escape_dir = -escape_dir
			var want: Array = _steer(mode, acts, pos, aim, player, escape > 0, escape_dir, reach)
			if mode != "topdown" and acts.has("jump"):
				var on_floor: bool = player.call("is_on_floor") if player.has_method("is_on_floor") else true
				if jump_left > 0:
					jump_left -= 1
					want.append(str(acts["jump"]))
				elif on_floor and mode == "platformer" and waited < 15 * fps and _gap_ahead(player, pos, aim, reach) \
						and _mover_near(player, pos, aim, reach):
					# A gap a moving platform crosses: wait at the edge until it closes the gap, walk on, ride it,
					# and walk off when it reaches the far side. A wait isn't being stuck.
					waited += 1
					best_frame = drv.frame
					history.clear()  # standing still on purpose: not blocked when the way opens
					want = want.filter(func(a: Variant) -> bool: return str(a) != str(acts.get("left", "")) and str(a) != str(acts.get("right", "")))
				elif on_floor and (blocked or _wants_up(mode, pos, aim, reach) or (mode == "platformer" and _gap_ahead(player, pos, aim, reach))):
					jump_left = roundi(0.3 * fps)
					waited = 0
					want.append(str(acts["jump"]))
			escape = maxi(0, escape - 1)
			drv.hold_only(want, among)
			await drv.step(tree)
			if drv.frame % 15 == 0:
				drv.checkpoints.append(GVReplay.sample(tree.current_scene, GVReplay.keys([player_path], ["global_position"]), drv.frame))
		drv.release_everything()
		var seconds: float = (drv.frame - started) / float(fps)
		var at: Variant = GVPlay.position_of(player) if player != null else null
		goals_out.append({"goal": goal_path, "reached": reached, "collected": collected, "seconds": snappedf(seconds, 0.01), "closest": snappedf(best, 0.01)})
		if reached:
			parts.append("%s %.1f s%s" % [goal_path.get_file(), seconds, " (gone when touched: picked up, or the level moved on)" if collected else ""])
			if not watches.is_empty():
				for _k: int in roundi(float(spec.get("effect_seconds", 1.0)) * fps):
					await drv.step(tree)
				for i: int in watches.size():
					var w: Dictionary = watches[i] as Dictionary
					var after: Variant = _watch(tree, w)
					var label: String = "%s.%s" % [w.get("node", ""), w.get("property", "")]
					if w.has("equals"):
						if not _same(after, w["equals"]):
							problems.append(GVFinding.new("bot_no_effect", GVFinding.FAIL, "gameplay", "%s: reached %s, but %s is %s, wanted %s" % [name, goal_path, label, after, w["equals"]]).on(goal_path))
					elif _same(after, before[i]):
						problems.append(GVFinding.new("bot_no_effect", GVFinding.FAIL, "gameplay", "%s: reached %s, but %s didn't change (still %s %.1f s later): the goal does nothing" % [name, goal_path, label, after, float(spec.get("effect_seconds", 1.0))]).on(goal_path))
			continue
		parts.append("%s NOT reached" % goal_path.get_file())
		var unit: String = "m" if mode == "3d" else "px"
		if drv.frame - started >= per_goal:
			problems.append(GVFinding.new("bot_timeout", GVFinding.FAIL, "gameplay", "%s: the bot didn't reach %s in %.0f s; closest %.1f %s, now at %s" % [name, goal_path, per_goal / float(fps), best, unit, at]).on(goal_path))
		else:
			problems.append(GVFinding.new("bot_stuck", GVFinding.FAIL, "gameplay", "%s: the bot got no closer to %s for %.1f s, stuck at %s, %.1f %s away (a person may still find a way: watch the replay)" % [name, goal_path, stuck_limit / float(fps), at, best, unit]).on(goal_path))
		break
	await GVPlay.stop(tree, self)
	OS.remove_logger(collector)
	var errs: PackedStringArray = collector.take()
	for e: String in errs.slice(0, 3):
		problems.append(GVFinding.new("bot_error", GVFinding.FAIL, "code", "%s: %s" % [name, e]))
	var replay: String = "res://reports/gv/bot/%s.json" % name
	GVReport.write_json(replay, drv.as_replay(str(spec.get("scene", "")), run_seed, [player_path]))
	return {"findings": problems, "goals": goals_out, "replay": replay,
		"summary": ", ".join(parts) + " (route: %s)" % ProjectSettings.globalize_path(replay)}


## The watched value: the node's property (a NodePath property like "position:y"), or null when the node is gone.
func _watch(tree: SceneTree, w: Dictionary) -> Variant:
	var node: Node = GVPlay.node(tree, str(w.get("node", "")))
	if node == null:
		return null
	return node.get_indexed(NodePath(str(w.get("property", ""))))


static func _same(a: Variant, b: Variant) -> bool:
	if typeof(a) in [TYPE_INT, TYPE_FLOAT] and typeof(b) in [TYPE_INT, TYPE_FLOAT]:
		return absf(float(a) - float(b)) < 0.0001
	return a == b


## Actions to hold to move from `pos` toward `aim`.
func _steer(mode: String, acts: Dictionary, pos: Variant, aim: Variant, player: Node, escaping: bool, escape_dir: int, reach: float) -> Array:
	var want: Array = []
	var d: Vector2
	if mode == "3d":
		var d3: Vector3 = (aim as Vector3) - (pos as Vector3)
		d = Vector2(d3.x, d3.z)
		var cam: Camera3D = player.get_viewport().get_camera_3d()
		if cam != null and _camera_relative:
			var right := Vector3(cam.global_basis.x.x, 0, cam.global_basis.x.z).normalized()
			var fwd := Vector3(-cam.global_basis.z.x, 0, -cam.global_basis.z.z).normalized()
			d = Vector2(d3.dot(right), -d3.dot(fwd))
	else:
		d = (aim as Vector2) - (pos as Vector2)
	if mode == "platformer":
		var dir: int = int(signf(d.x)) if absf(d.x) > reach * 0.3 else 0
		if escaping:
			dir = escape_dir if dir == 0 else -dir
		if dir != 0:
			want.append(str(acts.get("right" if dir > 0 else "left", "")))
		return want
	var n: Vector2 = d.normalized()
	if escaping:
		n = Vector2(-n.y, n.x) * escape_dir  # sidestep
	if n.x > 0.3:
		want.append(str(acts.get("right", "")))
	elif n.x < -0.3:
		want.append(str(acts.get("left", "")))
	if n.y > 0.3:
		want.append(str(acts.get("down", "")))
	elif n.y < -0.3:
		want.append(str(acts.get("up", "")))
	return want


var _camera_relative: bool = false
var _hazard_specs: Array = []
var _mover_specs: Array = []


func _flat_distance(a: Variant, b: Variant, mode: String) -> float:
	if a is Vector3 and b is Vector3:
		if mode == "3d":
			var d: Vector3 = (a as Vector3) - (b as Vector3)
			return Vector2(d.x, d.z).length() + maxf(0.0, absf(d.y) - 1.0)
		return (a as Vector3).distance_to(b as Vector3)
	if a is Vector2 and b is Vector2:
		return (a as Vector2).distance_to(b as Vector2)
	return INF


func _wants_up(mode: String, pos: Variant, aim: Variant, reach: float) -> bool:
	if mode == "3d":
		return (aim as Vector3).y > (pos as Vector3).y + 0.6 and _flat_distance(pos, aim, mode) < reach * 4.0
	return (aim as Vector2).y < (pos as Vector2).y - reach and absf((aim as Vector2).x - (pos as Vector2).x) < reach * 4.0


## Platformer: is there no floor a step ahead, toward the aim, or a hazard (spikes, an enemy) between here and it?
func _gap_ahead(player: Node, pos: Variant, aim: Variant, reach: float) -> bool:
	var body := player as CollisionObject2D
	if body == null:
		return false
	var dir: float = signf((aim as Vector2).x - (pos as Vector2).x)
	if dir == 0.0:
		return false
	var from: Vector2 = (pos as Vector2) + Vector2(dir * reach * 1.5, 0)
	var query := PhysicsRayQueryParameters2D.create(from, from + Vector2(0, reach * 6.0), body.collision_mask, [body.get_rid()])
	var hit: Dictionary = body.get_world_2d().direct_space_state.intersect_ray(query)
	if hit.is_empty():
		return true
	# The stretch ahead (up to 3 reaches), from the player's middle down to the floor it found: anything
	# harmful there (spikes, an enemy walking this way) is a gap to jump.
	var x0: float = (pos as Vector2).x + dir * reach * 0.5
	var x1: float = (pos as Vector2).x + dir * reach * 3.0
	var ahead := Rect2(Vector2(minf(x0, x1), from.y - reach), Vector2(absf(x1 - x0), (hit["position"] as Vector2).y - from.y + reach))
	for rect: Rect2 in _hazard_rects(player):
		if rect.intersects(ahead):
			return true
	return false


## Platformer, with "movers": is a moving platform within 12 reaches ahead (or under the player), at about the
## player's height? Only then is a gap worth waiting at.
func _mover_near(player: Node, pos: Variant, aim: Variant, reach: float) -> bool:
	var dir: float = signf((aim as Vector2).x - (pos as Vector2).x)
	var p: Vector2 = pos as Vector2
	var span: float = reach * 12.0
	var ahead := Rect2(Vector2(p.x - reach if dir > 0.0 else p.x - span, p.y - reach * 5.0), Vector2(span + reach, reach * 10.0))
	for rect: Rect2 in _shape_rects(player, _mover_specs):
		if rect.intersects(ahead):
			return true
	return false


## The config's "hazards" (node paths from the scene root, or "group:NAME"), as world rectangles of their
## collision shapes, read again each time: enemies move.
func _hazard_rects(player: Node) -> Array[Rect2]:
	return _shape_rects(player, _hazard_specs)


## World rectangles of the collision shapes under `specs` (node paths from the scene root, or "group:NAME").
func _shape_rects(player: Node, specs: Array) -> Array[Rect2]:
	var out: Array[Rect2] = []
	if specs.is_empty():
		return out
	var root: Node = player.get_tree().current_scene
	for item: Variant in specs:
		var key: String = str(item)
		var nodes: Array[Node] = []
		if key.begins_with("group:"):
			for n: Node in player.get_tree().get_nodes_in_group(key.substr(6)):
				if root != null and root.is_ancestor_of(n):
					nodes.append(n)
		elif root != null and root.has_node(key):
			nodes.append(root.get_node(key))
		for n: Node in nodes:
			var shapes: Array[Node] = n.find_children("*", "CollisionShape2D", true, false)
			if n is CollisionShape2D:
				shapes.append(n)
			for shape_node: Node in shapes:
				var cs := shape_node as CollisionShape2D
				if cs.shape == null or cs.disabled:
					continue
				out.append(cs.global_transform * cs.shape.get_rect())
	return out


## The navigation path from the player to the goal, as 3D points (2D: z = 0), or empty.
func _nav_path(player: Node, goal: Node, mode: String) -> PackedVector3Array:
	var out: PackedVector3Array = []
	if mode == "3d" and player is Node3D:
		var map: RID = (player as Node3D).get_world_3d().navigation_map
		if NavigationServer3D.map_get_regions(map).is_empty():
			return out
		return NavigationServer3D.map_get_path(map, (player as Node3D).global_position, (goal as Node3D).global_position, true)
	if mode == "topdown" and player is Node2D:
		var map2: RID = (player as Node2D).get_world_2d().navigation_map
		if NavigationServer2D.map_get_regions(map2).is_empty():
			return out
		for p: Vector2 in NavigationServer2D.map_get_path(map2, (player as Node2D).global_position, (goal as Node2D).global_position, true):
			out.append(Vector3(p.x, p.y, 0))
	return out


func _from3(p: Vector3, like: Variant) -> Variant:
	return Vector2(p.x, p.y) if like is Vector2 else p

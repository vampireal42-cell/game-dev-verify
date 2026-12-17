extends GVTool
## Grip fit (see GVGripFit): finds where each held item should sit in the hand, then checks the result
## with the held check on the real scene.
##   godot --headless --path . res://addons/game_dev_verify/anim/grip_fit.tscn -- --config res://anim.json
##        [--only SCENE_PART] [--item NAME] [--write] [--sheets] [--out FILE.md]
## --write saves the transform into the item's node in the character's .tscn (review the diff).
## --sheets (windowed) renders the worst frame before and after.
## Exit 0 = after the fit the held checks pass; 1 = something is still wrong (often the clip's pose:
## a hand that can't reach the foregrip is the animation's job, not the attachment's).

const HELD_CHECKS: PackedStringArray = ["held_grip", "held_through_body", "held_in_floor", "held_support", "held_aim", "held_roll", "held_item"]


func tool_name() -> String:
	return "fit"


func run_tool() -> Dictionary:
	var only: String = GVConfig.arg(args, "--only")
	var only_item: String = GVConfig.arg(args, "--item")
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var data: Dictionary = {}
	var count: int = 0
	var tries: int = 0
	for character: Variant in config.get("characters", []) as Array:
		var cspec: Dictionary = character as Dictionary
		var path: String = str(cspec.get("scene", ""))
		if not only.is_empty() and not path.contains(only):
			continue
		var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
		if scene == null:
			findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "scene not found: %s" % path))
			continue
		for held: Variant in cspec.get("held", []) as Array:
			var hspec: Dictionary = held as Dictionary
			var item_path: String = str(hspec.get("item", ""))
			if not only_item.is_empty() and item_path.get_file() != only_item:
				continue
			var root := scene.instantiate() as Node3D
			add_child(root)
			var fitter := GVGripFit.new(cspec, hspec, self)
			var started: int = Time.get_ticks_msec()
			# Held in code (no BoneAttachment3D): the scene runs on its own and the fit finds a correction.
			var runtime: bool = cspec.has("runtime")
			var clips_now: Array = [] if runtime else fitter.fit_clips()
			var before: Array[GVFinding] = await _held_findings(cspec, hspec, clips_now, root)
			var item := root.get_node_or_null(item_path) as Node3D
			var start_local: Transform3D = item.transform if item != null else Transform3D.IDENTITY
			var res: Dictionary = {}
			if runtime:
				res = await fitter.fit_runtime(root, float((cspec["runtime"] as Dictionary).get("seconds", 3.0)))
			else:
				res = await fitter.fit(root)
			if res.has("error"):
				findings.append(GVFinding.new("fit", GVFinding.FAIL, "", "%s: %s" % [item_path.get_file(), res["error"]]))
				root.queue_free()
				continue
			var after: Array[GVFinding] = []
			if runtime:
				# Check the correction as it would be used: the item's meshes and markers under a node with C.
				after = await _held_findings(cspec, wrap_correction(item, hspec, res["hand_space"] as Transform3D), [], root)
			else:
				after = await _held_findings(cspec, hspec, fitter.fit_clips(), root, res.get("ik", {}) as Dictionary)
			count += 1
			tries += int(res["evals"])
			var name: String = item_path.get_file()
			var b: Dictionary = res["before"]
			var a: Dictionary = res["after"]
			lines.append("%s in %s (%s, %d frames, %d tries, %.1f s):" % [name, hspec.get("hand", "?"), path.get_file(), res["frames"], res["evals"], (Time.get_ticks_msec() - started) / 1000.0])
			lines.append("  grip from hand   %.3f -> %.3f m" % [b["grip"], a["grip"]])
			lines.append("  into the body    %.3f -> %.3f m%s" % [b["depth"], a["depth"], "  (was at %s, %s)" % [b["bone"], b["at"]] if float(b["depth"]) > 0.0 else ""])
			if fitter._has_fore:
				lines.append("  %-16s %.3f -> %.3f m from %s" % [str((hspec["support"] as Dictionary).get("point", "support")), b["support"], a["support"], (hspec["support"] as Dictionary).get("hand", "")])
			if res.has("ik"):
				var ik: Dictionary = res["ik"]
				lines.append("  support IK       %s (pole %s, palm %.3f m); out of reach %.3f -> %.3f m; with the IK on: %s %.3f m from the palm" % [
					" -> ".join(ik["bones"] as Array), (ik["pole"] as Vector3).snapped(Vector3.ONE * 0.01), ik["palm_length"], b["reach"], a["reach"],
					(hspec["support"] as Dictionary).get("point", "support"), float(_last_worst.get("held_support", 0.0))])
				if ik.has("palm_miss_after"):
					lines.append("  IK aim           palm off its point: %.3f m on average, %.3f at worst -> %.3f, %.3f (target moved %.3f m)%s" % [
						ik["palm_mean_before"], ik["palm_miss_before"], ik["palm_mean_after"], ik["palm_miss_after"],
						((ik["target"] as Vector3) - fitter._fore).length(),
						"; the rest is the hand's twist in the clips, which the IK leaves alone" if float(ik["palm_miss_after"]) > 0.03 else ""])
				var reach_line: String = reach_text(ik, str((hspec["support"] as Dictionary).get("point", "support point")))
				if not reach_line.is_empty():
					lines.append("  reach            " + reach_line)
			if not (hspec.get("aim_clips", []) as Array).is_empty():
				lines.append("  aim off facing   %.1f -> %.1f°" % [b["aim"], a["aim"]])
			if not (hspec.get("aim_clips", []) as Array).is_empty() or fitter._has_fore:
				lines.append("  on its side      %.1f -> %.1f°" % [b["roll"], a["roll"]])
			lines.append("  held checks      %d -> %d finding(s)" % [before.size(), after.size()])
			var verdicts: Dictionary = {}  # clip -> "alone" (fits on its own) | "pose" (doesn't even alone)
			var sup_max: float = float((hspec.get("support", {}) as Dictionary).get("max_gap", 0.05))
			var each: Array = res["per_clip"] as Array
			if not each.is_empty():
				lines.append("  each clip on its own (placed for that clip only):")
			for row: Variant in each:
				var r: Dictionary = row as Dictionary
				var al: Dictionary = r["alone"]
				var ok: bool = float(al["grip"]) <= float(hspec.get("max_gap", 0.04)) and float(al["depth"]) <= 0.01 \
					and (not fitter._has_fore or float(al["support"]) <= sup_max)
				verdicts[r["clip"]] = "alone" if ok else "pose"
				lines.append("    %-14s grip %.3f m, body %.3f m, %s, aim %.0f°, %.0f° turned from the shared placement -> %s" % [r["clip"], al["grip"], al["depth"],
					("foregrip %.3f m" % float(al["support"])) if fitter._has_fore else "one hand", al["aim"], r["turn_deg"], "fits alone" if ok else "doesn't fit even alone"])
			if each.size() >= 2 and not verdicts.values().has("alone"):
				findings.append(rig_verdict(name, each, hspec, fitter._has_fore, sup_max))
			var local: Transform3D = res["hand_space"] if runtime else res["local"]
			var value: String = GVGripFit.transform_text(local)
			var deg: Vector3 = local.basis.get_euler() * (180.0 / PI)
			if runtime:
				findings.append(GVFinding.new("fit", GVFinding.NOTE, "animation", "%s is placed by code: put its meshes and markers under a child Node3D with transform %s (position %s, rotation_degrees %s), or multiply it into the holding code (item_transform * this)" % [
					item_path, value, local.origin.snapped(Vector3.ONE * 0.001), deg.snapped(Vector3.ONE * 0.1)]))
			else:
				findings.append(GVFinding.new("fit", GVFinding.NOTE, "animation", "%s: set its transform to %s (position %s, rotation_degrees %s)" % [item_path, value, local.origin.snapped(Vector3.ONE * 0.001), deg.snapped(Vector3.ONE * 0.1)]))
			if not runtime and not bool(res["attached"]):
				findings.append(GVFinding.new("fit", GVFinding.WARN, "animation", "%s is not under a BoneAttachment3D on %s: the value fits this pose only. Attach it to the hand bone and run the fit again." % [name, hspec.get("hand", "")]))
			for f: GVFinding in after:
				f.text += " (after the fit)"
				var clip: String = f.text.get_slice(" @ ", 0)
				if res.has("ik") and f.check == "held_support":
					var ikd: Dictionary = res["ik"]
					var why: String = reach_text(ikd, str((hspec["support"] as Dictionary).get("point", "support point")))
					f.text += (": with the IK on, the hand stops short: " + why) if not why.is_empty() else ": with the IK on, the hand still misses (pole or palm direction? see the sheets)"
				elif verdicts.get(clip, "") == "alone":
					f.text += ": this clip fits on its own, so the clips hold it differently and one fixed placement can't suit them all; use a placement per clip group (per_clip in the report json) or hand IK"
				elif verdicts.get(clip, "") == "pose" or f.check == "held_support":
					f.text += ": even placed for this clip alone it doesn't fit; the clip's pose is the problem (the other hand can't reach, or the arm folds in), or the item's markers are off"
				findings.append(f)
			if args.has("--sheets") and not runtime:
				lines.append("  sheets: %s" % await _sheets(root, item, start_local, local, b, name))
			if args.has("--write") and runtime:
				lines.append("  write: not for items placed by code: add the correction node by hand (see the note)")
			elif args.has("--write"):
				lines.append("  write: %s" % write_transform(path, item_path, value))
				if res.has("ik"):
					lines.append("  write: %s" % write_nodes(path, ["SupportIKTarget", "SupportIKPole", "SupportIK"], str((res["ik"] as Dictionary)["tscn"])))
			var per_clip: Dictionary = {}
			for row: Variant in res["per_clip"] as Array:
				per_clip[(row as Dictionary)["clip"]] = {"alone": _plain((row as Dictionary)["alone"] as Dictionary), "transform": GVGripFit.transform_text((row as Dictionary)["hand_space"] as Transform3D)}
			if res.has("ik"):
				data[item_path + ":ik"] = {"tscn": (res["ik"] as Dictionary)["tscn"], "worst_with_ik": _last_worst.duplicate()}
			data[item_path] = {"scene": path, "before": _plain(b), "after": _plain(a), "transform": value, "attached": res.get("attached", false), "runtime": runtime, "per_clip": per_clip,
				"held_findings_before": before.size(), "held_findings_after": after.size()}
			root.queue_free()
	return {"count": count, "findings": findings, "lines": lines, "data": data,
		"looked_at": "Looked at %d held item(s); %d placements tried." % [count, tries]}


var _last_worst: Dictionary = {}


## The held checks alone, over the fit clips, on the scene as it stands. With support IK, also the limb
## check for the IK'd arm (an elbow pulled into the ribs is a new problem the IK made).
func _held_findings(cspec: Dictionary, hspec: Dictionary, clips: Array, root: Node3D, ik: Dictionary = {}) -> Array[GVFinding]:
	var spec: Dictionary = cspec.duplicate(true)
	spec["held"] = [hspec]
	spec["clips"] = clips
	if not cspec.has("runtime") or not clips.is_empty():
		spec.erase("runtime")
	if ik.is_empty():
		spec.erase("limb_clip")
	var checker := GVAnimCheck.new(spec, self)
	await checker.check(root)
	_last_worst = checker.worst
	var out: Array[GVFinding] = []
	for f: GVFinding in checker.findings:
		if HELD_CHECKS.has(f.check):
			out.append(f)
		elif f.check == "limb_clip" and not ik.is_empty():
			for bone: Variant in ik["bones"] as Array:
				if f.text.contains(str(bone) + " against") or f.text.contains("against " + str(bone)):
					f.text += " (the support IK's arm)"
					out.append(f)
					break
	return out


## Appends nodes to the scene file unless one with that name already exists there.
static func write_nodes(scene_path: String, names: PackedStringArray, text: String) -> String:
	var body: String = FileAccess.get_file_as_string(scene_path)
	for n: String in names:
		if body.contains('[node name="%s"' % n):
			return "%s already has a node named %s: not added" % [scene_path, n]
	var f := FileAccess.open(scene_path, FileAccess.WRITE)
	if f == null:
		return "could not write %s" % scene_path
	f.store_string(body.rstrip("\n") + "\n\n" + text + "\n")
	f.close()
	return "added %s to %s" % [", ".join(names), scene_path]


static func _plain(m: Dictionary) -> Dictionary:
	var out: Dictionary = {}
	for k: Variant in m:
		out[k] = snappedf(float(m[k]), 0.0001) if m[k] is float else m[k]
	return out


func _sheets(root: Node3D, item: Node3D, start: Transform3D, fitted: Transform3D, before: Dictionary, name: String) -> String:
	var at: String = str(before.get("at", ""))
	var player := GVAnimCheck._find(root, "", "AnimationPlayer") as AnimationPlayer
	if at.is_empty() or player == null:
		return "nothing to show"
	var clip: String = at.get_slice(" @ ", 0)
	var t: float = float(at.get_slice(" @ ", 1).trim_suffix(" s"))
	player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	player.play(clip)
	player.seek(t, true)
	var out: PackedStringArray = []
	var base: String = report_path().get_basename()
	for pass_name: String in ["before", "after"]:
		item.transform = start if pass_name == "before" else fitted
		await get_tree().process_frame
		await get_tree().process_frame
		var png: String = "%s_%s_%s.png" % [base, name, pass_name]
		var why: String = await GVRenderSheet.render(self, root, {name: item.global_position}, png, "%s %s: %s" % [name, pass_name, at])
		out.append(ProjectSettings.globalize_path(png) if why.is_empty() else why)
	item.transform = fitted
	return ", ".join(out)


## Sets the item node's transform line in the scene file. Returns what happened.
static func write_transform(scene_path: String, item_path: String, value: String) -> String:
	var text: String = FileAccess.get_file_as_string(scene_path)
	var name: String = item_path.get_file()
	var parent: String = item_path.get_base_dir()
	var lines: PackedStringArray = text.split("\n")
	for i: int in lines.size():
		var line: String = lines[i]
		if not line.begins_with("[node ") or not line.contains('name="%s"' % name) or not line.contains('parent="%s"' % (parent if not parent.is_empty() else ".")):
			continue
		var j: int = i + 1
		while j < lines.size() and not lines[j].begins_with("["):
			if lines[j].begins_with("transform = "):
				lines[j] = "transform = " + value
				return _save(scene_path, lines)
			j += 1
		lines.insert(i + 1, "transform = " + value)
		return _save(scene_path, lines)
	return "no [node] for %s in %s (an inherited or instanced node? set it by hand)" % [item_path, scene_path]


static func _save(path: String, lines: PackedStringArray) -> String:
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f == null:
		return "could not write %s" % path
	f.store_string("\n".join(lines))
	f.close()
	return "wrote %s" % path


## Why the IK hand can't reach the support point, from GVGripFit.reachable_span(); "" when it can.
static func reach_text(ik: Dictionary, point: String) -> String:
	var span: float = float(ik.get("span", 0.0))
	var lo: float = float(ik.get("lo", -1.0))
	var hi: float = float(ik.get("hi", -1.0))
	if lo >= 0.0 and span >= lo - 0.005 and span <= hi + 0.005:
		return ""
	if lo < 0.0:
		return "no point along the gun is in this arm's reach in every hold frame (%s is %.2f m short at best). Fix that clip or leave it out of support_clips; then the %s's spot can be found." % [
			ik.get("blocker", "?"), ik.get("blocker_gap", 0.0), point]
	return "the %s is %.2f m from the grip; in every hold frame this arm reaches the gun from %.2f to %.2f m out. Move the %s into that range, or use a longer-armed rig or clips with the shoulders turned in." % [
		point, span, lo, hi, point]


## When no clip can hold the item even placed for that clip alone, no placement will: the clips' poses
## don't suit this body and this item. Says which measure fails in how many clips, and how far apart the
## clips hold it, so the fix goes to the clips or the model rather than more tuning.
static func rig_verdict(item: String, each: Array, hspec: Dictionary, has_fore: bool, sup_max: float) -> GVFinding:
	var grip: int = 0
	var body: int = 0
	var fore: int = 0
	var spread: float = 0.0
	for row: Variant in each:
		var al: Dictionary = (row as Dictionary)["alone"]
		grip += 1 if float(al["grip"]) > float(hspec.get("max_gap", 0.04)) else 0
		body += 1 if float(al["depth"]) > 0.01 else 0
		fore += 1 if has_fore and float(al["support"]) > sup_max else 0
		spread = maxf(spread, float((row as Dictionary)["turn_deg"]))
	var why: PackedStringArray = []
	if grip > 0:
		why.append("the grip leaves the palm in %d" % grip)
	if body > 0:
		why.append("it goes into the body in %d" % body)
	if fore > 0:
		why.append("the other hand can't reach its point in %d" % fore)
	return GVFinding.new("rig_clips", GVFinding.WARN, "animation",
		"%s: no clip can hold it even on its own (of %d clips, %s; the clips hold it up to %.0f° apart). These clips don't suit this body with this item: retarget or author clips for it, or change the item's size or markers. Tuning the placement won't fix it." % [
			item, each.size(), ", ".join(why), spread])


## Moves the item's children under a new "GripCorrection" node with transform `c` (the runtime fit's
## answer) and returns the held spec with its marker paths pointing through it.
static func wrap_correction(item: Node3D, hspec: Dictionary, c: Transform3D) -> Dictionary:
	var wrap := Node3D.new()
	wrap.name = "GripCorrection"
	for child: Node in item.get_children():
		child.reparent(wrap, false)
	item.add_child(wrap)
	wrap.transform = c
	var out: Dictionary = hspec.duplicate(true)
	out["grip"] = "GripCorrection/" + str(hspec.get("grip", ""))
	out["frame"] = "GripCorrection"
	if out.has("support"):
		(out["support"] as Dictionary)["point"] = "GripCorrection/" + str((hspec["support"] as Dictionary).get("point", ""))
	return out

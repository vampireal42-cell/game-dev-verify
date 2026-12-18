extends Node
## Performance probe for one scene (see GVPerf for the config). Headless, steady frames:
##   godot --headless --fixed-fps 60 --path . res://addons/game_dev_verify/perf/perf_probe.tscn -- --config res://perf.json
## Options: --scene res://... (else the config's "scene"), --out FILE.md (default user://perf.md; the
## JSON goes next to it). Prints the baseline frame, what each toggle saves, the costliest per-frame
## scripts, hitches and growth. Exit 0 = within budget and hitch limits, 1 = not, 2 = could not run.


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var errors: PackedStringArray = []
	var config_path: String = GVConfig.arg(args, "--config")
	var config: Dictionary = GVConfig.load_json(config_path, errors) if not config_path.is_empty() else {}
	if config_path.is_empty():
		errors.append("--config is required")
	var scene_path: String = GVConfig.arg(args, "--scene", str(config.get("scene", "")))
	var scene: PackedScene = load(scene_path) as PackedScene if ResourceLoader.exists(scene_path) else null
	if errors.is_empty() and scene == null:
		errors.append("scene not found or not a scene: '%s'" % scene_path)
	if not errors.is_empty():
		for e: String in errors:
			printerr("  ", e)
		print("PERF NOT RUN")
		get_tree().quit(2)
		return
	var level: Node = scene.instantiate()
	add_child(level)
	var report: Dictionary = await probe(self, level, config)
	var findings: Array[GVFinding] = report["findings"]
	var out: String = GVConfig.arg(args, "--out", GVReport.default_out("perf"))
	var rows: Dictionary = report.duplicate()
	rows["findings"] = GVReport.findings_to_array(findings)
	rows["scene"] = scene_path
	var frames: int = int((report["baseline"] as Dictionary).get("frames", 0))
	rows["count"] = frames  # docs/report-format.md: things looked at, 0 = not run
	GVReport.write_json(out.get_basename() + ".json", rows)
	GVReport.write_text(out, markdown(scene_path, report))
	for line: String in lines(report):
		print(line)
	print("Looked at %d frame(s) of %s, %d toggle(s), %d script(s)." % [frames, scene_path,
		(report.get("toggles", []) as Array).size(), (report.get("scripts", []) as Array).size()])
	var failed: bool = GVReport.count(findings, GVFinding.FAIL) > 0
	if frames == 0:
		print("perf: -> %s" % ProjectSettings.globalize_path(out))
		print("PERF NOT RUN: no frames measured")
		get_tree().quit(2)
		return
	print("perf: -> %s" % ProjectSettings.globalize_path(out))
	print("PERF FAILED" if failed else "PERF PASSED")
	get_tree().quit(1 if failed else 0)


## Runs every probe the config asks for on `level` (already in the tree under `host`).
## Returns {"mode", "others", "baseline", "toggles", "scripts", "tour", "growth", "findings"}.
static func probe(host: Node, level: Node, config: Dictionary) -> Dictionary:
	var perf := GVPerf.new(host)
	var findings: Array[GVFinding] = []
	var frames: int = int(config.get("frames", 90))
	var rounds: int = int(config.get("rounds", 3))
	var hitch_ms: float = float(config.get("hitch_ms", 33.0))
	var fixers: Dictionary = config.get("fixers", {}) as Dictionary
	var report: Dictionary = {"findings": findings, "others": GVPerf.other_godot_processes(),
		"mode": "headless: CPU only (process, physics, scripts)" if DisplayServer.get_name() == "headless" else "windowed: includes rendering"}
	var start_counts: Dictionary = GVPerf.counts()
	for i: int in int(config.get("settle", 30)):
		await host.get_tree().process_frame
	var baseline: Dictionary = await perf.measure(frames)
	report["baseline"] = baseline
	if config.has("budget_ms") and float(baseline["avg_ms"]) > float(config["budget_ms"]):
		findings.append(GVFinding.new("budget", GVFinding.FAIL, str(fixers.get("budget", "code")),
			"average frame %.2f ms, budget %.2f ms" % [baseline["avg_ms"], float(config["budget_ms"])]))
	var toggles: Array[Dictionary] = []
	for item: Variant in config.get("toggles", []) as Array:
		var spec: Dictionary = item as Dictionary
		var nodes: Array[Node] = GVPerf.toggle_nodes(level, spec)
		var row: Dictionary = {"name": str(spec.get("name", "toggle")), "nodes": nodes.size()}
		if nodes.is_empty():
			row["note"] = "matched nothing"
		else:
			var switch: Array[Callable] = GVPerf.toggle_callables(nodes, spec)
			row.merge(await perf.saving(switch[0], switch[1], frames, rounds))
		toggles.append(row)
	report["toggles"] = toggles
	if config.has("per_script"):
		var spec: Dictionary = config["per_script"] as Dictionary
		var by_script: Dictionary[String, Array] = GVPerf.per_frame_scripts(level)
		var paths: Array = by_script.keys()
		paths.sort_custom(func(a: Variant, b: Variant) -> bool: return (by_script[a] as Array).size() > (by_script[b] as Array).size())
		var scripts: Array[Dictionary] = []
		for path: Variant in paths.slice(0, int(spec.get("top", 10))):
			var nodes: Array[Node] = []
			nodes.assign(by_script[path] as Array)
			if nodes.size() < int(spec.get("min_nodes", 1)):
				continue
			var switch: Array[Callable] = GVPerf.toggle_callables(nodes, {})
			var row: Dictionary = {"script": str(path), "nodes": nodes.size()}
			row.merge(await perf.saving(switch[0], switch[1], frames, rounds))
			scripts.append(row)
		scripts.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["saved_ms"]) > float(b["saved_ms"]))
		report["scripts"] = scripts
	if config.has("tour"):
		var spec: Dictionary = config["tour"] as Dictionary
		var prefix: String = str(spec.get("markers", "Tour_"))
		var markers: Array[Node3D] = []
		for node: Node in level.find_children(prefix + "*", "Node3D", true, false):
			markers.append(node as Node3D)
		markers.sort_custom(func(a: Node3D, b: Node3D) -> bool: return String(a.name).naturalnocasecmp_to(String(b.name)) < 0)
		var points := PackedVector3Array()
		for marker: Node3D in markers:
			points.append(marker.global_position + Vector3.UP * float(spec.get("eye", 1.7)))
		if points.size() < 2:
			report["tour"] = {"note": "fewer than 2 %s markers: no tour" % prefix}
		else:
			var walked: Dictionary = await perf.tour(points, float(spec.get("speed", 4.0)), hitch_ms)
			report["tour"] = walked
			var hitches: Array = walked["hitches"] as Array
			if hitches.size() > int(config.get("max_hitches", 0)):
				var worst: Dictionary = hitches[0]
				for h: Variant in hitches:
					if float((h as Dictionary)["ms"]) > float(worst["ms"]):
						worst = h as Dictionary
				var at: Array = worst["at"] as Array
				findings.append(GVFinding.new("hitch", GVFinding.FAIL, str(fixers.get("hitch", "code")),
					"%d frames over %.0f ms on the tour; worst %.0f ms" % [hitches.size(), hitch_ms, worst["ms"]]).at(Vector3(float(at[0]), float(at[1]), float(at[2]))))
	if config.has("growth"):
		var spec: Dictionary = config["growth"] as Dictionary
		var seconds: float = float(spec.get("seconds", 0.0))
		if seconds > 0.0:
			await host.get_tree().create_timer(seconds).timeout
		var end_counts: Dictionary = GVPerf.counts()
		var share: float = float(spec.get("warn_share", 0.2))
		var grew: Dictionary = {}
		for key: String in start_counts:
			var before: float = float(start_counts[key])
			var after: float = float(end_counts[key])
			grew[key] = [before, after]
			if before > 0.0 and (after - before) / before > share:
				findings.append(GVFinding.new("growth", GVFinding.WARN, str(fixers.get("growth", "code")),
					"%s grew from %s to %s (more than %.0f%%): a leak, or something still loading" % [key, start_counts[key], end_counts[key], share * 100.0]))
		report["growth"] = grew
	if int(report["others"]) > 0:
		findings.append(GVFinding.new("noise", GVFinding.NOTE, "", "%d other Godot process(es) were running: timings may be high" % int(report["others"])))
	return report


static func lines(report: Dictionary) -> PackedStringArray:
	var out: PackedStringArray = []
	var b: Dictionary = report["baseline"]
	out.append("Mode: %s. Other Godot processes: %s." % [report["mode"], report["others"]])
	var engine: String = ""
	if float(b["process_ms"]) > 0.0 or float(b["physics_ms"]) > 0.0:
		engine = " (engine: process %.2f, physics %.2f)" % [b["process_ms"], b["physics_ms"]]
	out.append("Baseline: avg %.2f ms, p95 %.2f ms, max %.2f ms%s over %d frames" % [
		b["avg_ms"], b["p95_ms"], b["max_ms"], engine, b["frames"]])
	for item: Variant in report.get("toggles", []) as Array:
		var row: Dictionary = item as Dictionary
		out.append("  toggle %-16s %3d nodes  %s" % [row["name"], row["nodes"], row.get("note", "saves %.2f ms (%.2f -> %.2f)" % [
			float(row.get("saved_ms", 0.0)), float(row.get("on_ms", 0.0)), float(row.get("off_ms", 0.0))])])
	for item: Variant in report.get("scripts", []) as Array:
		var row: Dictionary = item as Dictionary
		out.append("  script %-40s %3d nodes  saves %.2f ms" % [str(row["script"]).get_file(), row["nodes"], row["saved_ms"]])
	if report.has("tour"):
		var t: Dictionary = report["tour"]
		if t.has("note"):
			out.append("  tour: %s" % t["note"])
		else:
			out.append("  tour: %d frames, %d hitches, worst frame %.1f ms" % [(t["summary"] as Dictionary)["frames"], (t["hitches"] as Array).size(), (t["summary"] as Dictionary)["max_ms"]])
	for f: GVFinding in report["findings"] as Array[GVFinding]:
		out.append("  %s %s: %s" % [f.level, f.check, f.text])
	return out


static func markdown(scene_path: String, report: Dictionary) -> String:
	var md: PackedStringArray = ["# Perf probe: `%s`" % scene_path, ""]
	for line: String in lines(report):
		md.append("    " + line if line.begins_with("  ") else line)
	md.append("")
	md.append("Savings are medians over alternating rounds; under about 0.1 ms they are noise.")
	return "\n".join(md) + "\n"

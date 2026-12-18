extends Node
## Soak probe: runs one scene for a long time and samples objects, nodes, orphan nodes, resources,
## memory and frame times, to find slow leaks and hitches that only come late.
##   godot --headless --path . res://addons/game_dev_verify/soak/soak_probe.tscn -- --config res://soak.json [--seconds N] [--out FILE.md]
## Config (JSON object):
##   "scene": "res://level.tscn"
##   "seconds": 600, "min_seconds": 600     run length, and the shortest run that can PASS
##   "sample_every": 10, "warmup": 30       seconds between samples; samples before warmup are ignored
##   "warn_share": 0.2                      growth after warmup above this share warns
##   "hitch_ms": 33.0, "max_hitches": 0
##   "poke": {"node": "Player", "method": "teleport_next", "every": 5}   optional: keep the scene busy
## Orphan nodes (nodes out of the tree, never freed) climbing steadily is a FAIL; other steady climbs or
## growth over warn_share are concerns. Verdict: PASS, PASS WITH CONCERNS, FAIL, or NOT ASSESSED
## (shorter than min_seconds: a short run is never a pass). Exit 0 = PASS / WITH CONCERNS, 1 = FAIL,
## 2 = NOT ASSESSED or could not run.

const METRICS: PackedStringArray = ["objects", "nodes", "orphans", "resources", "memory_mb"]
## A metric that rose between this share of consecutive samples is climbing steadily.
const STEADY: float = 0.8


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
		print("SOAK NOT RUN")
		get_tree().quit(2)
		return
	if args.has("--seconds"):
		config["seconds"] = float(GVConfig.arg(args, "--seconds"))
	var level: Node = scene.instantiate()
	add_child(level)
	var report: Dictionary = await soak(self, level, config)
	for line: String in lines(report):
		print(line)
	var out: String = GVConfig.arg(args, "--out", GVReport.default_out("soak"))
	var rows: Dictionary = report.duplicate()
	rows["findings"] = GVReport.findings_to_array(report["findings"] as Array[GVFinding])
	rows["scene"] = scene_path
	var samples: int = (report["samples"] as Array).size()
	rows["count"] = samples  # docs/report-format.md: things looked at, 0 = not run
	GVReport.write_json(out.get_basename() + ".json", rows)
	var md: PackedStringArray = ["# Soak: `%s`" % scene_path, ""]
	for line: String in lines(report):
		md.append(("    " + line) if line.begins_with("  ") else line)
	GVReport.write_text(out, "\n".join(md) + "\n")
	var verdict: String = report["verdict"]
	print("Looked at %d sample(s) over %.0f s of %s." % [samples, float(report["seconds"]), scene_path])
	print("soak: -> %s" % ProjectSettings.globalize_path(out))
	get_tree().quit(1 if verdict == "FAIL" else (2 if verdict == "NOT ASSESSED" else 0))


static func sample() -> Dictionary:
	var counts: Dictionary = GVPerf.counts()
	counts["orphans"] = int(Performance.get_monitor(Performance.OBJECT_ORPHAN_NODE_COUNT))
	return counts


## Runs `level` (already under `host`) for config["seconds"]. Returns {"verdict", "seconds", "samples",
## "hitches", "findings", "others"}.
static func soak(host: Node, level: Node, config: Dictionary) -> Dictionary:
	var tree: SceneTree = host.get_tree()
	var seconds: float = float(config.get("seconds", 600.0))
	var every: float = maxf(float(config.get("sample_every", 10.0)), 0.1)
	var warmup: float = float(config.get("warmup", 30.0))
	var hitch_ms: float = float(config.get("hitch_ms", 33.0))
	var poke: Dictionary = config.get("poke", {}) as Dictionary
	var poke_node: Node = level.get_node_or_null(NodePath(str(poke.get("node", "")))) if not poke.is_empty() else null
	var findings: Array[GVFinding] = []
	var samples: Array[Dictionary] = []
	var hitches: Array[Dictionary] = []
	var started: int = Time.get_ticks_msec()
	var next_sample: float = 0.0
	var next_poke: float = float(poke.get("every", 5.0))
	var last: int = Time.get_ticks_usec()
	var window: Array[float] = []
	while true:
		await tree.process_frame
		var now: int = Time.get_ticks_usec()
		var ms: float = (now - last) / 1000.0
		last = now
		var t: float = (Time.get_ticks_msec() - started) / 1000.0
		window.append(ms)
		if ms > hitch_ms and t > 1.0:
			hitches.append({"ms": snappedf(ms, 0.1), "t": snappedf(t, 0.1)})
		if poke_node != null and t >= next_poke:
			poke_node.call(str(poke.get("method", "")))
			next_poke += float(poke.get("every", 5.0))
		if t >= next_sample:
			var row: Dictionary = sample()
			row["t"] = snappedf(t, 0.1)
			row["frame_ms"] = GVPerf.summary(window, 0.0, 0.0)["avg_ms"]
			window.clear()
			samples.append(row)
			next_sample += every
		if t >= seconds:
			break
	var ran: float = (Time.get_ticks_msec() - started) / 1000.0
	var share: float = float(config.get("warn_share", 0.2))
	var after: Array[Dictionary] = []
	for row: Dictionary in samples:
		if float(row["t"]) >= warmup:
			after.append(row)
	if after.size() < 3:
		after = samples.slice(maxi(samples.size() - 3, 0))
	for metric: String in METRICS:
		if after.size() < 2:
			break
		var first: float = float(after[0][metric])
		var final: float = float(after[after.size() - 1][metric])
		var rises: int = 0
		for i: int in range(1, after.size()):
			if float(after[i][metric]) > float(after[i - 1][metric]):
				rises += 1
		var steady: bool = final > first and float(rises) / (after.size() - 1) >= STEADY and after.size() >= 3
		var grew: float = (final - first) / first if first > 0.0 else (1.0 if final > 0.0 else 0.0)
		if metric == "orphans" and steady:
			findings.append(GVFinding.new("orphans", GVFinding.FAIL, "code", "orphan nodes climbed steadily from %d to %d: nodes leave the tree and are never freed" % [int(first), int(final)]))
		elif steady:
			findings.append(GVFinding.new("growth", GVFinding.WARN, "code", "%s climbed steadily from %s to %s after warm-up" % [metric, _num(first), _num(final)]))
		elif grew > share and metric != "orphans":
			findings.append(GVFinding.new("growth", GVFinding.WARN, "code", "%s grew %.0f%% after warm-up (%s to %s), but not steadily: a step after an event?" % [metric, grew * 100.0, _num(first), _num(final)]))
	if hitches.size() > int(config.get("max_hitches", 0)):
		var worst: Dictionary = hitches[0]
		for h: Dictionary in hitches:
			if float(h["ms"]) > float(worst["ms"]):
				worst = h
		findings.append(GVFinding.new("hitch", GVFinding.WARN, "code", "%d frames over %.0f ms; worst %.0f ms at %.0f s" % [hitches.size(), hitch_ms, worst["ms"], worst["t"]]))
	var others: int = GVPerf.other_godot_processes()
	if others > 0:
		findings.append(GVFinding.new("noise", GVFinding.NOTE, "", "%d other Godot process(es) were running: hitches may not be the scene's" % others))
	var verdict: String = "PASS"
	if GVReport.count(findings, GVFinding.FAIL) > 0:
		verdict = "FAIL"
	elif ran < float(config.get("min_seconds", 600.0)):
		verdict = "NOT ASSESSED"
	elif GVReport.count(findings, GVFinding.WARN) > 0:
		verdict = "PASS WITH CONCERNS"
	return {"verdict": verdict, "seconds": snappedf(ran, 0.1), "samples": samples, "hitches": hitches, "findings": findings, "others": others,
		"min_seconds": float(config.get("min_seconds", 600.0))}


static func _num(value: float) -> String:
	return str(int(value)) if is_equal_approx(value, roundf(value)) else "%.1f" % value


static func lines(report: Dictionary) -> PackedStringArray:
	var out: PackedStringArray = ["Ran %.0f s, %d samples, %d hitches. Other Godot processes: %d." % [report["seconds"],
		(report["samples"] as Array).size(), (report["hitches"] as Array).size(), report["others"]]]
	out.append("  %8s %9s %7s %8s %10s %10s %9s" % ["t (s)", "objects", "nodes", "orphans", "resources", "memory MB", "frame ms"])
	for item: Variant in report["samples"] as Array:
		var row: Dictionary = item as Dictionary
		out.append("  %8.1f %9d %7d %8d %10d %10.1f %9.2f" % [row["t"], row["objects"], row["nodes"], row["orphans"], row["resources"], row["memory_mb"], row["frame_ms"]])
	for f: GVFinding in report["findings"] as Array[GVFinding]:
		out.append("  %s %s: %s" % [f.level, f.check, f.text])
	var verdict: String = report["verdict"]
	if verdict == "NOT ASSESSED":
		verdict += " (ran %.0f s; a run shorter than %.0f s is never a pass)" % [report["seconds"], report["min_seconds"]]
	out.append("Verdict: %s" % verdict)
	return out

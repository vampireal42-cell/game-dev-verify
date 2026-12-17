extends Node
## Co-op smoke test: a real host and N clients on this machine run the config's steps and check what
## each peer sees (see GVCoopSmoke for the config). Headless:
##   godot --headless --path . res://addons/game_dev_verify/coop_smoke/coop_smoke.tscn -- --config res://smoke.json
## Options: --clients N (overrides the config), --out FILE.md (default user://coop_smoke.md; the JSON
## goes next to it). Exit 0 = passed, 1 = failed. Each peer's log stays in the run folder it prints.


func _ready() -> void:
	_run.call_deferred()


func _run() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var config_path: String = GVConfig.arg(args, "--config")
	if config_path.is_empty():
		printerr("  --config is required")
		print("COOP SMOKE NOT RUN")
		get_tree().quit(2)
		return
	var result: Dictionary = await GVCoopSmoke.new(self).run(config_path, int(GVConfig.arg(args, "--clients", "-1")))
	var peers: Dictionary = result["peers"]
	print("Looked at %d peers (host + %d clients) on port %d in %.1f s; logs in %s" % [peers.size(), maxi(peers.size() - 1, 0),
		result["port"], result["seconds"], result["dir"]])
	var lines: PackedStringArray = GVCoopSmoke.step_lines(result)
	for line: String in lines:
		print("  step ", line)
	for problem: String in result["problems"] as PackedStringArray:
		printerr("  FAIL  ", problem)
	var out: String = GVConfig.arg(args, "--out", GVReport.default_out("coop_smoke"))
	var md: PackedStringArray = ["# Co-op smoke", "", "Port %d, %d peers, %.1f s. Logs: `%s`" % [result["port"], peers.size(), result["seconds"], result["dir"]], "", "## Steps"]
	for line: String in lines:
		md.append("- " + line)
	md.append("")
	md.append("## Problems")
	for problem: String in result["problems"] as PackedStringArray:
		md.append("- " + problem)
	if (result["problems"] as PackedStringArray).is_empty():
		md.append("None.")
	GVReport.write_text(out, "\n".join(md) + "\n")
	GVReport.write_json(out.get_basename() + ".json", result)
	print("COOP SMOKE PASSED" if result["ok"] else "COOP SMOKE FAILED")
	get_tree().quit(0 if result["ok"] else 1)

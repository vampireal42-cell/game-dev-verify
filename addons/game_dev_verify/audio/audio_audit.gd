extends GVTool
## Audio audit (see GVAudioAudit):
##   godot --headless --path . res://addons/game_dev_verify/audio/audio_audit.tscn -- --config res://audio.json [--out FILE.md]


func tool_name() -> String:
	return "audio"


func run_tool() -> Dictionary:
	var audit := GVAudioAudit.new(config, self)
	await audit.run()
	var c: Dictionary = audit.counts
	return {"count": int(c["files"]) + int(c["players"]) + int(c["cues"]), "findings": audit.findings, "lines": audit.lines,
		"looked_at": "Looked at %d sound file(s) (%d measured), %d player(s) in scenes, %d cue(s)." % [c["files"], c["measured"], c["players"], c["cues"]]}

extends Node
## Starts a game scene with eyes (GVEyesServer) beside it, for an agent to look at and drive:
##   godot --path . res://addons/game_dev_verify/eyes/eyes_host.tscn -- --scene res://main.tscn [--port 0] [--info FILE]
## Leave out --headless to get screenshots. Writes {"port", "token", "pid", "scene"} to --info (default
## user://gv_eyes.json) once listening; the bridge only listens on 127.0.0.1 and needs that token.


func _ready() -> void:
	_start.call_deferred()


func _start() -> void:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var scene: String = GVConfig.arg(args, "--scene", str(ProjectSettings.get_setting("application/run/main_scene", "")))
	if scene.is_empty() or not ResourceLoader.exists(scene):
		printerr("  eyes: scene not found: '%s' (pass --scene res://...)" % scene)
		get_tree().quit(2)
		return
	var server := GVEyesServer.new()
	get_tree().root.add_child(server)
	var code: Error = server.start(int(GVConfig.arg(args, "--port", "0")))
	if code != OK:
		printerr("  eyes: could not listen: %s" % error_string(code))
		get_tree().quit(2)
		return
	var info: String = GVConfig.arg(args, "--info", "user://gv_eyes.json")
	GVReport.write_json(info, {"port": server.port, "token": server.token, "pid": OS.get_process_id(), "scene": scene})
	print("EYES listening on 127.0.0.1:%d (token in %s)" % [server.port, ProjectSettings.globalize_path(info)])
	get_tree().change_scene_to_file(scene)

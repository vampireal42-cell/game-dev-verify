extends GVTool
## Handheld readiness (Steam Deck and other PC handhelds): a 1280x800 (16:10) screen held at arm's length,
## a gamepad and no mouse or keyboard.
##   handheld_stretch      the UI doesn't scale to the screen (stretch mode disabled)               WARN
##   handheld_bars         the 16:10 screen gets black bars (aspect "keep" on a 16:9 base)           NOTE
##   handheld_no_gamepad   an action with keys or mouse but nothing on a gamepad                     FAIL
##   handheld_text_input   a screen with a text field: needs the on-screen keyboard                  NOTE
##   and every UI check (cut text, overlap, font size, focus...) on each screen at that size.
##   gv.sh handheld [CONFIG]
## Config (verify/handheld.json, all optional):
##   {"screens": [{"scene": "res://ui/main_menu.tscn"}], "size": [1280, 800], "min_font_px": 12,
##    "min_contrast": 4.5, "ignore_actions": ["debug_*"],
##    "input_from": "res://other/project.godot" (read [input] from this file instead of the project)}
## Font sizes on a handheld are a choice: 12 px at 1280x800 is a common floor; ask the user.

const InputCheck: GDScript = preload("res://addons/game_dev_verify/input/input_check.gd")


func tool_name() -> String:
	return "handheld"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var size: Array = config.get("size", [1280, 800]) as Array
	var screen := Vector2(float(size[0]), float(size[1]))
	var count: int = 0
	# Stretch settings.
	var mode: String = str(ProjectSettings.get_setting("display/window/stretch/mode", "disabled"))
	var aspect: String = str(ProjectSettings.get_setting("display/window/stretch/aspect", "keep"))
	var base := Vector2(float(ProjectSettings.get_setting("display/window/size/viewport_width", 1152)), float(ProjectSettings.get_setting("display/window/size/viewport_height", 648)))
	count += 1
	lines.append("stretch %s, aspect %s, base %dx%d; screen %dx%d" % [mode, aspect, int(base.x), int(base.y), int(screen.x), int(screen.y)])
	if mode == "disabled":
		findings.append(GVFinding.new("handheld_stretch", GVFinding.WARN, "ui", "display/window/stretch/mode is disabled: a %dx%d UI isn't scaled to the %dx%d screen (canvas_items scales it)" % [int(base.x), int(base.y), int(screen.x), int(screen.y)]))
	elif aspect == "keep" and absf(base.aspect() - screen.aspect()) > 0.01:
		var bars: String = "top and bottom" if base.aspect() > screen.aspect() else "left and right"
		findings.append(GVFinding.new("handheld_bars", GVFinding.NOTE, "ui", "aspect \"keep\" with a %dx%d base: black bars %s on the %dx%d screen (\"expand\" uses the whole screen)" % [int(base.x), int(base.y), bars, int(screen.x), int(screen.y)]))
	# Every action on a gamepad.
	var ignore: Array = config.get("ignore_actions", []) as Array
	var actions: int = 0
	var map: Dictionary = InputCheck.read_actions(str(config.get("input_from", "")), false)
	for a: Variant in map:
		var name: String = str(a)
		if name.begins_with("ui_") or ignore.any(func(p: Variant) -> bool: return name.match(str(p))):
			continue
		var pad: bool = false
		var other: bool = false
		for e: Variant in map[a] as Array:
			pad = pad or e is InputEventJoypadButton or e is InputEventJoypadMotion
			other = other or e is InputEventKey or e is InputEventMouseButton
		if not other and not pad:
			continue
		actions += 1
		if not pad:
			findings.append(GVFinding.new("handheld_no_gamepad", GVFinding.FAIL, "code", "'%s' has nothing on a gamepad: a handheld player can't do it" % name).on(name))
	count += actions
	lines.append("%d action(s) checked for a gamepad binding" % actions)
	# The screens, as the UI check sees them at the handheld's size.
	var screens: Array = config.get("screens", []) as Array
	if not screens.is_empty():
		var ui_cfg: Dictionary = {"screens": screens, "sizes": [size], "min_font_px": float(config.get("min_font_px", 12)),
			"min_contrast": float(config.get("min_contrast", 4.5)), "overlap_share": float(config.get("overlap_share", 0.1)), "gamepad": true}
		var ui := GVUICheck.new(ui_cfg, self)
		await ui.run()
		count += ui.count
		lines.append_array(ui.lines)
		findings.append_array(ui.findings)
		for item: Variant in screens:
			var path: String = str((item as Dictionary).get("scene", ""))
			var packed: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
			if packed == null:
				continue
			var root: Node = packed.instantiate()
			var fields: Array[Node] = root.find_children("*", "LineEdit", true, false) + root.find_children("*", "TextEdit", true, false)
			if not fields.is_empty():
				findings.append(GVFinding.new("handheld_text_input", GVFinding.NOTE, "ui", "%s has %d text field(s) (%s): with no keyboard the player needs the on-screen one (Steam's, or DisplayServer.virtual_keyboard_show)" % [
					path.get_file(), fields.size(), ", ".join(fields.map(func(n: Node) -> String: return str(n.name)))]))
			root.free()
	return {"count": count, "findings": findings, "lines": lines,
		"looked_at": "Looked at the stretch settings, %d action(s) and %d screen(s) at %dx%d." % [actions, screens.size(), int(screen.x), int(screen.y)]}

extends GVTool
## Input map check: gv.sh input [CONFIG]
##   input_missing     code asks for an action the input map doesn't have (it never fires)     FAIL
##   input_unbound     an action with no key, button or axis                                     FAIL
##   input_shared      one key or button on two actions that are live at the same time           WARN
##   input_no_gamepad  an action with keys but nothing on a gamepad                              WARN
##   input_no_keys     an action only a gamepad can press                                        WARN
##   input_unused      an action no code or scene mentions                                       NOTE
##   input_no_remap    nothing in the code changes the input map: players can't rebind keys      WARN
## Config (verify/input.json, all optional):
##   {"scan": ["res://"], "skip": ["res://addons"], "gamepad": true, "keyboard": true, "remap": true,
##    "contexts": [["menu_*"], ["move_*", "jump", "fire"]]   actions in different contexts may share keys,
##    "allow_shared": [["fire", "ui_accept"]], "ignore": ["debug_*"], "include_ui": false,
##    "input_from": "res://other/project.godot"   read [input] from this file instead of the project}

const USE := "(?:is_action_pressed|is_action_just_pressed|is_action_just_released|is_action_released|is_action|get_action_strength|get_action_raw_strength|action_press|action_release|get_axis|get_vector|has_action|action_get_events|action_erase_events|action_add_event)\\s*\\(([^)]*)\\)"


func tool_name() -> String:
	return "input"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var actions: Dictionary = read_actions(str(config.get("input_from", "")), bool(config.get("include_ui", false)))
	var scan: PackedStringArray = PackedStringArray(config.get("scan", ["res://"]) as Array)
	var skip: PackedStringArray = PackedStringArray(config.get("skip", ["res://addons"]) as Array)
	var texts: Dictionary = {}
	for path: String in GVTool.files(scan, PackedStringArray(["*.gd", "*.tscn", "*.cs"]), skip):
		texts[path] = FileAccess.get_file_as_string(path)
	var findings: Array[GVFinding] = check(actions, texts, config)
	var lines: PackedStringArray = ["%d action(s), %d file(s) scanned" % [actions.size(), texts.size()]]
	return {"count": actions.size(), "findings": findings, "lines": lines,
		"looked_at": "Looked at %d action(s) and %d file(s)." % [actions.size(), texts.size()]}


## action name -> Array of InputEvents, from the running project or from `from` (a project.godot-like file).
static func read_actions(from: String, include_ui: bool) -> Dictionary:
	var out: Dictionary = {}
	if not from.is_empty():
		var cfg := ConfigFile.new()
		if cfg.load(from) == OK and cfg.has_section("input"):
			for key: String in cfg.get_section_keys("input"):
				out[key] = ((cfg.get_value("input", key, {}) as Dictionary).get("events", []) as Array).duplicate()
		return out
	for a: StringName in InputMap.get_actions():
		if include_ui or not str(a).begins_with("ui_"):
			out[str(a)] = InputMap.action_get_events(a)
	return out


static func event_text(e: InputEvent) -> String:
	if e is InputEventKey:
		var k := e as InputEventKey
		var code: Key = k.physical_keycode if k.physical_keycode != KEY_NONE else k.keycode
		return "key " + OS.get_keycode_string(code)
	if e is InputEventMouseButton:
		return "mouse button %d" % (e as InputEventMouseButton).button_index
	if e is InputEventJoypadButton:
		return "gamepad button %d" % (e as InputEventJoypadButton).button_index
	if e is InputEventJoypadMotion:
		var m := e as InputEventJoypadMotion
		return "gamepad axis %d%s" % [m.axis, "+" if m.axis_value > 0 else "-"]
	return e.get_class()


static func _context(name: String, contexts: Array) -> int:
	for i: int in contexts.size():
		if GVAnimCheck._any_match(name, contexts[i] as Array):
			return i
	return -1


static func check(actions: Dictionary, texts: Dictionary, cfg: Dictionary) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	var ignore: Array = cfg.get("ignore", []) as Array
	var contexts: Array = cfg.get("contexts", []) as Array
	var allowed: Array = cfg.get("allow_shared", []) as Array
	# Actions the code asks for.
	var used: Dictionary = {}
	var use := RegEx.create_from_string(USE)
	var quoted := RegEx.create_from_string("[&]?\"([A-Za-z0-9_\\.]+)\"")
	var remaps: bool = false
	for path: Variant in texts:
		var text: String = texts[path]
		remaps = remaps or text.contains("action_erase_event") or text.contains("action_add_event") or text.contains("load_from_project_settings")
		for m: RegExMatch in use.search_all(text):
			for q: RegExMatch in quoted.search_all(m.get_string(1)):
				var a: String = q.get_string(1)
				if not used.has(a):
					used[a] = "%s:%d" % [path, text.substr(0, m.get_start()).count("\n") + 1]
	for a: Variant in used:
		var name: String = str(a)
		if not actions.has(name) and not name.begins_with("ui_") and not GVAnimCheck._any_match(name, ignore):
			out.append(GVFinding.new("input_missing", GVFinding.FAIL, "code", "%s asks for the action '%s', which the input map doesn't have: it never fires" % [used[a], name]).on(str(used[a]).get_slice(":", 0)))
	var owner: Dictionary = {}
	for a: Variant in actions:
		var name: String = str(a)
		if GVAnimCheck._any_match(name, ignore):
			continue
		var events: Array = actions[a] as Array
		var pad: bool = false
		var keys: bool = false
		for e: Variant in events:
			pad = pad or e is InputEventJoypadButton or e is InputEventJoypadMotion
			keys = keys or e is InputEventKey or e is InputEventMouseButton
			if not e is InputEvent:
				continue
			var what: String = event_text(e as InputEvent)
			for other: Variant in owner.get(what, []) as Array:
				var o: String = str(other)
				var pair_ok: bool = false
				for pair: Variant in allowed:
					pair_ok = pair_ok or ((pair as Array).has(name) and (pair as Array).has(o))
				var ca: int = _context(name, contexts)
				var cb: int = _context(o, contexts)
				if not pair_ok and (ca < 0 or cb < 0 or ca == cb):
					out.append(GVFinding.new("input_shared", GVFinding.WARN, "code", "%s is on both '%s' and '%s': one press does both (say they're in different contexts, or allow_shared, if that's meant)" % [what, o, name]).on(name))
			owner[what] = (owner.get(what, []) as Array) + [name]
		if events.is_empty():
			out.append(GVFinding.new("input_unbound", GVFinding.FAIL, "code", "'%s' has no key, button or axis: the player can't do it" % name).on(name))
			continue
		if keys and not pad and bool(cfg.get("gamepad", true)):
			out.append(GVFinding.new("input_no_gamepad", GVFinding.WARN, "code", "'%s' has nothing on a gamepad" % name).on(name))
		if pad and not keys and bool(cfg.get("keyboard", true)):
			out.append(GVFinding.new("input_no_keys", GVFinding.WARN, "code", "'%s' has nothing on the keyboard or mouse" % name).on(name))
		if not used.has(name) and not _mentioned(name, texts):
			out.append(GVFinding.new("input_unused", GVFinding.NOTE, "code", "'%s' isn't mentioned in any script or scene" % name).on(name))
	if bool(cfg.get("remap", true)) and not remaps and not actions.is_empty():
		out.append(GVFinding.new("input_no_remap", GVFinding.WARN, "code", "nothing changes the input map at run time (InputMap.action_erase_events / action_add_event): players can't rebind keys, which many players need"))
	return out


static func _mentioned(name: String, texts: Dictionary) -> bool:
	for path: Variant in texts:
		if (texts[path] as String).contains("\"%s\"" % name):
			return true
	return false

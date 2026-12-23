class_name GVConfig
extends RefCounted
## Reading the JSON configs and command-line arguments the tools share.


## Reads a JSON object from a file. On any problem returns {} and appends the reason to `errors`.
static func load_json(path: String, errors: PackedStringArray) -> Dictionary:
	if not FileAccess.file_exists(path):
		errors.append("config not found: %s" % path)
		return {}
	var text: String = FileAccess.get_file_as_string(path)
	var json := JSON.new()
	if json.parse(text) != OK:
		errors.append("%s:%d: %s" % [path, json.get_error_line(), json.get_error_message()])
		return {}
	if typeof(json.data) != TYPE_DICTIONARY:
		errors.append("%s: the top level must be an object { ... }" % path)
		return {}
	return json.data as Dictionary


## A Vector3 from a JSON array [x, y, z] (missing parts are 0).
static func vec3(value: Variant) -> Vector3:
	var items: Array = value as Array if value is Array else []
	return Vector3(_num(items, 0), _num(items, 1), _num(items, 2))


## A rect on the ground from [x0, z0, x1, z1] (any corner order): position = min corner, size >= 0.
static func ground_rect(value: Variant) -> Rect2:
	var items: Array = value as Array if value is Array else []
	var a := Vector2(_num(items, 0), _num(items, 1))
	var b := Vector2(_num(items, 2), _num(items, 3))
	return Rect2(a.min(b), (b - a).abs())


## An AABB from {"min": [x, y, z], "max": [x, y, z]}.
static func aabb(value: Variant) -> AABB:
	var d: Dictionary = value as Dictionary if value is Dictionary else {}
	var low: Vector3 = vec3(d.get("min", []))
	var high: Vector3 = vec3(d.get("max", []))
	return AABB(low.min(high), (high - low).abs())


## The rule for a name: an exact key first, then the first glob key (String.match: * and ?) that
## matches, in the order they appear in the file. {} if none.
static func rule_for(rules: Dictionary, item_name: String) -> Dictionary:
	if rules.has(item_name):
		return rules[item_name] as Dictionary
	for key: Variant in rules:
		var pattern: String = str(key)
		if (pattern.contains("*") or pattern.contains("?")) and item_name.match(pattern):
			return rules[key] as Dictionary
	return {}


## A flag's value from the user arguments (after "--"): --flag value. `fallback` if missing.
static func arg(args: PackedStringArray, flag: String, fallback: String = "") -> String:
	var at: int = args.find(flag)
	return args[at + 1] if at >= 0 and at + 1 < args.size() else fallback


## Every value of a flag that may repeat: --skip a --skip b. Values may also be comma-separated.
static func arg_list(args: PackedStringArray, flag: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for i: int in args.size() - 1:
		if args[i] == flag:
			for part: String in args[i + 1].split(",", false):
				out.append(part.strip_edges())
	return out


static func _num(items: Array, index: int) -> float:
	return float(items[index]) if index < items.size() else 0.0


static var _vocabulary: Dictionary = {}

## Settings whose keys are names the user picks (bones, body sizes, owners, file patterns, categories):
## their keys aren't checked. Under the deep ones (node paths, then property names) nothing is.
const NAME_MAPS: PackedStringArray = ["radii", "bodies", "owners", "rules", "types", "categories", "bus_for",
	"budgets", "per_clip", "loudness", "targets", "aliases", "groups_by", "areas_by", "do", "fields", "expect"]
const NAME_MAPS_DEEP: PackedStringArray = ["change", "track", "values", "expect_values", "args"]


## Every quoted snake_case string in the addon's scripts and in core/*.py, comments left out: the keys
## a config can use.
static func vocabulary() -> Dictionary:
	if not _vocabulary.is_empty():
		return _vocabulary
	var quoted := RegEx.create_from_string("\"([a-z][a-z0-9_]*)\"")
	var paths: PackedStringArray = GVTool.files(PackedStringArray(["res://addons/game_dev_verify"]), PackedStringArray(["*.gd"]))
	for dir: String in ["res://core", "res://tools/core"]:
		if DirAccess.dir_exists_absolute(dir):
			paths.append_array(GVTool.files(PackedStringArray([dir]), PackedStringArray(["*.py"])))
	for path: String in paths:
		for line: String in FileAccess.get_file_as_string(path).split("\n"):
			var code: String = line.strip_edges()
			if code.begins_with("#"):
				continue
			for m: RegExMatch in quoted.search_all(code):
				_vocabulary[m.get_string(1)] = true
	return _vocabulary


## Keys in `config` that no script reads but that are a letter or two from one that does: almost surely
## typos. Names the user picks are left alone (NAME_MAPS, and anything far from every key).
## Returns "where: 'key' isn't a setting (did you mean 'other'?)" lines.
static func typos(config: Variant, where: String = "", vocab: Dictionary = {}) -> PackedStringArray:
	if vocab.is_empty():
		vocab = vocabulary()
	var out: PackedStringArray = []
	if config is Dictionary:
		for k: Variant in config as Dictionary:
			var key: String = str(k)
			var at: String = key if where.is_empty() else where + "." + key
			if not key.begins_with("_") and not vocab.has(key) and key == key.to_lower() and key.length() >= 4:
				var best: String = ""
				var best_d: int = 3
				for word: Variant in vocab:
					var w: String = str(word)
					if absi(w.length() - key.length()) < best_d:
						var d: int = edit_distance(key, w)
						if d < best_d:
							best_d = d
							best = w
				if not best.is_empty() and best_d <= (1 if key.length() < 8 else 2):
					out.append("%s: '%s' isn't a setting (did you mean '%s'?)" % [at if not where.is_empty() else "config", key, best])
			var value: Variant = (config as Dictionary)[k]
			if NAME_MAPS_DEEP.has(key):
				continue
			if NAME_MAPS.has(key) and value is Dictionary:
				for name: Variant in value as Dictionary:
					out.append_array(typos((value as Dictionary)[name], "%s.%s" % [at, name], vocab))
				continue
			out.append_array(typos(value, at, vocab))
	elif config is Array:
		for i: int in (config as Array).size():
			out.append_array(typos((config as Array)[i], "%s[%d]" % [where, i], vocab))
	return out


## Edit distance with a swap of two neighbours counting as one edit ("max_gpa" -> "max_gap" is 1).
static func edit_distance(a: String, b: String) -> int:
	var rows: Array[PackedInt32Array] = []
	for i: int in a.length() + 1:
		var row := PackedInt32Array()
		row.resize(b.length() + 1)
		row[0] = i
		rows.append(row)
	for j: int in b.length() + 1:
		rows[0][j] = j
	for i: int in range(1, a.length() + 1):
		for j: int in range(1, b.length() + 1):
			var cost: int = 0 if a[i - 1] == b[j - 1] else 1
			var best: int = mini(mini(rows[i - 1][j] + 1, rows[i][j - 1] + 1), rows[i - 1][j - 1] + cost)
			if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
				best = mini(best, rows[i - 2][j - 2] + 1)
			rows[i][j] = best
	return rows[a.length()][b.length()]

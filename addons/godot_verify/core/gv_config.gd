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

class_name GVDataCheck
extends RefCounted
## Checks game data resources (.tres/.res) against rules, and lays every value side by side so balance
## can be read at a glance. Config:
##   "sets": [{"name": "items", "files": ["res://data/items/*.tres"], "class": "ItemData",
##             "fields": {"weight": {"min": 0, "max": 50}, "title": {"required": true},
##                        "scene": {"exists": true}, "kind": {"one_of": ["tool", "food"]}},
##             "unique": ["id"], "table": ["id", "weight", "kind"]}]
## "class" is a script class_name or an engine class; files of another class are skipped.

var findings: Array[GVFinding] = []
var tables: PackedStringArray = []
var count: int = 0


func check(config: Dictionary) -> void:
	for item: Variant in config.get("sets", []) as Array:
		check_set(item as Dictionary)


func check_set(spec: Dictionary) -> void:
	var set_name: String = str(spec.get("name", "data"))
	var paths: PackedStringArray = []
	for glob: Variant in spec.get("files", []) as Array:
		var g: String = str(glob)
		var root: String = g.get_slice("*", 0).get_base_dir() if g.contains("*") else g.get_base_dir()
		for path: String in GVTool.files(PackedStringArray([root]), ["*.tres", "*.res"]):
			if GVTool.matches(path, [g]) and not paths.has(path):
				paths.append(path)
	var fields: Dictionary = spec.get("fields", {}) as Dictionary
	var unique: Array = spec.get("unique", []) as Array
	var seen: Dictionary = {}
	var rows: Array[Array] = []
	var columns: Array = spec.get("table", fields.keys()) as Array
	for path: String in paths:
		var res: Resource = ResourceLoader.load(path)
		if res == null or not _is_class(res, str(spec.get("class", ""))):
			continue
		count += 1
		var where: String = "%s: %s" % [set_name, path.get_file()]
		for field: Variant in fields:
			var rule: Dictionary = fields[field] as Dictionary
			var name: String = str(field)
			if not _has_property(res, name):
				findings.append(GVFinding.new("data_field", GVFinding.FAIL, "data", "%s has no field '%s'" % [where, name]))
				continue
			var value: Variant = res.get(name)
			if bool(rule.get("required", false)) and _empty(value):
				findings.append(GVFinding.new("data_required", GVFinding.FAIL, "data", "%s: %s is empty" % [where, name]))
			if (rule.has("min") or rule.has("max")) and (value is int or value is float):
				var v: float = float(value)
				if rule.has("min") and v < float(rule["min"]) or rule.has("max") and v > float(rule["max"]):
					findings.append(GVFinding.new("data_range", GVFinding.FAIL, "data", "%s: %s = %s, outside %s..%s" % [where, name, _cell(value), _cell(rule.get("min", "-")), _cell(rule.get("max", "-"))]))
			if rule.has("one_of") and not (rule["one_of"] as Array).has(value):
				findings.append(GVFinding.new("data_value", GVFinding.FAIL, "data", "%s: %s = %s, not one of %s" % [where, name, value, rule["one_of"]]))
			if bool(rule.get("exists", false)) and not _empty(value):
				if value is String and not ResourceLoader.exists(str(value)):
					findings.append(GVFinding.new("data_missing", GVFinding.FAIL, "data", "%s: %s points at %s, which doesn't exist" % [where, name, value]))
		for key: Variant in unique:
			var value: Variant = res.get(str(key))
			var tag: String = "%s=%s" % [key, value]
			if seen.has(tag):
				findings.append(GVFinding.new("data_unique", GVFinding.FAIL, "data", "%s: %s is also used by %s" % [where, tag, seen[tag]]))
			else:
				seen[tag] = path.get_file()
		var row: Array = [path.get_file().get_basename()]
		for column: Variant in columns:
			row.append(res.get(str(column)) if _has_property(res, str(column)) else "-")
		rows.append(row)
	if rows.is_empty():
		return
	tables.append("%s (%d)" % [set_name, rows.size()])
	var header: PackedStringArray = ["file"]
	for c: Variant in columns:
		header.append(str(c))
	tables.append("| " + " | ".join(header) + " |")
	for row: Array in rows:
		var cells: PackedStringArray = []
		for cell: Variant in row:
			cells.append(_cell(cell))
		tables.append("| " + " | ".join(cells) + " |")


static func _cell(value: Variant) -> String:
	if value is Resource:
		return (value as Resource).resource_path.get_file() if not (value as Resource).resource_path.is_empty() else "(inline)"
	if value is float:
		var v: float = float(value)
		return str(int(v)) if is_equal_approx(v, roundf(v)) and absf(v) < 1e9 else str(snappedf(v, 0.001))
	return str(value)


static func _is_class(res: Resource, cls: String) -> bool:
	if cls.is_empty():
		return true
	var script := res.get_script() as Script
	while script != null:
		if script.get_global_name() == cls:
			return true
		script = script.get_base_script()
	return res.is_class(cls)


static func _has_property(obj: Object, name: String) -> bool:
	for prop: Dictionary in obj.get_property_list():
		if str(prop["name"]) == name:
			return true
	return false


static func _empty(value: Variant) -> bool:
	if value == null:
		return true
	if value is String or value is StringName:
		return str(value).strip_edges().is_empty()
	if value is Array or value is Dictionary or value is PackedStringArray:
		return value.is_empty()
	return false

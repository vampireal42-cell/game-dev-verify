class_name GVFinding
extends RefCounted
## One thing a check found: which check, how bad, who fixes it, and what exactly (with numbers).

const FAIL: String = "fail"
const WARN: String = "warn"
const NOTE: String = "note"

## The check's id, e.g. "cover_gap".
var check: String
## FAIL, WARN or NOTE.
var level: String
## Who fixes it (from the config's "fixers"), e.g. "layout", "art", "generator".
var fixer: String
var text: String
## Where it is, if it has a place (world space). has_place is false otherwise.
var place: Vector3
var has_place: bool
## The node it is about, as a path from its scene's root ("" if none): the editor dock selects it.
var node: String = ""


func _init(check_id: String, finding_level: String, who: String, what: String) -> void:
	check = check_id
	level = finding_level
	fixer = who
	text = what


## Sets the place and returns self, so it chains: GVFinding.new(...).at(point).
func at(point: Vector3) -> GVFinding:
	place = point
	has_place = true
	return self


## Sets the node path and returns self: GVFinding.new(...).on("Menu/Play").
func on(node_path: String) -> GVFinding:
	node = node_path
	return self


func to_dict() -> Dictionary:
	var out: Dictionary = {"check": check, "level": level, "fixer": fixer, "text": text}
	if not node.is_empty():
		out["node"] = node
	if has_place:
		out["at"] = [snappedf(place.x, 0.01), snappedf(place.y, 0.01), snappedf(place.z, 0.01)]
	return out


func _to_string() -> String:
	return "[%s] %s (%s): %s" % [level, check, fixer, text]

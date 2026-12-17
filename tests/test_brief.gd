extends GVTest
## Grading a design brief: parsing tags, grading from runs, "exists", and one real run.


func test_parse() -> void:
	var items: Array[Dictionary] = GVBrief.parse("""# Title

Some prose that wraps
onto a second line.

- Doors fit <!-- gv: level res://v/level.json | check=door_clearance | text=Door_A -->
1. Fun to play
- [ ] Has a pause menu <!-- gv: exists res://ui/pause.tscn -->

```
- not a line, it's code
```
| a | table |
""")
	assert_eq(items.size(), 3, "list items only: %s" % [items])
	assert_eq(items[0]["text"], "Doors fit")
	assert_eq(items[0]["tool"], "level")
	assert_eq(items[0]["args"], PackedStringArray(["res://v/level.json"]))
	assert_eq(items[0]["filters"], {"check": "door_clearance", "text": "Door_A"})
	assert_eq(items[0]["line"], 6)
	assert_eq(items[1]["text"], "Fun to play")
	assert_eq(items[1]["tool"], "")
	assert_eq(items[2]["text"], "Has a pause menu")


func test_grade_from_runs() -> void:
	var run: Dictionary = {"code": 1, "count": 3, "error": "", "findings": [
		{"check": "door_clearance", "level": "fail", "text": "Door_A: player stops 0.2 m in"},
		{"check": "cover_gap", "level": "warn", "text": "long open stretch"}]}
	var broken: Dictionary = {"tool": "level", "filters": {"check": "door_*", "text": "door_a"}}
	GVBrief.grade_item(broken, run)
	assert_eq(broken["grade"], "broken")
	assert_true(str(broken["why"]).contains("Door_A: player stops"))
	var other: Dictionary = {"tool": "level", "filters": {"check": "reach"}}
	GVBrief.grade_item(other, run)
	assert_eq(other["grade"], "built", "findings for other lines don't break this one")
	var warn_ok: Dictionary = {"tool": "level", "filters": {"check": "cover_gap"}}
	GVBrief.grade_item(warn_ok, run)
	assert_eq(warn_ok["grade"], "built", "warnings count only with level=warn")
	var warn: Dictionary = {"tool": "level", "filters": {"check": "cover_gap", "level": "warn"}}
	GVBrief.grade_item(warn, run)
	assert_eq(warn["grade"], "broken")
	var nothing: Dictionary = {"tool": "level", "filters": {}}
	GVBrief.grade_item(nothing, {"code": 2, "count": 0, "error": "", "findings": []})
	assert_eq(nothing["grade"], "missing", "a check that looked at nothing proves nothing")


func test_exists() -> void:
	var brief := GVBrief.new()
	brief.items = GVBrief.parse("""- a <!-- gv: exists res://examples/ui/menu.tscn::Credits -->
- b <!-- gv: exists res://examples/ui/menu.tscn::Nope -->
- c <!-- gv: exists res://examples/ui/nope.tscn -->
- d <!-- gv: nonsense x -->
""")
	brief.run_all(60)
	brief.grade()
	assert_eq(brief.items.map(func(i: Dictionary) -> String: return str(i["grade"])), ["built", "missing", "missing", "missing"])
	assert_true(str(brief.items[3]["why"]).contains("no check called 'nonsense'"))


func test_every_tool_scene_exists() -> void:
	for tool: String in GVBrief.TOOLS:
		var target: String = str((GVBrief.TOOLS[tool] as Array)[0])
		if target.begins_with("core:"):
			assert_true(FileAccess.file_exists("res://core/" + target.trim_prefix("core:")), "%s -> core/%s" % [tool, target])
			continue
		var scene: String = GVBrief.ADDON + target
		assert_true(ResourceLoader.exists(scene), "%s -> %s" % [tool, scene])


func test_real_run() -> void:
	var brief := GVBrief.new()
	brief.items = GVBrief.parse("""- no invisible walls <!-- gv: tiles res://examples/tileset/tiles.json | check=tile_invisible -->
- solid tiles collide <!-- gv: tiles res://examples/tileset/tiles.json | check=tile_nothing_here -->
""")
	brief.run_all(120, "user://tests/brief")
	brief.grade()
	assert_eq(brief.runs.size(), 1, "the same check runs once for both lines")
	assert_eq(brief.items[0]["grade"], "broken")
	assert_true(str(brief.items[0]["why"]).contains("tile 3:0"))
	assert_eq(brief.items[1]["grade"], "built")

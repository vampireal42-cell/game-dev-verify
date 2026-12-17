extends GVTest
## Touch targets in the UI check: size at the screen's dpi, crowding, and no gamepad checks when off.


func test_rect_gap() -> void:
	assert_eq(GVUICheck.rect_gap(Rect2(0, 0, 10, 10), Rect2(14, 0, 10, 10)), 4.0)
	assert_eq(GVUICheck.rect_gap(Rect2(0, 0, 10, 10), Rect2(5, 5, 10, 10)), 0.0, "overlapping")
	assert_true(absf(GVUICheck.rect_gap(Rect2(0, 0, 10, 10), Rect2(13, 14, 5, 5)) - 5.0) < 0.001, "corner to corner")


func test_phone_buttons() -> void:
	var cfg: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://examples/ui/touch.json"))
	var ui := GVUICheck.new(cfg, stage)
	await ui.run()
	var by: Dictionary = {}
	for f: GVFinding in ui.findings:
		by[f.check] = int(by.get(f.check, 0)) + 1
	assert_eq(int(by.get("touch_small", 0)), 2, "Share and Like, not Play: %s" % [by])
	assert_eq(int(by.get("touch_crowded", 0)), 1)
	assert_false(by.has("focus_start"), "gamepad: false skips focus checks")

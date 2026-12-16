extends GVTest
## The UI check on the example menu: a centred button column that's fine, and one problem of each kind.


func _texts(checker: GVUICheck, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in checker.findings:
		if f.check == check:
			out.append(f.text)
	return out


func _run(overrides: Dictionary = {}) -> GVUICheck:
	var errors: PackedStringArray = []
	var config: Dictionary = GVConfig.load_json("res://examples/ui/ui.json", errors)
	config.merge(overrides, true)
	var checker := GVUICheck.new(config, stage)
	await checker.run()
	return checker


func test_menu_findings() -> void:
	var c: GVUICheck = await _run()
	assert_any_contains(_texts(c, "offscreen"), "menu.tscn @ 1280x720: Menu/Credits is partly off-screen")
	assert_none_contains(_texts(c, "offscreen"), "@ 1920x1080", "fits at 1080p")
	assert_any_contains(_texts(c, "text_cut"), "Menu/Tip cuts its text off: \"Hold the button")
	assert_any_contains(_texts(c, "overlap"), "Menu/Score and Menu/Lives overlap")
	assert_any_contains(_texts(c, "font_size"), "Menu/FinePrint's text is 10 px tall")
	assert_any_contains(_texts(c, "contrast"), "Menu/FinePrint's text contrast is 1.")
	assert_any_contains(_texts(c, "focus_unreachable"), "Menu/Secret can't be reached")
	assert_none_contains(_texts(c, "focus_unreachable"), "Credits", "Quit leads right to Credits")
	assert_eq(_texts(c, "focus_start"), PackedStringArray(), "Play grabs focus")
	var all: PackedStringArray = []
	for f: GVFinding in c.findings:
		if not f.check.begins_with("pseudo") and f.check != "focus_unreachable":
			all.append(f.text)
	assert_none_contains(all, "Box/", "the centred column is fine")


func test_longer_text() -> void:
	var c: GVUICheck = await _run()
	assert_any_contains(_texts(c, "pseudo_text_cut"), "@ 1280x720 (longer text): Menu/Tip")
	assert_any_contains(c.lines, "(longer text)")


func test_contrast_and_canvas() -> void:
	assert_almost(GVUICheck.contrast(Color.BLACK, Color.WHITE), 21.0, 0.01)
	assert_almost(GVUICheck.contrast(Color.WHITE, Color.WHITE), 1.0, 0.01)
	var c: Dictionary = GVUICheck.canvas_for(Vector2(1280, 720))
	assert_eq(c["canvas"], Vector2(1280, 720), "stretch disabled in this project: the canvas is the window")

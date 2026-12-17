extends GVTest
## Accessibility: colour pairs under colour-blind views, subtitle timing.

const A11y: GDScript = preload("res://addons/godot_verify/a11y/a11y_check.gd")


func test_red_green_teams_fail_blue_orange_pass() -> void:
	assert_eq(A11y.check_colors("teams", ["#c83c32", "#3c9a3c"], 15.0).size(), 1)
	assert_eq(A11y.check_colors("markers", ["#1f5fbf", "#f0a020"], 15.0).size(), 0)
	assert_eq(A11y.check_colors("same", ["#808080", "#828282"], 15.0)[0].text.contains("to everyone"), true)


func test_simulation_keeps_greys() -> void:
	var g := Color(0.5, 0.5, 0.5)
	for kind: String in ["deuteranopia", "protanopia", "tritanopia"]:
		assert_true(A11y.delta(g, A11y.simulate(g, kind)) < 1.0, kind)


func test_subtitles() -> void:
	var subs: Array[Dictionary] = A11y.read_subtitles("res://examples/a11y/intro.srt")
	assert_eq(subs.size(), 4)
	assert_almost(float(subs[1]["start"]), 3.6, 0.001)
	var checks: PackedStringArray = []
	for f: GVFinding in A11y.check_subtitles("intro", subs, {}):
		checks.append("%s#%s" % [f.check, f.text.get_slice("#", 1).get_slice(" ", 0)])
	checks.sort()
	assert_eq(checks, PackedStringArray(["a11y_sub_fast#2", "a11y_sub_fast#4", "a11y_sub_long#2", "a11y_sub_long#4", "a11y_sub_overlap#3", "a11y_sub_short#2"]))

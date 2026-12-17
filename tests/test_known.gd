extends GVTest
## Known findings: accepted ones become notes with --new; new places and new kinds still count.

const TOOL: String = "test_known_tool"


func _f(check: String, node: String, text: String) -> GVFinding:
	return GVFinding.new(check, GVFinding.FAIL, "level", text).on(node)


func test_known_findings_become_notes() -> void:
	var today: Array[GVFinding] = [_f("door_clearance", "Door_A", "the player stops 0.2 m into the doorway"),
		_f("cover_gap", "Yard", "20.0 m without cover")]
	assert_eq(GVReport.save_known(TOOL, today), 2)
	var later: Array[GVFinding] = [_f("door_clearance", "Door_A", "the player stops 0.3 m into the doorway"),
		_f("door_clearance", "Door_B", "the player stops 0.2 m into the doorway"),
		_f("one_way_out", "Store", "one way out")]
	assert_eq(GVReport.apply_known(TOOL, later), 1, "same check, same node, other numbers: known")
	assert_eq(later[0].level, GVFinding.NOTE)
	assert_true(later[0].text.begins_with("known (fail): "))
	assert_eq(later[1].level, GVFinding.FAIL, "the same problem at another door is new")
	assert_eq(later[2].level, GVFinding.FAIL, "a new kind of problem is new")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(GVReport.known_path(TOOL)))


func test_no_known_file_changes_nothing() -> void:
	var f: Array[GVFinding] = [_f("x", "", "y")]
	assert_eq(GVReport.apply_known("nothing_saved_here", f), 0)
	assert_eq(f[0].level, GVFinding.FAIL)


func test_key_matches_core_python() -> void:
	# tests/core/test_findings.py asserts the same string: both sides must agree.
	assert_eq(GVReport.known_key(_f("door_clearance", "Door_A", "the player stops 0.2 m into the doorway, -3,5 deep")),
		"door_clearance|Door_A|the player stops # m into the doorway, # deep")

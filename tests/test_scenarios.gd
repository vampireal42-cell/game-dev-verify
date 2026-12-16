extends GVTest
## The scenario runner (real processes: four tiny fixture scenes), the history file and the
## flakiness classifier.

const FIXTURES: String = "res://tests/fixtures/scenarios"


func _row(run: String, commit: String, test: String, outcome: String, detail: String = "") -> Dictionary:
	return {"run": run, "commit": commit, "test": test, "outcome": outcome, "detail": detail}


func _kinds(report: Dictionary) -> Dictionary[String, Dictionary]:
	var out: Dictionary[String, Dictionary] = {}
	for item: Variant in report["tests"] as Array:
		out[str((item as Dictionary)["test"])] = item as Dictionary
	return out


func test_runner_outcomes() -> void:
	var scenes: PackedStringArray = GVScenarioRunner.find([FIXTURES])
	assert_eq(scenes.size(), 4)
	var runner := GVScenarioRunner.new(stage)
	var rows: Array[Dictionary] = await runner.run(scenes, 4, 4.0, true)
	var by_test: Dictionary[String, Dictionary] = {}
	for row: Dictionary in rows:
		by_test[str(row["test"])] = row
	assert_eq(by_test["pass_scenario"]["outcome"], GVHistory.PASS)
	assert_eq(by_test["fail_scenario"]["outcome"], GVHistory.FAIL)
	assert_any_contains(PackedStringArray([str(by_test["fail_scenario"]["detail"])]), "FAIL the door never opened", "the failure line is kept")
	assert_eq(by_test["flaky_scenario"]["outcome"], GVHistory.RETRY, "passed only on the retry")
	assert_eq(by_test["hang_scenario"]["outcome"], GVHistory.TIMEOUT, "stopped at the limit")
	assert_true(FileAccess.file_exists(str(by_test["fail_scenario"]["log"])), "a failing scene's log is kept")


func test_runner_without_retry() -> void:
	var runner := GVScenarioRunner.new(stage)
	var rows: Array[Dictionary] = await runner.run(GVScenarioRunner.find([FIXTURES], "flaky"), 1, 4.0, false)
	assert_eq(rows.size(), 1)
	assert_eq(rows[0]["outcome"], GVHistory.FAIL, "no retry: the first failure is final")


func test_history_round_trip() -> void:
	var path: String = "user://test_history/results.tsv"
	DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	assert_eq(GVHistory.read(path), [] as Array[Dictionary], "no file, no rows")
	var rows: Array[Dictionary] = [{"test": "a", "outcome": GVHistory.PASS, "detail": ""}, {"test": "b", "outcome": GVHistory.FAIL, "detail": "tab\there\nnewline"}]
	assert_true(GVHistory.append(path, "run1", "abc123", rows))
	assert_true(GVHistory.append(path, "run2", "abc123+dirty", rows))
	var back: Array[Dictionary] = GVHistory.read(path)
	assert_eq(back.size(), 4)
	assert_eq(back[1]["detail"], "tab here newline", "tabs and newlines can't break the file")
	assert_eq(back[3]["commit"], "abc123+dirty")


func test_flaky_kinds() -> void:
	var rows: Array[Dictionary] = []
	for i: int in 3:
		var run: String = "r%d" % i
		rows.append(_row(run, "c1", "steady", GVHistory.PASS))
		rows.append(_row(run, "c1", "retry", GVHistory.RETRY if i == 1 else GVHistory.PASS, "first try: FAIL late" if i == 1 else ""))
		rows.append(_row(run, "c1", "same_commit", GVHistory.FAIL if i == 0 else GVHistory.PASS, "FAIL x" if i == 0 else ""))
		rows.append(_row(run, "c1+dirty", "dirty_mix", GVHistory.FAIL if i == 0 else GVHistory.PASS))
		rows.append(_row(run, "c%d" % (i + 1), "fixed", GVHistory.FAIL if i == 0 else GVHistory.PASS))
		rows.append(_row(run, "c1", "broken", GVHistory.FAIL, "FAIL always"))
	var report: Dictionary = GVFlaky.classify(rows)
	var kinds: Dictionary[String, Dictionary] = _kinds(report)
	assert_eq(kinds["steady"]["kind"], GVFlaky.STABLE)
	assert_eq(kinds["retry"]["kind"], GVFlaky.PROVEN)
	assert_eq(kinds["same_commit"]["kind"], GVFlaky.PROVEN, "passed and failed on one clean commit")
	assert_eq(kinds["dirty_mix"]["kind"], GVFlaky.FIXED, "uncommitted changes don't count as the same code")
	assert_eq(kinds["fixed"]["kind"], GVFlaky.FIXED)
	assert_any_contains(PackedStringArray([str(kinds["fixed"]["why"])]), "from commit c2")
	assert_eq(kinds["broken"]["kind"], GVFlaky.FAILING)
	assert_false(bool(kinds["retry"]["suspected"]), "3 runs: not just suspected")
	assert_eq(report["verdict"], "FLAKY")
	assert_eq(report["runs"], 3)
	assert_eq((report["tests"] as Array)[0]["kind"], GVFlaky.PROVEN, "flaky ones listed first")


func test_flaky_verdicts_need_runs() -> void:
	assert_eq(GVFlaky.classify([] as Array[Dictionary])["verdict"], "NOT ASSESSED", "no history is not stable")
	var two: Array[Dictionary] = [_row("r1", "c1", "a", GVHistory.PASS), _row("r2", "c1", "a", GVHistory.PASS)]
	assert_eq(GVFlaky.classify(two)["verdict"], "NOT ASSESSED", "two clean runs are not enough")
	var three: Array[Dictionary] = two.duplicate()
	three.append(_row("r3", "c1", "a", GVHistory.PASS))
	assert_eq(GVFlaky.classify(three)["verdict"], "STABLE")
	var early: Array[Dictionary] = [_row("r1", "c1", "a", GVHistory.RETRY)]
	var report: Dictionary = GVFlaky.classify(early)
	assert_true(bool(_kinds(report)["a"]["suspected"]), "one run: only suspected")
	assert_any_contains(GVFlaky.lines(report), "suspected flaky")
	assert_eq(GVFlaky.classify(three, "zzz")["verdict"], "NOT ASSESSED", "a filter matching nothing")

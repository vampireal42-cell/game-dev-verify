class_name GVFlaky
extends RefCounted
## Sorts tests by their history (GVHistory rows) into:
##   proven flaky   passed only on the retry, or both passed and failed on the same clean commit
##   fixed or flaky failed, then passed after the commit changed: read that commit before deciding
##   failing        failing in its latest run (and not proven flaky)
##   stable         passed every time
## With fewer than MIN_RUNS runs, a flaky or fixed call is only "suspected".
## Overall verdict: NOT ASSESSED (no history, or fewer than MIN_RUNS runs and nothing flaky),
## FLAKY (any proven or suspected flaky), FAILING (something fails every time lately), or STABLE.

const MIN_RUNS: int = 3
const PROVEN: String = "proven flaky"
const FIXED: String = "fixed or flaky"
const FAILING: String = "failing"
const STABLE: String = "stable"


## Returns {"verdict", "runs", "tests": [{"test", "kind", "suspected", "runs", "passes", "rate", "why",
## "last_detail"}], "looked": String}. `only` keeps tests whose name contains it.
static func classify(rows: Array[Dictionary], only: String = "") -> Dictionary:
	var by_test: Dictionary[String, Array] = {}
	var run_ids: Dictionary[String, bool] = {}
	for row: Dictionary in rows:
		var test: String = row["test"]
		if not only.is_empty() and not test.contains(only):
			continue
		run_ids[str(row["run"])] = true
		if not by_test.has(test):
			by_test[test] = []
		by_test[test].append(row)
	var tests: Array[Dictionary] = []
	var any_flaky: bool = false
	var any_failing: bool = false
	for test: String in by_test:
		var history: Array = by_test[test]
		var info: Dictionary = _one(test, history)
		tests.append(info)
		if info["kind"] == PROVEN:
			any_flaky = true
		if info["kind"] == FAILING:
			any_failing = true
	tests.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return _rank(a) < _rank(b) or (_rank(a) == _rank(b) and str(a["test"]) < str(b["test"])))
	var runs: int = run_ids.size()
	var verdict: String = "STABLE"
	if by_test.is_empty():
		verdict = "NOT ASSESSED"
	elif any_flaky:
		verdict = "FLAKY"
	elif any_failing:
		verdict = "FAILING"
	elif runs < MIN_RUNS:
		verdict = "NOT ASSESSED"
	var first: String = str(rows[0]["run"]) if not rows.is_empty() else "-"
	var last: String = str(rows[rows.size() - 1]["run"]) if not rows.is_empty() else "-"
	return {"verdict": verdict, "runs": runs, "tests": tests,
		"looked": "Looked at %d runs of %d tests (%s to %s)%s." % [runs, by_test.size(), first, last,
			"" if runs >= MIN_RUNS else "; fewer than %d runs, so any flaky call is only suspected" % MIN_RUNS]}


static func _one(test: String, history: Array) -> Dictionary:
	var passes: int = 0
	var retries: int = 0
	var outcomes_by_commit: Dictionary[String, Dictionary] = {}
	for item: Variant in history:
		var row: Dictionary = item as Dictionary
		var outcome: String = row["outcome"]
		if outcome == GVHistory.PASS or outcome == GVHistory.RETRY:
			passes += 1
		if outcome == GVHistory.RETRY:
			retries += 1
		var commit: String = row["commit"]
		if not commit.ends_with("+dirty") and commit != "unknown":
			if not outcomes_by_commit.has(commit):
				outcomes_by_commit[commit] = {}
			outcomes_by_commit[commit][_simple(outcome)] = true
	var mixed_commit: String = ""
	for commit: String in outcomes_by_commit:
		if outcomes_by_commit[commit].has("pass") and outcomes_by_commit[commit].has("fail"):
			mixed_commit = commit
	var last: Dictionary = history[history.size() - 1] as Dictionary
	var kind: String = STABLE
	var why: String = "passed all %d runs" % history.size()
	if retries > 0:
		kind = PROVEN
		why = "passed only on the retry %d time(s)" % retries
	elif not mixed_commit.is_empty():
		kind = PROVEN
		why = "both passed and failed on commit %s" % mixed_commit
	elif _simple(str(last["outcome"])) == "fail":
		kind = FAILING
		why = "failed in the latest run (%s)" % last["commit"]
	elif passes < history.size():
		kind = FIXED
		var fixed_at: String = ""
		for i: int in range(history.size() - 1, 0, -1):
			if _simple(str((history[i - 1] as Dictionary)["outcome"])) == "fail":
				fixed_at = str((history[i] as Dictionary)["commit"])
				break
		why = "failed, then passed from commit %s on: read it before calling it fixed" % fixed_at
	var last_failure: String = ""
	for item: Variant in history:
		var row: Dictionary = item as Dictionary
		if not str(row["detail"]).is_empty():
			last_failure = str(row["detail"])
	return {"test": test, "kind": kind, "suspected": (kind == PROVEN or kind == FIXED) and history.size() < MIN_RUNS,
		"runs": history.size(), "passes": passes, "rate": snappedf(float(passes) / history.size(), 0.01), "why": why, "last_detail": last_failure}


static func _simple(outcome: String) -> String:
	return "pass" if outcome == GVHistory.PASS or outcome == GVHistory.RETRY else "fail"


static func _rank(info: Dictionary) -> int:
	return [PROVEN, FAILING, FIXED, STABLE].find(str(info["kind"]))


static func lines(report: Dictionary) -> PackedStringArray:
	var out: PackedStringArray = [str(report["looked"])]
	for item: Variant in report["tests"] as Array:
		var t: Dictionary = item as Dictionary
		var label: String = str(t["kind"])
		if bool(t["suspected"]):
			label = "suspected flaky" if t["kind"] == PROVEN else label + " (suspected)"
		var tail: String = "" if str(t["last_detail"]).is_empty() or t["kind"] == STABLE else "  last failure: %s" % t["last_detail"]
		out.append("  %-16s %-26s %d/%d passed: %s%s" % [label, t["test"], t["passes"], t["runs"], t["why"], tail])
	out.append("Verdict: %s" % report["verdict"])
	return out

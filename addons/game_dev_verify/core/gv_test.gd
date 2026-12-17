class_name GVTest
extends RefCounted
## Base class for tests run by res://addons/game_dev_verify/load_check/run_tests.tscn.
## Put tests in test_<thing>.gd files, extend GVTest, and name each test method test_*.
## Test methods may `await` (physics frames, coroutines). Assertions record failures instead of
## stopping, so one run reports every problem. An engine error during a test fails it too, unless the
## test sets `expect_engine_errors` (for tests that check error handling).

var failures: PackedStringArray = []
## Set by the runner before each test: a fresh Node3D in the tree, freed after the test.
var stage: Node3D
## Set true inside a test whose subject reports engine errors on purpose. Reset before each test.
var expect_engine_errors: bool = false


func assert_eq(actual: Variant, expected: Variant, message: String = "") -> void:
	if actual != expected:
		failures.append("expected %s, got %s  %s" % [expected, actual, message])


func assert_true(condition: bool, message: String = "") -> void:
	if not condition:
		failures.append("expected true  %s" % message)


func assert_false(condition: bool, message: String = "") -> void:
	if condition:
		failures.append("expected false  %s" % message)


func assert_almost(actual: float, expected: float, tolerance: float = 0.0001, message: String = "") -> void:
	if absf(actual - expected) > tolerance:
		failures.append("expected %f ± %f, got %f  %s" % [expected, tolerance, actual, message])


## Passes when some string in `items` contains `part`.
func assert_any_contains(items: PackedStringArray, part: String, message: String = "") -> void:
	for item: String in items:
		if item.contains(part):
			return
	failures.append("no line contains \"%s\" in %s  %s" % [part, items, message])


## Passes when no string in `items` contains `part`.
func assert_none_contains(items: PackedStringArray, part: String, message: String = "") -> void:
	for item: String in items:
		if item.contains(part):
			failures.append("\"%s\" should not appear, found in \"%s\"  %s" % [part, item, message])
			return


## Waits for `frames` physics frames (shapes added this frame are queryable after one).
func physics_frames(frames: int = 2) -> void:
	for i: int in frames:
		await stage.get_tree().physics_frame

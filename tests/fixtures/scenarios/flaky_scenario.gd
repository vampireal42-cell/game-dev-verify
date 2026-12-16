extends Node
## Fixture scenario for test_scenarios.gd.
## Fails on the first attempt and passes on the retry, like a timing-sensitive test.


func _ready() -> void:
	var attempt: int = 1
	var args: PackedStringArray = OS.get_cmdline_user_args()
	var at: int = args.find("--gv-attempt")
	if at >= 0 and at + 1 < args.size():
		attempt = int(args[at + 1])
	if attempt == 1:
		print("FAIL timing: arrived one frame late")
		get_tree().quit(1)
	else:
		get_tree().quit(0)

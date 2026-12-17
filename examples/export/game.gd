extends Node
## Example for the export check: reads two data files at run time; one doesn't exist.


func _ready() -> void:
	var levels: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://examples/export/levels.json"))
	var credits: String = FileAccess.get_file_as_string("res://examples/export/credits.txt")
	print(levels, credits.length())

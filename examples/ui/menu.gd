extends Control
## The example menu's script: the first button takes focus so a gamepad can start.


func _ready() -> void:
	($Box/Play as Button).grab_focus()

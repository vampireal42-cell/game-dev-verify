extends Control
## The localisation example's menu: keys in the scene and in code. Its bugs: a key no table has
## (MENU_CREDITS), and a hard-coded label in the scene.


func _ready() -> void:
	($Coins as Label).text = tr("HUD_COINS") % 3
	($Welcome as Label).text = tr("HUD_WELCOME").format({"name": "Sam"})
	($Credits as Button).text = tr("MENU_CREDITS")

@tool
extends EditorPlugin
## Adds the game-dev-verify dock: run checks without leaving the editor, and click a finding to select
## the node it's about in the open scene.

var dock: GVDock


func _enter_tree() -> void:
	dock = GVDock.new()
	dock.name = "Verify"
	dock.select_requested.connect(_select)
	add_control_to_dock(DOCK_SLOT_RIGHT_UL, dock)


func _exit_tree() -> void:
	if dock != null:
		remove_control_from_docks(dock)
		dock.queue_free()
		dock = null


func _select(node_path: String) -> void:
	var root: Node = EditorInterface.get_edited_scene_root()
	if root == null:
		dock.status("open the scene the finding is about first")
		return
	var node: Node = root if node_path == "." else root.get_node_or_null(node_path)
	if node == null:
		dock.status("%s isn't in the open scene (%s)" % [node_path, root.scene_file_path.get_file()])
		return
	EditorInterface.get_selection().clear()
	EditorInterface.get_selection().add_node(node)
	EditorInterface.edit_node(node)
	dock.status("selected %s" % node_path)

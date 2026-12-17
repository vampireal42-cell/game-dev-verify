extends GVTool
## RPC audit (see GVRpcAudit):
##   godot --headless --path . res://addons/game_dev_verify/net/rpc_audit.tscn -- [--config FILE] [--out FILE.md]


func tool_name() -> String:
	return "rpc"


func needs_config() -> bool:
	return false


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var audit := GVRpcAudit.new()
	audit.run(config)
	var c: Dictionary = audit.counts
	return {"count": int(c["scripts"]), "findings": audit.findings,
		"looked_at": "Looked at %d script(s): %d RPC(s), %d callable by any peer." % [c["scripts"], c["rpcs"], c["any_peer"]]}

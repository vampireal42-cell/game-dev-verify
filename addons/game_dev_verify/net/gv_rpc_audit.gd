class_name GVRpcAudit
extends RefCounted
## Reads every script for network trust mistakes, as text (nothing runs):
## - an @rpc("any_peer") function that never asks who sent it (multiplayer.get_remote_sender_id()):
##   any client, or a cheat, can call it on the host and on everyone;
## - an any_peer RPC taking an Object, Node or Resource: data a client controls;
## - multiplayer.allow_object_decoding = true: clients can make the host build any object.
## Config (optional): {"roots": ["res://"], "skip": ["res://addons"], "trusted": ["_hello"]}

var findings: Array[GVFinding] = []
var counts: Dictionary = {"scripts": 0, "rpcs": 0, "any_peer": 0}


func run(config: Dictionary) -> void:
	var trusted: Array = config.get("trusted", []) as Array
	for path: String in GVTool.files(PackedStringArray(config.get("roots", ["res://"]) as Array), ["*.gd"], PackedStringArray(config.get("skip", ["res://addons"]) as Array)):
		counts["scripts"] = int(counts["scripts"]) + 1
		check_script(path, FileAccess.get_file_as_string(path), trusted)


func check_script(path: String, text: String, trusted: Array = []) -> void:
	var lines: PackedStringArray = text.split("\n")
	var func_re := RegEx.create_from_string("^(?:static\\s+)?func\\s+(\\w+)\\s*\\(([^)]*)\\)")
	for i: int in lines.size():
		var line: String = lines[i]
		var code: String = line.get_slice("#", 0)
		if code.contains("allow_object_decoding") and code.contains("true") and code.contains("="):
			findings.append(GVFinding.new("rpc_objects", GVFinding.FAIL, "network", "%s:%d turns on allow_object_decoding: a client can make the host create any object (remote code risk)" % [path, i + 1]))
		if not line.strip_edges().begins_with("@rpc"):
			continue
		counts["rpcs"] = int(counts["rpcs"]) + 1
		var any_peer: bool = line.contains("any_peer")
		# The function: the next line starting with func (annotations may stack).
		var at: int = i + 1
		while at < lines.size() and not lines[at].begins_with("func") and not lines[at].begins_with("static func"):
			at += 1
		if at >= lines.size():
			continue
		var m: RegExMatch = func_re.search(lines[at])
		if m == null or not any_peer:
			continue
		counts["any_peer"] = int(counts["any_peer"]) + 1
		var name: String = m.get_string(1)
		var body: PackedStringArray = []
		var end: int = at + 1
		while end < lines.size() and (lines[end].is_empty() or lines[end].begins_with("\t") or lines[end].begins_with(" ")):
			body.append(lines[end])
			end += 1
		var where: String = "%s:%d %s()" % [path, at + 1, name]
		if not trusted.has(name) and not "\n".join(body).contains("get_remote_sender_id"):
			findings.append(GVFinding.new("rpc_sender", GVFinding.WARN, "network", "%s: any peer can call it and it never checks who sent it (multiplayer.get_remote_sender_id())" % where))
		for param: String in m.get_string(2).split(",", false):
			var type: String = param.get_slice(":", 1).get_slice("=", 0).strip_edges()
			if type in ["Object", "Node", "Node2D", "Node3D", "Resource", "Variant"] or (not type.is_empty() and ClassDB.class_exists(type) and ClassDB.is_parent_class(type, "Object")):
				findings.append(GVFinding.new("rpc_param", GVFinding.WARN, "network", "%s takes %s from any peer: send an id or plain data, and look the object up on the receiver" % [where, param.strip_edges()]))

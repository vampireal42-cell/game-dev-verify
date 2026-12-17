class_name GVAssetAudit
extends RefCounted
## Checks imported models and textures against rules per asset type, and that every asset has a
## credits row saying who made it, the licence, and which AI tool (if any) was used. Config:
##   "models": ["res://assets/**/*.glb"], "textures": ["res://assets/**/*.png"], "audio": [...] (credits only)
##   "types": {"prop": {"match": ["props/**"], "size_min": [0.1, 0.1, 0.1], "size_max": [5, 5, 5], "upright": false,
##             "pivot": "base", "tris": 5000, "materials": 4, "collision": "required"|"optional"|"none",
##             "simple_collision": true}}         first type whose "match" fits wins; "*" types catch the rest
##   "texture_rules": {"max_size": 2048, "power_of_two": true, "mipmaps": ["textures/world/**"],
##                     "pixel_art": ["sprites/**"], "multiple_of": 16}
##     pixel_art: these must import without mipmaps or lossy/VRAM compression, and the project's default
##     canvas filter should be Nearest; multiple_of: 2D art sized in whole tiles
##   "credits": {"file": "res://CREDITS.md", "file_column": "File", "ai_column": "AI tool"}

var config: Dictionary
var host: Node
var findings: Array[GVFinding] = []
var lines: PackedStringArray = []
var counts: Dictionary = {"models": 0, "textures": 0, "credited": 0}
## AI tool -> number of files, from the credits.
var ai_tools: Dictionary = {}


func _init(audit_config: Dictionary, host_node: Node) -> void:
	config = audit_config
	host = host_node


static func expand(globs: Array) -> PackedStringArray:
	var out: PackedStringArray = []
	for glob: Variant in globs:
		var g: String = str(glob)
		var root: String = g.get_slice("*", 0)
		root = root if root.ends_with("/") else root.get_base_dir()
		for path: String in GVTool.files(PackedStringArray([root]), ["*"]):
			if not path.ends_with(".import") and not path.ends_with(".uid") and GVTool.matches(path, [g]) and not out.has(path):
				out.append(path)
	out.sort()
	return out


func type_for(path: String) -> Dictionary:
	var types: Dictionary = config.get("types", {}) as Dictionary
	for name: Variant in types:
		var t: Dictionary = types[name] as Dictionary
		if GVTool.matches(path, t.get("match", ["*"]) as Array):
			var out: Dictionary = t.duplicate()
			out["name"] = str(name)
			return out
	return {"name": "(no type)"}


func run() -> void:
	for path: String in expand(config.get("models", []) as Array):
		await check_model(path)
	for path: String in expand(config.get("textures", []) as Array):
		check_texture(path)
	if int(counts.get("pixel_art", 0)) > 0 and int(ProjectSettings.get_setting("rendering/textures/canvas_textures/default_texture_filter", 1)) != 0:
		findings.append(GVFinding.new("pixel_art", GVFinding.WARN, "art", "the project's default canvas texture filter isn't Nearest: pixel art blurs (Project Settings > Rendering > Textures > Default Texture Filter, or set it per node)"))
	if config.has("credits"):
		check_credits()


func check_model(path: String) -> void:
	var scene: PackedScene = ResourceLoader.load(path) as PackedScene
	if scene == null:
		findings.append(GVFinding.new("model", GVFinding.FAIL, "art", "%s: can't load it as a scene (not imported?)" % path))
		return
	counts["models"] = int(counts["models"]) + 1
	var root := scene.instantiate() as Node3D
	host.add_child(root)
	await host.get_tree().process_frame
	var t: Dictionary = type_for(path)
	var name: String = path.get_file()
	var box: AABB = GVRenderSheet.bounds(root)
	var tris: int = 0
	var materials: Dictionary = {}
	for found: Node in root.find_children("*", "MeshInstance3D", true, false):
		var mi := found as MeshInstance3D
		if mi.mesh == null:
			continue
		for s: int in mi.mesh.get_surface_count():
			var arrays: Array = mi.mesh.surface_get_arrays(s)
			var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX] as PackedInt32Array if arrays[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
			tris += idx.size() / 3 if not idx.is_empty() else (arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array).size() / 3
			var mat: Material = mi.get_active_material(s)
			materials[mat.get_instance_id() if mat != null else 0] = true
		if not mi.scale.is_equal_approx(Vector3.ONE) and mi.scale.x > 0 and mi.scale.y > 0 and mi.scale.z > 0:
			findings.append(GVFinding.new("model_scale", GVFinding.NOTE, "art", "%s: mesh %s carries scale %s (apply transforms before export)" % [name, mi.name, GVProbe.vec_text(mi.scale)]))
	for found: Node in [root] + root.find_children("*", "Node3D", true, false):
		var n := found as Node3D
		if n.transform.basis.determinant() < 0.0:
			findings.append(GVFinding.new("model_mirrored", GVFinding.FAIL, "art", "%s: %s has a negative scale (mirrored): faces turn inside out and lighting breaks" % [name, n.name]))
	var shapes: Array[Node] = root.find_children("*", "CollisionShape3D", true, false)
	lines.append("%-28s %-8s size %s m, %d tris, %d materials, %d collision shapes" % [name, t["name"], GVProbe.vec_text(box.size), tris, materials.size(), shapes.size()])
	if t.has("size_min") and t.has("size_max"):
		var lo: Vector3 = GVConfig.vec3(t["size_min"])
		var hi: Vector3 = GVConfig.vec3(t["size_max"])
		var s: Vector3 = box.size
		if s.x > hi.x or s.y > hi.y or s.z > hi.z or (s.x < lo.x and s.y < lo.y and s.z < lo.z):
			findings.append(GVFinding.new("model_size", GVFinding.FAIL, "art", "%s is %s m; a %s should be %s to %s m (exported in other units?)" % [name, GVProbe.vec_text(s), t["name"], GVProbe.vec_text(lo), GVProbe.vec_text(hi)]))
	if bool(t.get("upright", false)) and box.size.y < maxf(box.size.x, box.size.z) * 0.5:
		findings.append(GVFinding.new("model_upright", GVFinding.WARN, "art", "%s lies on its side: %s m tall but %s m long (exported Z-up?)" % [name, snappedf(box.size.y, 0.01), snappedf(maxf(box.size.x, box.size.z), 0.01)]))
	if str(t.get("pivot", "")) == "base" and box.size != Vector3.ZERO:
		var tol: float = 0.02 * box.size.y + 0.01
		var c: Vector3 = box.get_center()
		if absf(box.position.y) > tol:
			findings.append(GVFinding.new("model_pivot", GVFinding.WARN, "art", "%s: the pivot is %.2f m %s the base (put it at the bottom so it sits on the floor at y = 0)" % [name, absf(box.position.y), "above" if box.position.y < 0.0 else "below"]))
		elif absf(c.x) > box.size.x * 0.25 + 0.01 or absf(c.z) > box.size.z * 0.25 + 0.01:
			findings.append(GVFinding.new("model_pivot", GVFinding.WARN, "art", "%s: the pivot is off-centre by %s m" % [name, GVProbe.vec_text(Vector3(c.x, 0, c.z))]))
	if t.has("tris") and tris > int(t["tris"]):
		findings.append(GVFinding.new("model_tris", GVFinding.WARN, "art", "%s: %d triangles, budget for a %s is %d" % [name, tris, t["name"], int(t["tris"])]))
	if t.has("materials") and materials.size() > int(t["materials"]):
		findings.append(GVFinding.new("model_materials", GVFinding.WARN, "art", "%s: %d materials (draw calls), budget %d" % [name, materials.size(), int(t["materials"])]))
	var collision: String = str(t.get("collision", "optional"))
	if collision == "required" and shapes.is_empty():
		findings.append(GVFinding.new("model_collision", GVFinding.FAIL, "art", "%s has no collision (add a -col/-convcol node or shapes in the scene)" % name))
	elif collision == "none" and not shapes.is_empty():
		findings.append(GVFinding.new("model_collision", GVFinding.WARN, "art", "%s has collision but a %s shouldn't" % [name, t["name"]]))
	if bool(t.get("simple_collision", true)):
		for found: Node in shapes:
			if (found as CollisionShape3D).shape is ConcavePolygonShape3D:
				findings.append(GVFinding.new("model_collision", GVFinding.WARN, "art", "%s: %s is a full-mesh (trimesh) shape; use boxes, capsules or convex hulls" % [name, root.get_path_to(found)]))
	root.queue_free()


func check_texture(path: String) -> void:
	var tex: Texture2D = ResourceLoader.load(path) as Texture2D
	if tex == null:
		return
	counts["textures"] = int(counts["textures"]) + 1
	var rules: Dictionary = config.get("texture_rules", {}) as Dictionary
	var w: int = tex.get_width()
	var h: int = tex.get_height()
	var import_text: String = FileAccess.get_file_as_string(path + ".import")
	var mipmaps: bool = import_text.contains("mipmaps/generate=true")
	var mb: float = w * h * 4 * (1.33 if mipmaps else 1.0) / 1048576.0
	lines.append("%-28s %dx%d, mipmaps %s, about %.1f MB uncompressed" % [path.get_file(), w, h, "on" if mipmaps else "off", mb])
	var name: String = path.get_file()
	if rules.has("max_size") and maxi(w, h) > int(rules["max_size"]):
		findings.append(GVFinding.new("texture_size", GVFinding.WARN, "art", "%s is %dx%d, over %d (about %.1f MB): downscale or set a size limit on import" % [name, w, h, int(rules["max_size"]), mb]))
	if bool(rules.get("power_of_two", false)) and (not _pow2(w) or not _pow2(h)):
		findings.append(GVFinding.new("texture_pow2", GVFinding.NOTE, "art", "%s is %dx%d, not a power of two (worse compression and mipmaps)" % [name, w, h]))
	var mode: int = int(import_text.get_slice("compress/mode=", 1).get_slice("\n", 0)) if import_text.contains("compress/mode=") else 0
	if GVTool.matches(path, rules.get("pixel_art", []) as Array):
		counts["pixel_art"] = int(counts.get("pixel_art", 0)) + 1
		if mipmaps:
			findings.append(GVFinding.new("pixel_art", GVFinding.WARN, "art", "%s is pixel art with mipmaps on: it smears when scaled (turn off mipmaps/generate)" % name))
		if mode != 0:
			findings.append(GVFinding.new("pixel_art", GVFinding.WARN, "art", "%s is pixel art imported %s: colours bleed (use Lossless)" % [name, "lossy" if mode == 1 else "VRAM compressed"]))
	if rules.has("multiple_of") and (w % int(rules["multiple_of"]) != 0 or h % int(rules["multiple_of"]) != 0):
		findings.append(GVFinding.new("texture_grid", GVFinding.NOTE, "art", "%s is %dx%d, not a multiple of %d px" % [name, w, h, int(rules["multiple_of"])]))
	if GVTool.matches(path, rules.get("mipmaps", []) as Array) and not mipmaps:
		findings.append(GVFinding.new("texture_mipmaps", GVFinding.WARN, "art", "%s is used in 3D but has no mipmaps: it shimmers at a distance (turn on mipmaps/generate)" % name))


static func _pow2(n: int) -> bool:
	return n > 0 and (n & (n - 1)) == 0


## Every model, texture and audio file needs a credits row; the row's AI column must say something.
func check_credits() -> void:
	var credits: Dictionary = config["credits"] as Dictionary
	var file: String = str(credits.get("file", "res://CREDITS.md"))
	if not FileAccess.file_exists(file):
		findings.append(GVFinding.new("credits", GVFinding.FAIL, "art", "no credits file at %s" % file))
		return
	var rows: Array[Dictionary] = read_table(FileAccess.get_file_as_string(file))
	var file_col: String = str(credits.get("file_column", "File"))
	var ai_col: String = str(credits.get("ai_column", "AI tool"))
	var base: String = file.get_base_dir()
	var assets: PackedStringArray = expand(config.get("models", []) as Array)
	assets.append_array(expand(config.get("textures", []) as Array))
	assets.append_array(expand(config.get("audio", []) as Array))
	for path: String in assets:
		var row: Dictionary = {}
		for r: Dictionary in rows:
			var cell: String = str(r.get(file_col, "")).replace("`", "").strip_edges()
			if cell.is_empty():
				continue
			var full: String = cell if cell.begins_with("res://") else base.path_join(cell)
			if path == full or path.match(full) or (not cell.contains("/") and path.get_file().match(cell)):
				row = r
				break
		if row.is_empty():
			findings.append(GVFinding.new("credits", GVFinding.FAIL, "art", "%s has no credits row in %s" % [path, file.get_file()]))
			continue
		counts["credited"] = int(counts["credited"]) + 1
		var ai: String = str(row.get(ai_col, "")).strip_edges()
		if ai.is_empty():
			findings.append(GVFinding.new("credits_ai", GVFinding.WARN, "art", "%s: the credits row says nothing about AI (write \"none\" if no AI tool was used)" % path))
			ai = "(not stated)"
		ai_tools[ai] = int(ai_tools.get(ai, 0)) + 1
	var parts: PackedStringArray = []
	for tool_name: Variant in ai_tools:
		parts.append("%s: %d" % [tool_name, ai_tools[tool_name]])
	lines.append("AI disclosure (files per AI tool, from %s): %s" % [file.get_file(), ", ".join(parts) if not parts.is_empty() else "nothing credited"])


## Rows of the first markdown table in `text`, as dictionaries keyed by the header cells.
static func read_table(text: String) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var header: PackedStringArray = []
	for line: String in text.split("\n"):
		var l: String = line.strip_edges()
		if not l.begins_with("|"):
			if not header.is_empty() and not out.is_empty():
				break
			continue
		var cells: PackedStringArray = []
		for c: String in l.trim_prefix("|").trim_suffix("|").split("|"):
			cells.append(c.strip_edges())
		if header.is_empty():
			header = cells
		elif cells.size() > 0 and cells[0].begins_with("---") or cells.size() > 0 and cells[0].begins_with(":--"):
			continue
		else:
			var row: Dictionary = {}
			for i: int in mini(cells.size(), header.size()):
				row[header[i]] = cells[i]
			out.append(row)
	return out

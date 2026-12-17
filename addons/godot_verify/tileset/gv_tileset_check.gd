class_name GVTilesetCheck
extends RefCounted
## Checks a TileSet's tiles the way the piece check checks 3D kit pieces: does each tile's collision
## match what is drawn? Config:
##   "tilesets": ["res://tiles/world.tres"]
##   "alpha": 0.5                     pixels at or above this alpha count as drawn
##   "area_slack": 0.25               collision and drawing may differ by this share of the tile
##   "solid_share": 0.9               a tile drawn over this share should have collision
##   "skip": ["4:0", "3/0:0"]         atlas coords (in any source, or SOURCE/x:y) that are decoration on purpose
## Findings per tile: invisible wall (collision, nothing drawn), collision over transparent pixels,
## drawing with no collision, collision sticking out of the tile, a texture that doesn't divide into
## tiles, and a region size that isn't the tile size.

var config: Dictionary
var findings: Array[GVFinding] = []
var lines: PackedStringArray = []
var count: int = 0


func _init(check_config: Dictionary) -> void:
	config = check_config


func run() -> void:
	for path: Variant in config.get("tilesets", []) as Array:
		var ts := ResourceLoader.load(str(path)) as TileSet
		if ts == null:
			findings.append(GVFinding.new("tileset", GVFinding.FAIL, "", "not a TileSet: %s" % path))
			continue
		check_tileset(ts, str(path))


func check_tileset(ts: TileSet, path: String) -> void:
	var name: String = path.get_file()
	var layers: int = ts.get_physics_layers_count()
	if layers == 0:
		findings.append(GVFinding.new("tileset", GVFinding.NOTE, "art", "%s has no physics layer: no tile can collide" % name))
	for i: int in ts.get_source_count():
		var source := ts.get_source(ts.get_source_id(i)) as TileSetAtlasSource
		if source == null or source.texture == null:
			continue
		var image: Image = source.texture.get_image()
		if image.is_compressed():
			image.decompress()
		var region: Vector2i = source.texture_region_size
		if region != ts.tile_size:
			findings.append(GVFinding.new("tile_size", GVFinding.WARN, "art", "%s: source %d's tiles are %s px but the TileSet's tile size is %s" % [name, ts.get_source_id(i), region, ts.tile_size]))
		var usable: Vector2i = image.get_size() - source.margins * 2
		var step: Vector2i = region + source.separation
		if (usable.x + source.separation.x) % step.x != 0 or (usable.y + source.separation.y) % step.y != 0:
			findings.append(GVFinding.new("tile_grid", GVFinding.WARN, "art", "%s: the %s px texture doesn't divide into %s px tiles (margins %s, separation %s)" % [name, image.get_size(), region, source.margins, source.separation]))
		for t: int in source.get_tiles_count():
			var coords: Vector2i = source.get_tile_id(t)
			var skip: Array = config.get("skip", []) as Array
			if skip.has("%d:%d" % [coords.x, coords.y]) or skip.has("%d/%d:%d" % [ts.get_source_id(i), coords.x, coords.y]):
				continue
			count += 1
			# With several sources (often one tile each, all at 0:0) the source and the pixel place tell them apart.
			var label: String = name if ts.get_source_count() == 1 else "%s source %d" % [name, ts.get_source_id(i)]
			check_tile(label, source, image, coords, layers)


func check_tile(name: String, source: TileSetAtlasSource, image: Image, coords: Vector2i, layers: int) -> void:
	var rect: Rect2i = source.get_tile_texture_region(coords)
	var tile_area: float = float(rect.size.x * rect.size.y)
	var alpha: float = float(config.get("alpha", 0.5))
	var drawn: int = 0
	for y: int in range(rect.position.y, rect.end.y):
		for x: int in range(rect.position.x, rect.end.x):
			if image.get_pixel(x, y).a >= alpha:
				drawn += 1
	var data: TileData = source.get_tile_data(coords, 0)
	var area: float = 0.0
	var outside: float = 0.0
	var half := Vector2(rect.size) / 2.0
	for layer: int in layers:
		for p: int in data.get_collision_polygons_count(layer):
			var pts: PackedVector2Array = data.get_collision_polygon_points(layer, p)
			area += absf(_area(pts))
			for v: Vector2 in pts:
				outside = maxf(outside, maxf(absf(v.x) - half.x, absf(v.y) - half.y))
	var where: String = "%s tile %d:%d" % [name, coords.x, coords.y] + (" (texture %d,%d)" % [rect.position.x, rect.position.y] if name.contains(" source ") else "")
	var drawn_share: float = drawn / tile_area
	var solid_share: float = area / tile_area
	lines.append("%-26s drawn %3.0f%%, collision %3.0f%%" % [where, drawn_share * 100.0, solid_share * 100.0])
	var slack: float = float(config.get("area_slack", 0.25))
	if area > 0.0 and drawn == 0:
		findings.append(GVFinding.new("tile_invisible", GVFinding.FAIL, "art", "%s: collision on a tile with nothing drawn (an invisible wall)" % where))
	elif area > 0.0 and solid_share - drawn_share > slack:
		findings.append(GVFinding.new("tile_collision", GVFinding.WARN, "art", "%s: collision covers %.0f%% of the tile but only %.0f%% is drawn (players bump into empty space)" % [where, solid_share * 100.0, drawn_share * 100.0]))
	elif area > 0.0 and drawn_share - solid_share > slack:
		findings.append(GVFinding.new("tile_collision", GVFinding.WARN, "art", "%s: %.0f%% is drawn but collision covers only %.0f%% (players walk into the drawing)" % [where, drawn_share * 100.0, solid_share * 100.0]))
	if area == 0.0 and drawn_share >= float(config.get("solid_share", 0.9)) and layers > 0:
		findings.append(GVFinding.new("tile_no_collision", GVFinding.WARN, "art", "%s looks solid (%.0f%% drawn) but has no collision (decoration? add it to \"skip\")" % [where, drawn_share * 100.0]))
	if outside > 0.5:
		findings.append(GVFinding.new("tile_bounds", GVFinding.FAIL, "art", "%s: collision sticks %.0f px out of the tile (neighbours overlap; seams catch players)" % [where, outside]))


static func _area(pts: PackedVector2Array) -> float:
	var sum: float = 0.0
	for i: int in pts.size():
		var a: Vector2 = pts[i]
		var b: Vector2 = pts[(i + 1) % pts.size()]
		sum += a.x * b.y - b.x * a.y
	return sum / 2.0

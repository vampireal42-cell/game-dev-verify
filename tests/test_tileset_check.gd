extends GVTest
## The TileSet check on the example: one right solid tile, one right one-way platform, and four tiles
## wrong in one way each.


func test_example_tiles() -> void:
	var errors: PackedStringArray = []
	var c := GVTilesetCheck.new(GVConfig.load_json("res://examples/tileset/tiles.json", errors))
	c.run()
	assert_eq(c.count, 6)
	var texts: PackedStringArray = []
	for f: GVFinding in c.findings:
		texts.append("%s %s" % [f.check, f.text])
	assert_any_contains(texts, "tile_collision tileset.tres tile 1:0: collision covers 100% of the tile but only 50% is drawn")
	assert_any_contains(texts, "tile_no_collision tileset.tres tile 2:0 looks solid")
	assert_any_contains(texts, "tile_invisible tileset.tres tile 3:0")
	assert_any_contains(texts, "tile_bounds tileset.tres tile 5:0: collision sticks 4 px out")
	assert_none_contains(texts, "tile 0:0", "the solid tile is right")
	assert_none_contains(texts, "tile 4:0", "the thin platform's collision matches its drawing")
	assert_eq(c.findings.size(), 4, "%s" % [texts])


func test_skip() -> void:
	var c := GVTilesetCheck.new({"tilesets": ["res://examples/tileset/tileset.tres"], "skip": ["2:0"]})
	c.run()
	assert_eq(c.count, 5)
	for f: GVFinding in c.findings:
		assert_false(f.text.contains("tile 2:0"))

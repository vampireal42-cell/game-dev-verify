extends GVTest
## The 2D parts of the shared tools: pixel-art texture rules, 2D sound range, eyes on Node2D, and the
## sprite frame strip.


func test_pixel_art_rules() -> void:
	var audit := GVAssetAudit.new({"textures": ["res://examples/anim2d/*.png"], "texture_rules": {"pixel_art": ["res://examples/anim2d/**"], "multiple_of": 16}}, stage)
	await audit.run()
	var texts: PackedStringArray = []
	for f: GVFinding in audit.findings:
		texts.append("%s %s" % [f.check, f.text])
	assert_any_contains(texts, "texture_grid big.png is 36x36, not a multiple of 16 px")
	assert_none_contains(texts, "texture_grid walk.png")
	assert_any_contains(texts, "pixel_art the project's default canvas texture filter isn't Nearest", "this repo keeps the default Linear filter")
	assert_eq(int(audit.counts["pixel_art"]), 3)


func test_sound_range_2d() -> void:
	var p := AudioStreamPlayer2D.new()
	p.max_distance = 2000.0
	assert_eq(GVAudioAudit.range_2d(p, "near", [200, 3000]), null)
	p.max_distance = 9000.0
	var f: GVFinding = GVAudioAudit.range_2d(p, "far", [200, 3000])
	assert_true(f != null and f.text.contains("far is heard out to 9000 px"))
	p.free()


func test_eyes_snapshot_2d() -> void:
	var body := CharacterBody2D.new()
	stage.add_child(body)
	body.global_position = Vector2(30, -12)
	body.rotation_degrees = 45.0
	body.velocity = Vector2(5, 0)
	var snap: Dictionary = GVEyesServer.snapshot(body, [])
	assert_eq(snap["position"], [30.0, -12.0])
	assert_almost(float(snap["rotation_deg"]), 45.0, 0.01)
	assert_eq(snap["velocity"], [5.0, 0.0])


func test_frame_strip() -> void:
	var root: Node = (load("res://examples/anim2d/walker.tscn") as PackedScene).instantiate()
	stage.add_child(root)
	var sprite := root.get_node("Body") as AnimatedSprite2D
	var png: String = "user://tests/strip_walk.png"
	var out: String = GVAnimCheck2D.frame_strip(sprite.sprite_frames, &"walk", png)
	assert_true(FileAccess.file_exists(png), out)
	var img: Image = Image.load_from_file(out)
	assert_eq(img.get_height() % 36, 0, "scaled by a whole number")
	assert_true(img.get_width() > img.get_height() * 3, "four frames side by side")

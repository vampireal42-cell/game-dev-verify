extends GVTest
## The asset audit on the example models and textures: one right crate and one problem each.


func _texts(audit: GVAssetAudit, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in audit.findings:
		if f.check == check:
			out.append(f.text)
	return out


func _audit() -> GVAssetAudit:
	var errors: PackedStringArray = []
	var audit := GVAssetAudit.new(GVConfig.load_json("res://examples/assets/assets.json", errors), stage)
	await audit.run()
	return audit


func test_models() -> void:
	var audit: GVAssetAudit = await _audit()
	assert_eq(audit.counts["models"], 5)
	var all: PackedStringArray = []
	for f: GVFinding in audit.findings:
		all.append(f.text)
	assert_none_contains(all, "crate.gltf", "the right crate is clean")
	assert_any_contains(_texts(audit, "model_size"), "crate_huge.gltf is (100.00, 100.00, 100.00) m")
	assert_any_contains(_texts(audit, "model_upright"), "pole_lying.gltf lies on its side")
	assert_any_contains(_texts(audit, "model_pivot"), "crate_centred.gltf: the pivot is 0.50 m above the base")
	assert_any_contains(_texts(audit, "model_mirrored"), "crate_mirrored.gltf: Crate has a negative scale")
	assert_any_contains(_texts(audit, "model_collision"), "crate_huge.gltf has no collision")
	assert_any_contains(_texts(audit, "model_collision"), "crate_centred.gltf: Crate")
	assert_any_contains(audit.lines, "crate.gltf")


func test_textures_and_credits() -> void:
	var audit: GVAssetAudit = await _audit()
	assert_eq(audit.counts["textures"], 2)
	assert_any_contains(_texts(audit, "texture_size"), "sign_300x200.png is 300x200, over 256")
	assert_any_contains(_texts(audit, "texture_pow2"), "sign_300x200.png")
	assert_any_contains(_texts(audit, "texture_mipmaps"), "ground_256.png is used in 3D but has no mipmaps")
	assert_any_contains(_texts(audit, "credits"), "pole_lying.gltf has no credits row")
	assert_any_contains(_texts(audit, "credits_ai"), "crate_mirrored.gltf: the credits row says nothing about AI")
	assert_eq(audit.ai_tools.get("ExampleGen 1 (text to 3D)", 0), 1)
	assert_eq(audit.ai_tools.get("none", 0), 4, "crate, crate_huge and two textures")


func test_read_table() -> void:
	var rows: Array[Dictionary] = GVAssetAudit.read_table("intro\n\n| A | B |\n|---|---|\n| 1 | two |\n| 3 |  |\n\nafter")
	assert_eq(rows.size(), 2)
	assert_eq(rows[0]["B"], "two")
	assert_eq(rows[1]["B"], "")

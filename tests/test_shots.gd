extends GVTest
## Screenshot comparison: noise passes, a real change is found and boxed.


func _picture() -> Image:
	var img := Image.create(64, 32, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.2, 0.4, 0.6))
	return img


func test_same_and_noisy_pass() -> void:
	var a: Image = _picture()
	assert_eq(float(GVShots.compare(a, a)["changed"]), 0.0)
	var noisy: Image = _picture()
	for x: int in 64:
		noisy.set_pixel(x, 5, Color(0.22, 0.41, 0.58))  # GPU-sized wobble, under 10 %
	assert_eq(int(GVShots.compare(a, noisy, 0.1)["pixels"]), 0)


func test_real_change_is_boxed() -> void:
	var a: Image = _picture()
	var b: Image = _picture()
	b.fill_rect(Rect2i(10, 4, 6, 3), Color(1, 1, 1))
	var r: Dictionary = GVShots.compare(a, b, 0.1)
	assert_eq(int(r["pixels"]), 18)
	assert_eq(r["box"], Rect2i(10, 4, 6, 3))
	assert_almost(float(r["changed"]), 18.0 / (64 * 32), 0.0001)
	var diff: Image = r["diff"]
	assert_eq(diff.get_pixel(12, 5).r8, 255, "changed pixels are red in the diff")
	var sheet: Image = GVShots.side_by_side(a, b, diff)
	assert_eq(sheet.get_size(), Vector2i(64 * 3 + 16, 32))


func test_size_change_fails_everything() -> void:
	var r: Dictionary = GVShots.compare(_picture(), Image.create(32, 32, false, Image.FORMAT_RGBA8))
	assert_true(bool(r.get("size_changed", false)))
	assert_eq(float(r["changed"]), 1.0)


func test_masks_and_one_pixel_shifts() -> void:
	var a := Image.create(64, 32, false, Image.FORMAT_RGBA8)
	a.fill(Color(0.1, 0.1, 0.1))
	a.fill_rect(Rect2i(20, 10, 10, 10), Color(1, 1, 1))
	var shifted := Image.create(64, 32, false, Image.FORMAT_RGBA8)
	shifted.fill(Color(0.1, 0.1, 0.1))
	shifted.fill_rect(Rect2i(21, 10, 10, 10), Color(1, 1, 1))  # one pixel to the right
	assert_eq(int(GVShots.compare(a, shifted, 0.1, 1)["pixels"]), 0, "a one-pixel shift isn't a change")
	assert_eq(int(GVShots.compare(a, shifted, 0.1, 0)["pixels"]), 20, "unless shift is 0")
	var clock := a.duplicate() as Image
	clock.fill_rect(Rect2i(50, 2, 10, 6), Color(1, 0, 0))
	assert_true(int(GVShots.compare(a, clock)["pixels"]) > 0)
	var r: Dictionary = GVShots.compare(a, clock, 0.1, 1, [Rect2i(48, 0, 16, 10)] as Array[Rect2i])
	assert_eq(int(r["pixels"]), 0, "the clock's corner is left out")

class_name GVShots
extends RefCounted
## Screenshot comparison for regression checks: tolerant to the small noise GPUs and filtering make,
## strict about real changes. A pixel counts as changed when any channel moved more than
## `pixel_tolerance` (0..1); a shot fails when more than `max_changed` of its pixels changed.
## `shift` (px, default 1): a pixel that matches a baseline pixel that close by hasn't changed, so the
## one-pixel wobble of anti-aliasing and other GPUs doesn't count. `ignore`: rectangles left out (a clock,
## particles, anything that moves on its own).


## {"changed": fraction of pixels changed, "pixels": int, "box": Rect2i around them, "diff": Image}.
## The diff image is the new shot dimmed, with changed pixels in red.
static func compare(baseline: Image, now: Image, pixel_tolerance: float = 0.1, shift: int = 1, ignore: Array[Rect2i] = []) -> Dictionary:
	var a: Image = baseline.duplicate() as Image
	var b: Image = now.duplicate() as Image
	a.convert(Image.FORMAT_RGBA8)
	b.convert(Image.FORMAT_RGBA8)
	var w: int = b.get_width()
	var h: int = b.get_height()
	var diff := Image.create(w, h, false, Image.FORMAT_RGBA8)
	if a.get_size() != b.get_size():
		return {"changed": 1.0, "pixels": w * h, "box": Rect2i(0, 0, w, h), "diff": diff, "size_changed": true}
	var da: PackedByteArray = a.get_data()
	var db: PackedByteArray = b.get_data()
	var limit: int = int(pixel_tolerance * 255.0)
	var out := PackedByteArray()
	out.resize(db.size())
	var changed: int = 0
	var lo := Vector2i(w, h)
	var hi := Vector2i(-1, -1)
	var masked := PackedByteArray()
	masked.resize(w * h)
	for r: Rect2i in ignore:
		var c: Rect2i = r.intersection(Rect2i(0, 0, w, h))
		for y: int in range(c.position.y, c.end.y):
			for x: int in range(c.position.x, c.end.x):
				masked[y * w + x] = 1
	for i: int in range(0, db.size(), 4):
		var p: int = i / 4
		var x: int = p % w
		var y: int = p / w
		var moved: bool = masked[p] == 0 and _differs(da, db, i, i, limit)
		if moved and shift > 0:
			# Anti-aliasing and other GPUs move edges by a pixel. That moves a whole patch: excuse the pixel only
			# when its 3x3 patch matches the baseline moved by one offset. (A single matching neighbour would
			# excuse new letters in white-on-dark text.)
			for dy: int in range(-shift, shift + 1):
				for dx: int in range(-shift, shift + 1):
					if moved and (dx != 0 or dy != 0) and _patch_matches(da, db, w, h, x, y, dx, dy, limit):
						moved = false
		if moved:
			changed += 1
			lo = Vector2i(mini(lo.x, x), mini(lo.y, y))
			hi = Vector2i(maxi(hi.x, x), maxi(hi.y, y))
			out[i] = 255
			out[i + 1] = 40
			out[i + 2] = 40
		else:
			var grey: int = (db[i] + db[i + 1] + db[i + 2]) / 9
			out[i] = grey
			out[i + 1] = grey
			out[i + 2] = grey
		out[i + 3] = 255
	diff.set_data(w, h, false, Image.FORMAT_RGBA8, out)
	var box: Rect2i = Rect2i(lo, hi - lo + Vector2i.ONE) if changed > 0 else Rect2i()
	var counted: int = w * h
	for v: int in masked:
		counted -= v
	return {"changed": changed / float(maxi(counted, 1)), "pixels": changed, "box": box, "diff": diff}


## The 3x3 patch of `now` around (x, y) equals the baseline's patch around (x + dx, y + dy).
static func _patch_matches(base: PackedByteArray, now: PackedByteArray, w: int, h: int, x: int, y: int, dx: int, dy: int, limit: int) -> bool:
	for py: int in range(-1, 2):
		for px: int in range(-1, 2):
			var nx: int = clampi(x + px, 0, w - 1)
			var ny: int = clampi(y + py, 0, h - 1)
			var bx: int = clampi(nx + dx, 0, w - 1)
			var by: int = clampi(ny + dy, 0, h - 1)
			if _differs(base, now, (by * w + bx) * 4, (ny * w + nx) * 4, limit):
				return false
	return true


static func _differs(a: PackedByteArray, b: PackedByteArray, ia: int, ib: int, limit: int) -> bool:
	return absi(a[ia] - b[ib]) > limit or absi(a[ia + 1] - b[ib + 1]) > limit \
		or absi(a[ia + 2] - b[ib + 2]) > limit or absi(a[ia + 3] - b[ib + 3]) > limit


## Baseline | new | diff side by side, for a person to look at before accepting a change.
static func side_by_side(baseline: Image, now: Image, diff: Image) -> Image:
	var imgs: Array[Image] = [baseline, now, diff]
	var h: int = 0
	var w: int = 0
	for img: Image in imgs:
		h = maxi(h, img.get_height())
		w += img.get_width() + 8
	var sheet := Image.create(w - 8, h, false, Image.FORMAT_RGBA8)
	sheet.fill(Color(0.12, 0.12, 0.14))
	var x: int = 0
	for img: Image in imgs:
		var c: Image = img.duplicate() as Image
		c.convert(Image.FORMAT_RGBA8)
		sheet.blit_rect(c, Rect2i(Vector2i.ZERO, c.get_size()), Vector2i(x, 0))
		x += c.get_width() + 8
	return sheet

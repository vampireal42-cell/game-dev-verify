extends GVTool
## Accessibility: gv.sh a11y CONFIG
##   a11y_colors       two colours the player must tell apart (teams, rarity, good/bad) look alike to
##                     people with a colour vision deficiency (or to everyone)                         FAIL
##   a11y_sub_fast     a subtitle shows for too short a time to read (characters per second)            WARN
##   a11y_sub_short    a subtitle is on screen less than min_seconds                                      WARN
##   a11y_sub_long     a subtitle line is too long, or has too many lines                                 WARN
##   a11y_sub_overlap  a subtitle starts before the previous one ends                                     WARN
## Also writes each picture in "images" as normal | deuteranopia | protanopia | tritanopia, for a person
## to look at (reports/gv/a11y/NAME.png). Text contrast and size: gv.sh ui. Key rebinding: gv.sh input.
## Config (verify/a11y.json):
##   {"colors": [{"name": "teams", "colors": ["#d03030", "#30a030"], "min_delta": 15}],
##    "images": ["res://verify/baselines/*.png"],
##    "subtitles": [{"file": "res://subs/intro.srt" (or .json [{start, end, text}] or .csv start,end,text),
##                   "max_cps": 17, "min_seconds": 1.0, "max_line_chars": 42, "max_lines": 2}]}

## Machado, Oliveira and Fernandes (2009), full severity, applied to linear RGB.
const CVD: Dictionary = {
	"deuteranopia": [0.367322, 0.860646, -0.227968, 0.280085, 0.672501, 0.047413, -0.011820, 0.042940, 0.968881],
	"protanopia": [0.152286, 1.052583, -0.204868, 0.114503, 0.786281, 0.099216, -0.003882, -0.048116, 1.051998],
	"tritanopia": [1.255528, -0.076749, -0.178779, -0.078411, 0.930809, 0.147602, 0.004733, 0.691367, 0.303900],
}


func tool_name() -> String:
	return "a11y"


func run_tool() -> Dictionary:
	await get_tree().process_frame
	var findings: Array[GVFinding] = []
	var lines: PackedStringArray = []
	var count: int = 0
	for set_v: Variant in config.get("colors", []) as Array:
		var cs: Dictionary = set_v as Dictionary
		var res: Array[GVFinding] = check_colors(str(cs.get("name", "colours")), cs.get("colors", []) as Array, float(cs.get("min_delta", 15.0)))
		findings.append_array(res)
		count += (cs.get("colors", []) as Array).size()
		lines.append("colours %-14s %d finding(s)" % [cs.get("name", ""), res.size()])
	var images: PackedStringArray = []
	for pattern: Variant in config.get("images", []) as Array:
		var p: String = str(pattern)
		for f: String in GVTool.files(PackedStringArray([p.get_base_dir()]), PackedStringArray([p.get_file()]), PackedStringArray()):
			images.append(f)
	for path: String in images:
		var img := Image.load_from_file(ProjectSettings.globalize_path(path))
		if img == null:
			continue
		var out: String = GVReport.DIR + "/a11y/" + path.get_file().get_basename() + ".png"
		DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out.get_base_dir()))
		strip([img, simulate_image(img, "deuteranopia"), simulate_image(img, "protanopia"), simulate_image(img, "tritanopia")]).save_png(out)
		lines.append("view    %s -> %s" % [path, ProjectSettings.globalize_path(out)])
		count += 1
	for sub_v: Variant in config.get("subtitles", []) as Array:
		var spec: Dictionary = sub_v as Dictionary
		var subs: Array[Dictionary] = read_subtitles(str(spec.get("file", "")))
		if subs.is_empty():
			findings.append(GVFinding.new("a11y_sub_fast", GVFinding.FAIL, "audio", "can't read subtitles from %s" % spec.get("file", "")))
			continue
		var res: Array[GVFinding] = check_subtitles(str(spec.get("file", "")).get_file(), subs, spec)
		findings.append_array(res)
		count += subs.size()
		lines.append("subs    %-14s %d line(s), %d finding(s)" % [str(spec.get("file", "")).get_file(), subs.size(), res.size()])
	return {"count": count, "findings": findings, "lines": lines, "looked_at": "Looked at %d colour(s), picture(s) and subtitle(s)." % count}


static func _lin(c: float) -> float:
	return c / 12.92 if c <= 0.04045 else pow((c + 0.055) / 1.055, 2.4)


static func _srgb(c: float) -> float:
	c = clampf(c, 0.0, 1.0)
	return c * 12.92 if c <= 0.0031308 else 1.055 * pow(c, 1.0 / 2.4) - 0.055


static func simulate(c: Color, kind: String) -> Color:
	if not CVD.has(kind):
		return c
	var m: Array = CVD[kind]
	var r: float = _lin(c.r)
	var g: float = _lin(c.g)
	var b: float = _lin(c.b)
	return Color(_srgb(m[0] * r + m[1] * g + m[2] * b), _srgb(m[3] * r + m[4] * g + m[5] * b), _srgb(m[6] * r + m[7] * g + m[8] * b), c.a)


## CIE L*a*b* of an sRGB colour (D65).
static func lab(c: Color) -> Vector3:
	var r: float = _lin(c.r)
	var g: float = _lin(c.g)
	var b: float = _lin(c.b)
	var xyz := Vector3((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)
	var f := func(t: float) -> float: return pow(t, 1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0
	var fx: float = f.call(xyz.x)
	var fy: float = f.call(xyz.y)
	var fz: float = f.call(xyz.z)
	return Vector3(116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


## Colour difference (CIE76 delta E): about 2 is just noticeable, under 10 looks alike at a glance.
static func delta(a: Color, b: Color) -> float:
	return lab(a).distance_to(lab(b))


static func check_colors(name: String, colors: Array, min_delta: float) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	for i: int in colors.size():
		for j: int in range(i + 1, colors.size()):
			var a := Color(str(colors[i]))
			var b := Color(str(colors[j]))
			var worst: String = ""
			var worst_d: float = INF
			for kind: String in ["normal", "deuteranopia", "protanopia", "tritanopia"]:
				var d: float = delta(simulate(a, kind), simulate(b, kind))
				if d < worst_d:
					worst_d = d
					worst = kind
			if worst_d < min_delta:
				out.append(GVFinding.new("a11y_colors", GVFinding.FAIL, "ui", "%s: %s and %s look alike %s (difference %.1f, needs %.0f): add a shape, icon or pattern, or pick colours that differ in brightness" % [
					name, colors[i], colors[j], "to everyone" if worst == "normal" else "with " + worst, worst_d, min_delta]).on(name))
	return out


static func simulate_image(img: Image, kind: String) -> Image:
	var out: Image = img.duplicate() as Image
	out.convert(Image.FORMAT_RGBA8)
	for y: int in out.get_height():
		for x: int in out.get_width():
			out.set_pixel(x, y, simulate(out.get_pixel(x, y), kind))
	return out


static func strip(images: Array[Image]) -> Image:
	var w: int = 0
	var h: int = 0
	for i: Image in images:
		w += i.get_width() + 8
		h = maxi(h, i.get_height())
	var out := Image.create(w, h, false, Image.FORMAT_RGBA8)
	out.fill(Color(0.1, 0.1, 0.1))
	var x: int = 0
	for i: Image in images:
		var c: Image = i.duplicate() as Image
		c.convert(Image.FORMAT_RGBA8)
		out.blit_rect(c, Rect2i(Vector2i.ZERO, c.get_size()), Vector2i(x, 0))
		x += c.get_width() + 8
	return out


## [{start, end, text}] from .srt, .json or .csv (start,end,text; seconds or hh:mm:ss,mmm).
static func read_subtitles(path: String) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	if not FileAccess.file_exists(path):
		return out
	var text: String = FileAccess.get_file_as_string(path).replace("\r", "")
	match path.get_extension().to_lower():
		"json":
			var data: Variant = JSON.parse_string(text)
			for row: Variant in (data as Array if data is Array else []):
				var d: Dictionary = row as Dictionary
				out.append({"start": _time(str(d.get("start", 0))), "end": _time(str(d.get("end", 0))), "text": str(d.get("text", ""))})
		"csv":
			for line: String in text.split("\n", false):
				var parts: PackedStringArray = line.split(",", true, 2)
				if parts.size() == 3 and parts[0].strip_edges().is_valid_float():
					out.append({"start": _time(parts[0]), "end": _time(parts[1]), "text": parts[2].strip_edges().trim_prefix("\"").trim_suffix("\"").replace("\\n", "\n")})
		_:
			for block: String in text.split("\n\n", false):
				var rows: PackedStringArray = block.strip_edges().split("\n")
				var at: int = 1 if rows.size() > 1 and rows[0].strip_edges().is_valid_int() else 0
				if rows.size() <= at or not rows[at].contains("-->"):
					continue
				out.append({"start": _time(rows[at].get_slice("-->", 0)), "end": _time(rows[at].get_slice("-->", 1)), "text": "\n".join(rows.slice(at + 1))})
	return out


static func _time(t: String) -> float:
	t = t.strip_edges().replace(",", ".")
	if t.is_valid_float():
		return float(t)
	var parts: PackedStringArray = t.split(":")
	var s: float = 0.0
	for p: String in parts:
		s = s * 60.0 + float(p)
	return s


static func check_subtitles(name: String, subs: Array[Dictionary], spec: Dictionary) -> Array[GVFinding]:
	var out: Array[GVFinding] = []
	var max_cps: float = float(spec.get("max_cps", 17.0))
	var min_s: float = float(spec.get("min_seconds", 1.0))
	var max_chars: int = int(spec.get("max_line_chars", 42))
	var max_lines: int = int(spec.get("max_lines", 2))
	var prev_end: float = -INF
	for i: int in subs.size():
		var s: Dictionary = subs[i]
		var text: String = str(s["text"])
		var shown: float = float(s["end"]) - float(s["start"])
		var at: String = "%s #%d at %.1f s" % [name, i + 1, s["start"]]
		var chars: int = text.replace("\n", "").length()
		var quote: String = text.replace("\n", " / ").left(40)
		if shown > 0.0 and chars / shown > max_cps:
			out.append(GVFinding.new("a11y_sub_fast", GVFinding.WARN, "audio", "%s: %d characters in %.1f s is %.0f per second (most people read %.0f): \"%s\"" % [at, chars, shown, chars / shown, max_cps, quote]).on(name))
		if shown < min_s:
			out.append(GVFinding.new("a11y_sub_short", GVFinding.WARN, "audio", "%s is on screen %.2f s (minimum %.1f): \"%s\"" % [at, shown, min_s, quote]).on(name))
		var rows: PackedStringArray = text.split("\n")
		var longest: int = 0
		for r: String in rows:
			longest = maxi(longest, r.length())
		if rows.size() > max_lines or longest > max_chars:
			out.append(GVFinding.new("a11y_sub_long", GVFinding.WARN, "audio", "%s has %d line(s), the longest %d characters (at most %d lines of %d): \"%s\"" % [at, rows.size(), longest, max_lines, max_chars, quote]).on(name))
		if float(s["start"]) < prev_end - 0.001:
			out.append(GVFinding.new("a11y_sub_overlap", GVFinding.WARN, "audio", "%s starts %.2f s before the previous one ends" % [at, prev_end - float(s["start"])]).on(name))
		prev_end = float(s["end"])
	return out

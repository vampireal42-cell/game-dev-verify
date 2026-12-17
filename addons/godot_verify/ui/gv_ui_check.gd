class_name GVUICheck
extends RefCounted
## Lays out each UI screen at several window sizes (headless: layout is CPU work) and checks what a
## player would hit: controls off-screen, text cut off, content overlapping, fonts too small, low
## contrast, gamepad/keyboard focus that can't reach a control or gets stuck, and the same layout
## checks again with every string made longer (pseudo-localisation). Config:
##   "screens": [{"scene": "res://ui/menu.tscn", "focus_start": "Box/Play"}]
##   "sizes": [[1920, 1080], [1280, 800], [2560, 1080], [1280, 720]]
##   "min_font_px": 16, "min_contrast": 4.5, "overlap_share": 0.1, "pseudo_stretch": 1.4
##   "gamepad": true                 false for touch-only screens: no gamepad and keyboard focus checks
##   "touch": {"dpi": 400, "min_dp": 48, "gap_dp": 8}   for touch screens: every button, field and slider
##       at least min_dp (48 dp is about 9 mm; Apple asks 44 pt), and gap_dp apart, at the screen's dpi

const CONTENT: PackedStringArray = ["BaseButton", "Label", "RichTextLabel", "LineEdit", "TextEdit", "TextureRect", "Range", "ItemList"]
const SIDES: Array[Vector2] = [Vector2.LEFT, Vector2.UP, Vector2.RIGHT, Vector2.DOWN]

var config: Dictionary
var host: Node
var findings: Array[GVFinding] = []
var lines: PackedStringArray = []
var count: int = 0
var _seen: Dictionary = {}


func _init(ui_config: Dictionary, host_node: Node) -> void:
	config = ui_config
	host = host_node


func _add(check: String, level: String, text: String, key: String = "", ctl: Control = null) -> void:
	var k: String = key if not key.is_empty() else text
	if _seen.has(k):
		return
	_seen[k] = true
	var f := GVFinding.new(check, level, "ui", text)
	if ctl != null:
		var path: String = _short_path(ctl)
		f.on(path.substr(path.find("/") + 1) if path.contains("/") else ".")
	findings.append(f)


## The canvas size and scale a window of `size` gives under the project's stretch settings.
static func canvas_for(size: Vector2) -> Dictionary:
	var mode: String = str(ProjectSettings.get_setting("display/window/stretch/mode", "disabled"))
	var aspect: String = str(ProjectSettings.get_setting("display/window/stretch/aspect", "keep"))
	var base := Vector2(float(ProjectSettings.get_setting("display/window/size/viewport_width", 1152)),
		float(ProjectSettings.get_setting("display/window/size/viewport_height", 648)))
	if mode == "disabled":
		return {"canvas": size, "scale": 1.0}
	var s: float = minf(size.x / base.x, size.y / base.y)
	match aspect:
		"expand":
			return {"canvas": size / s, "scale": s}
		"keep_width":
			s = size.x / base.x
			return {"canvas": Vector2(base.x, size.y / s), "scale": s}
		"keep_height":
			s = size.y / base.y
			return {"canvas": Vector2(size.x / s, base.y), "scale": s}
	return {"canvas": base, "scale": s}


func run() -> void:
	for item: Variant in config.get("screens", []) as Array:
		var spec: Dictionary = item as Dictionary
		var path: String = str(spec.get("scene", ""))
		var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
		if scene == null:
			findings.append(GVFinding.new("setup", GVFinding.FAIL, "", "screen not found: %s" % path))
			continue
		count += 1
		var sizes: Array = config.get("sizes", [[1920, 1080], [1280, 800], [2560, 1080], [1280, 720]]) as Array
		for i: int in sizes.size():
			var size := Vector2(float((sizes[i] as Array)[0]), float((sizes[i] as Array)[1]))
			await check_screen(scene, path, size, spec, i == 0, false)
		var smallest: Array = sizes[0] as Array
		for s: Variant in sizes:
			if float((s as Array)[0]) < float(smallest[0]):
				smallest = s as Array
		await check_screen(scene, path, Vector2(float(smallest[0]), float(smallest[1])), spec, false, true)


func check_screen(scene: PackedScene, path: String, size: Vector2, spec: Dictionary, focus: bool, pseudo: bool) -> void:
	var c: Dictionary = canvas_for(size)
	var canvas: Vector2 = c["canvas"]
	var vp := SubViewport.new()
	vp.size = Vector2i(roundi(canvas.x), roundi(canvas.y))
	vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	vp.gui_disable_input = false
	host.add_child(vp)
	var root: Node = scene.instantiate()
	vp.add_child(root)
	await _layout()
	var tag: String = "%s @ %dx%d%s" % [path.get_file(), int(size.x), int(size.y), " (longer text)" if pseudo else ""]
	if pseudo:
		_stretch_text(root, float(config.get("pseudo_stretch", 1.4)))
		await _layout()
	var controls: Array[Control] = _visible_controls(root)
	var content: Array[Control] = controls.filter(func(ctl: Control) -> bool: return _is_content(ctl))
	var before: int = findings.size()
	_check_bounds(content, canvas, tag, path, pseudo)
	_check_text(content, tag, path, pseudo)
	_check_overlap(content, tag, path, pseudo)
	if not pseudo:
		_check_fonts(content, float(c["scale"]), tag, path, size)
		_check_contrast(content, path)
		if config.has("touch"):
			_check_touch(controls, float(c["scale"]), path, size)
	if focus and bool(config.get("gamepad", true)):
		_check_focus(controls, root, vp, spec, path)
	lines.append("%-40s %3d controls, %d finding(s)" % [tag, controls.size(), findings.size() - before])
	vp.queue_free()


func _layout() -> void:
	for i: int in 3:
		await host.get_tree().process_frame


static func _visible_controls(root: Node) -> Array[Control]:
	var out: Array[Control] = []
	var all: Array[Node] = root.find_children("*", "Control", true, false)
	if root is Control:
		all.push_front(root)
	for n: Node in all:
		var ctl := n as Control
		if ctl.is_visible_in_tree():
			out.append(ctl)
	return out


static func _is_content(ctl: Control) -> bool:
	for cls: String in CONTENT:
		if ctl.is_class(cls):
			return true
	return false


static func _in_scroll(ctl: Control) -> bool:
	var p: Node = ctl.get_parent()
	while p != null:
		if p is ScrollContainer:
			return true
		p = p.get_parent()
	return false


static func _short_path(ctl: Control) -> String:
	var parts: PackedStringArray = []
	var n: Node = ctl
	while n != null and not (n is SubViewport):
		parts.insert(0, n.name)
		n = n.get_parent()
	return "/".join(parts)


func _check_bounds(content: Array[Control], canvas: Vector2, tag: String, path: String, pseudo: bool) -> void:
	var screen := Rect2(Vector2.ZERO, canvas).grow(1.0)
	for ctl: Control in content:
		var r: Rect2 = ctl.get_global_rect()
		if r.has_area() and not screen.encloses(r) and not _in_scroll(ctl):
			_add("pseudo_offscreen" if pseudo else "offscreen", GVFinding.FAIL, "%s: %s is partly off-screen (%s)" % [tag, _short_path(ctl), _rect_text(r)], "off:%s:%s:%s" % [pseudo, path, _short_path(ctl)], ctl)


static func _rect_text(r: Rect2) -> String:
	return "x %d..%d, y %d..%d" % [int(r.position.x), int(r.end.x), int(r.position.y), int(r.end.y)]


func _check_text(content: Array[Control], tag: String, path: String, pseudo: bool) -> void:
	for ctl: Control in content:
		var cut: bool = false
		if ctl is Label:
			var label := ctl as Label
			if label.autowrap_mode != TextServer.AUTOWRAP_OFF:
				cut = label.get_line_count() > label.get_visible_line_count()
			elif label.clip_text or label.text_overrun_behavior != TextServer.OVERRUN_NO_TRIMMING:
				cut = _text_width(label, label.text) > label.size.x + 1.0
		elif ctl is Button:
			var button := ctl as Button
			if button.clip_text or button.text_overrun_behavior != TextServer.OVERRUN_NO_TRIMMING:
				var box: StyleBox = button.get_theme_stylebox("normal")
				var margins: float = box.get_margin(SIDE_LEFT) + box.get_margin(SIDE_RIGHT) if box != null else 0.0
				cut = _text_width(button, button.text) + margins > button.size.x + 1.0
		if cut:
			_add("pseudo_text_cut" if pseudo else "text_cut", GVFinding.FAIL, "%s: %s cuts its text off: \"%s\"" % [tag, _short_path(ctl), _text_of(ctl).left(40)], "cut:%s:%s:%s" % [pseudo, path, _short_path(ctl)], ctl)


static func _text_of(ctl: Control) -> String:
	if ctl is Label:
		return (ctl as Label).text
	if ctl is Button:
		return (ctl as Button).text
	return ""


static func _text_width(ctl: Control, text: String) -> float:
	var font: Font = ctl.get_theme_font("font")
	var size: int = ctl.get_theme_font_size("font_size")
	return font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, size).x if font != null else 0.0


func _check_overlap(content: Array[Control], tag: String, path: String, pseudo: bool) -> void:
	var share: float = float(config.get("overlap_share", 0.1))
	for i: int in content.size():
		var a: Control = content[i]
		var ra: Rect2 = a.get_global_rect()
		if not ra.has_area() or a is TextureRect:
			continue
		for j: int in range(i + 1, content.size()):
			var b: Control = content[j]
			if b is TextureRect or a.is_ancestor_of(b) or b.is_ancestor_of(a):
				continue
			var rb: Rect2 = b.get_global_rect()
			var both: Rect2 = ra.intersection(rb)
			if both.has_area() and both.get_area() > share * minf(ra.get_area(), rb.get_area()):
				_add("pseudo_overlap" if pseudo else "overlap", GVFinding.WARN, "%s: %s and %s overlap" % [tag, _short_path(a), _short_path(b)], "ov:%s:%s:%s:%s" % [pseudo, path, _short_path(a), _short_path(b)], a)


func _check_fonts(content: Array[Control], scale: float, tag: String, path: String, size: Vector2) -> void:
	var minimum: float = float(config.get("min_font_px", 16.0))
	for ctl: Control in content:
		if _text_of(ctl).is_empty() and not (ctl is RichTextLabel or ctl is LineEdit):
			continue
		var font_size: int = ctl.get_theme_font_size("normal_font_size" if ctl is RichTextLabel else "font_size")
		var px: float = font_size * scale * ctl.get_global_transform().get_scale().y
		if px < minimum:
			_add("font_size", GVFinding.FAIL, "%s: %s's text is %.0f px tall at %dx%d (minimum %.0f px)" % [path.get_file(), _short_path(ctl), px, int(size.x), int(size.y), minimum], "font:%s:%s" % [path, _short_path(ctl)], ctl)


## Touch: each control a finger presses must be big enough, and not crowded against the next one.
func _check_touch(controls: Array[Control], scale: float, path: String, size: Vector2) -> void:
	var touch: Dictionary = config.get("touch", {}) as Dictionary
	var dpi: float = float(touch.get("dpi", 400))
	var px_per_dp: float = dpi / 160.0
	var min_px: float = float(touch.get("min_dp", 48)) * px_per_dp
	var gap_px: float = float(touch.get("gap_dp", 8)) * px_per_dp
	var targets: Array[Control] = controls.filter(func(ctl: Control) -> bool: return is_touch_target(ctl))
	var rects: Array[Rect2] = []
	for ctl: Control in targets:
		var r: Rect2 = ctl.get_global_rect()
		var screen := Rect2(r.position * scale, r.size * scale)
		rects.append(screen)
		if screen.size.x < min_px - 0.5 or screen.size.y < min_px - 0.5:
			_add("touch_small", GVFinding.FAIL, "%s: %s is %.0fx%.0f px on a %dx%d screen at %.0f dpi (%.1fx%.1f mm); a finger needs %.0f dp = %.0f px (%.1f mm)" % [
				path.get_file(), _short_path(ctl), screen.size.x, screen.size.y, int(size.x), int(size.y), dpi,
				screen.size.x / dpi * 25.4, screen.size.y / dpi * 25.4, float(touch.get("min_dp", 48)), min_px, min_px / dpi * 25.4], "touch:%s:%s" % [path, _short_path(ctl)], ctl)
	for i: int in targets.size():
		for j: int in range(i + 1, targets.size()):
			if targets[i].is_ancestor_of(targets[j]) or targets[j].is_ancestor_of(targets[i]):
				continue
			var gap: float = rect_gap(rects[i], rects[j])
			if gap < gap_px:
				_add("touch_crowded", GVFinding.WARN, "%s: %s and %s are %.0f px apart at %dx%d (%.0f dp: fingers hit the wrong one under %.0f dp)" % [
					path.get_file(), _short_path(targets[i]), _short_path(targets[j]), gap, int(size.x), int(size.y), gap / px_per_dp, float(touch.get("gap_dp", 8))],
					"crowd:%s:%s:%s" % [path, _short_path(targets[i]), _short_path(targets[j])], targets[j])


static func is_touch_target(ctl: Control) -> bool:
	return (ctl is BaseButton or ctl is LineEdit or ctl is TextEdit or ctl is Slider or ctl is SpinBox or ctl is ItemList or ctl is TabBar) \
		and ctl.mouse_filter != Control.MOUSE_FILTER_IGNORE


## The empty space between two rectangles (0 when they touch or overlap).
static func rect_gap(a: Rect2, b: Rect2) -> float:
	var dx: float = maxf(0.0, maxf(a.position.x - b.end.x, b.position.x - a.end.x))
	var dy: float = maxf(0.0, maxf(a.position.y - b.end.y, b.position.y - a.end.y))
	return sqrt(dx * dx + dy * dy)


func _check_contrast(content: Array[Control], path: String) -> void:
	var minimum: float = float(config.get("min_contrast", 4.5))
	for ctl: Control in content:
		if not (ctl is Label or ctl is Button) or _text_of(ctl).is_empty():
			continue
		if ctl.get_theme_constant("outline_size") > 0:
			continue
		var fg: Color = ctl.get_theme_color("font_color")
		var bg: Variant = _background(ctl)
		if bg == null:
			continue
		var ratio: float = contrast(fg, bg as Color)
		if ratio < minimum:
			_add("contrast", GVFinding.WARN, "%s: %s's text contrast is %.1f:1 (minimum %.1f:1)" % [path.get_file(), _short_path(ctl), ratio, minimum], "con:%s:%s" % [path, _short_path(ctl)], ctl)


## The colour behind a control: its own solid style, or the nearest solid panel or ColorRect that covers
## it, either an ancestor or an earlier sibling (of it or of an ancestor). null if unknown (e.g. over 3D).
static func _background(ctl: Control) -> Variant:
	var own: Variant = _solid(ctl, ctl)
	if own != null:
		return own
	var rect: Rect2 = ctl.get_global_rect()
	var n: Node = ctl
	while n != null and n is Control:
		var parent: Node = n.get_parent()
		if parent != null:
			for i: int in range(n.get_index() - 1, -1, -1):
				var sib := parent.get_child(i) as Control
				if sib != null and sib.is_visible_in_tree() and sib.get_global_rect().grow(0.5).encloses(rect):
					var colour: Variant = _solid(sib, ctl)
					if colour != null:
						return colour
		if n != ctl:
			var colour: Variant = _solid(n as Control, ctl)
			if colour != null:
				return colour
		n = parent
	return null


static func _solid(c: Control, asking: Control) -> Variant:
	if c is ColorRect:
		return (c as ColorRect).color if (c as ColorRect).color.a > 0.9 else null
	for style_name: String in ["panel", "normal"]:
		if (c is Panel or c is PanelContainer or (c is Button and c == asking)) and c.has_theme_stylebox(style_name):
			var box := c.get_theme_stylebox(style_name) as StyleBoxFlat
			if box != null and box.bg_color.a > 0.9 and box.draw_center:
				return box.bg_color
	return null


## WCAG contrast ratio of two colours.
static func contrast(a: Color, b: Color) -> float:
	var la: float = _lum(a)
	var lb: float = _lum(b)
	return (maxf(la, lb) + 0.05) / (minf(la, lb) + 0.05)


static func _lum(c: Color) -> float:
	var ch: Array[float] = []
	for v: float in [c.r, c.g, c.b]:
		ch.append(v / 12.92 if v <= 0.03928 else pow((v + 0.055) / 1.055, 2.4))
	return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


func _check_focus(controls: Array[Control], root: Node, vp: SubViewport, spec: Dictionary, path: String) -> void:
	var focusable: Array[Control] = controls.filter(func(ctl: Control) -> bool:
		return ctl.focus_mode == Control.FOCUS_ALL and not (ctl is BaseButton and (ctl as BaseButton).disabled))
	if focusable.is_empty():
		return
	if vp.gui_get_focus_owner() == null:
		_add("focus_start", GVFinding.WARN, "%s: nothing has focus when the screen opens, so a gamepad can't start (call grab_focus() on the first control)" % path.get_file())
	var start: Control = null
	if spec.has("focus_start"):
		start = (root as Node).get_node_or_null(str(spec["focus_start"])) as Control
	if start == null:
		start = vp.gui_get_focus_owner() if vp.gui_get_focus_owner() != null else focusable[0]
	var seen: Dictionary = {start: true}
	var queue: Array[Control] = [start]
	while not queue.is_empty():
		var at: Control = queue.pop_front()
		var outs: int = 0
		for side: int in 4:
			var next: Control = _neighbour(at, side, focusable)
			if next != null and next != at:
				outs += 1
				if not seen.has(next):
					seen[next] = true
					queue.append(next)
		for next: Control in [_explicit(at, at.focus_next), _explicit(at, at.focus_previous)]:
			if next != null and focusable.has(next) and not seen.has(next):
				seen[next] = true
				queue.append(next)
		if outs == 0 and focusable.size() > 1:
			_add("focus_dead_end", GVFinding.WARN, "%s: %s is a focus dead end: no direction leads anywhere" % [path.get_file(), _short_path(at)], "", at)
	for ctl: Control in focusable:
		if not seen.has(ctl):
			_add("focus_unreachable", GVFinding.FAIL, "%s: %s can't be reached with a gamepad or arrow keys from %s" % [path.get_file(), _short_path(ctl), _short_path(start)], "", ctl)


static func _explicit(from: Control, path: NodePath) -> Control:
	return from.get_node_or_null(path) as Control if not path.is_empty() else null


## Where focus goes from `from` towards `side`: its set neighbour, else the nearest focusable control in
## that direction (like Godot's own fallback).
static func _neighbour(from: Control, side: int, focusable: Array[Control]) -> Control:
	var set_path: NodePath = from.get_focus_neighbor(side as Side)
	if not set_path.is_empty():
		return from.get_node_or_null(set_path) as Control
	var dir: Vector2 = SIDES[side]
	var here: Vector2 = from.get_global_rect().get_center()
	var best: Control = null
	var best_score: float = INF
	for other: Control in focusable:
		if other == from:
			continue
		var d: Vector2 = other.get_global_rect().get_center() - here
		var along: float = d.dot(dir)
		if along <= 0.5:
			continue
		var across: float = absf(d.dot(Vector2(dir.y, -dir.x)))
		var score: float = along + across * 2.0
		if score < best_score:
			best_score = score
			best = other
	return best


## Makes every label and button text about `ratio` times longer, the way longer languages do.
static func _stretch_text(root: Node, ratio: float) -> void:
	var all: Array[Node] = root.find_children("*", "Control", true, false)
	all.push_front(root)
	for n: Node in all:
		if n is Label or n is Button:
			var text: String = _text_of(n as Control)
			if text.is_empty():
				continue
			var extra: int = ceili(text.length() * (ratio - 1.0))
			var longer: String = "[" + text + " " + "ẞ".repeat(maxi(extra - 3, 1)) + "]"
			n.set("text", longer)

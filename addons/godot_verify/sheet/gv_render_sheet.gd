class_name GVRenderSheet
extends RefCounted
## Measured render sheets: dead-on front, side and top orthographic views of a subject, with its bounds,
## its size in metres and named points drawn on them, saved as one PNG. Rendering needs a window (run
## without --headless); headless runs get "not rendered" and the numbers alone.

const VIEW: int = 512


## Bounds of every visible mesh under `subject`, in world space.
static func bounds(subject: Node3D) -> AABB:
	var box := AABB()
	var first: bool = true
	var meshes: Array[Node] = subject.find_children("*", "VisualInstance3D", true, false)
	if subject is VisualInstance3D:
		meshes.append(subject)
	for found: Node in meshes:
		var vi := found as VisualInstance3D
		if not vi.is_visible_in_tree():
			continue
		var b: AABB = vi.global_transform * vi.get_aabb()
		if b.size == Vector3.ZERO:
			continue
		box = b if first else box.merge(b)
		first = false
	return box


static func can_render() -> bool:
	return DisplayServer.get_name() != "headless"


## Bone segments of every Skeleton3D under `subject`, in world space, for drawing. Poses are read
## as the game shows them, with IK and other skeleton modifiers applied (see GVAnimCheck.capture_poses);
## a pose read at another moment is the animation without them, and the lines wouldn't match the mesh.
static func bone_lines(subject: Node3D) -> Array[PackedVector3Array]:
	var out: Array[PackedVector3Array] = []
	for found: Node in subject.find_children("*", "Skeleton3D", true, false):
		var sk := found as Skeleton3D
		var poses: Array[Transform3D] = await GVAnimCheck.capture_poses(sk, subject.get_tree())
		for i: int in sk.get_bone_count():
			var parent: int = sk.get_bone_parent(i)
			if parent >= 0:
				out.append(PackedVector3Array([poses[parent].origin, poses[i].origin]))
	return out


## Renders the sheet to `png_path`. `points` maps a label to a world position; skeleton bones are drawn
## as lines. `title` goes on top. Returns "" on success, or why it wasn't rendered.
static func render(host: Node, subject: Node3D, points: Dictionary, png_path: String, title: String = "") -> String:
	if not can_render():
		return "not rendered (headless: run windowed for images)"
	var box: AABB = bounds(subject)
	var lines: Array[PackedVector3Array] = await bone_lines(subject)
	for seg: PackedVector3Array in lines:
		for p: Vector3 in seg:
			box = AABB(p, Vector3.ZERO) if box.size == Vector3.ZERO and box.position == Vector3.ZERO else box.expand(p)
	if box.size == Vector3.ZERO:
		return "not rendered: nothing visible"
	var views: Array[Dictionary] = [
		{"name": "front", "dir": Vector3.BACK, "up": Vector3.UP, "w": box.size.x, "h": box.size.y},
		{"name": "side", "dir": Vector3.RIGHT, "up": Vector3.UP, "w": box.size.z, "h": box.size.y},
		{"name": "top", "dir": Vector3.UP, "up": Vector3.FORWARD, "w": box.size.x, "h": box.size.z},
	]
	var sheet := Image.create(VIEW * 3, VIEW, false, Image.FORMAT_RGBA8)
	for i: int in views.size():
		var shot: Image = await _view(host, subject, box, views[i], points, title, lines)
		sheet.blit_rect(shot, Rect2i(0, 0, VIEW, VIEW), Vector2i(VIEW * i, 0))
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(png_path).get_base_dir())
	return "" if sheet.save_png(png_path) == OK else "could not write %s" % png_path


static func _view(host: Node, subject: Node3D, box: AABB, view: Dictionary, points: Dictionary, title: String,
		lines: Array[PackedVector3Array]) -> Image:
	var vp := SubViewport.new()
	vp.size = Vector2i(VIEW, VIEW)
	vp.render_target_update_mode = SubViewport.UPDATE_ONCE
	vp.world_3d = subject.get_viewport().find_world_3d()
	vp.transparent_bg = false
	host.add_child(vp)
	var cam := Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	var span: float = maxf(float(view["w"]), float(view["h"])) * 1.25 + 0.01
	cam.size = span
	var dir: Vector3 = view["dir"]
	var center: Vector3 = box.get_center()
	cam.far = box.size.length() * 4.0 + 10.0
	vp.add_child(cam)
	cam.look_at_from_position(center + dir * (box.size.length() * 2.0 + 1.0), center, view["up"])
	cam.current = true
	var light := DirectionalLight3D.new()
	vp.add_child(light)
	light.look_at_from_position(center + dir + Vector3(0.3, 1.0, 0.2), center)
	var overlay := Control.new()
	overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	vp.add_child(overlay)
	var to_px: Callable = func(p: Vector3) -> Vector2:
		return cam.unproject_position(p)
	overlay.draw.connect(func() -> void:
		var corners: PackedVector2Array = []
		for c: int in 8:
			corners.append(to_px.call(box.get_endpoint(c)) as Vector2)
		var r := Rect2(corners[0], Vector2.ZERO)
		for c: Vector2 in corners:
			r = r.expand(c)
		overlay.draw_rect(r, Color(1, 0.8, 0.1), false, 2.0)
		for seg: PackedVector3Array in lines:
			overlay.draw_line(to_px.call(seg[0]) as Vector2, to_px.call(seg[1]) as Vector2, Color(0.4, 0.9, 1.0), 3.0)
		var font: Font = ThemeDB.fallback_font
		overlay.draw_string(font, Vector2(8, 20), "%s  %s" % [title, view["name"]], HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color.WHITE)
		overlay.draw_string(font, Vector2(8, VIEW - 10), "%.2f x %.2f m (box %.2f x %.2f x %.2f)" % [view["w"], view["h"], box.size.x, box.size.y, box.size.z],
			HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color(1, 0.8, 0.1))
		for label: Variant in points:
			var at: Vector2 = to_px.call(points[label] as Vector3)
			overlay.draw_circle(at, 5.0, Color(1, 0.2, 0.3))
			overlay.draw_string(font, at + Vector2(7, -4), str(label), HORIZONTAL_ALIGNMENT_LEFT, -1, 13, Color(1, 0.4, 0.5)))
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	var img: Image = vp.get_texture().get_image()
	vp.queue_free()
	if img.get_format() != Image.FORMAT_RGBA8:
		img.convert(Image.FORMAT_RGBA8)
	return img

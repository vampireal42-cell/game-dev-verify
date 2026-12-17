class_name GVAnimCheck2D
extends RefCounted
## Checks a 2D character's animations (units are pixels, y points down).
## Sprite-frame animations (every AnimatedSprite2D, or the ones in "sprites"):
##   frame_size     frames of one animation with different sizes
##   frame_baseline the lowest drawn row (where the feet are) moving between frames: the sprite jitters
##   frame_empty    a frame with nothing drawn
## Skeleton2D clips played by an AnimationPlayer, sampled at "fps":
##   foot_sink / foot_float   the lowest foot bone below / always above "floor_y"
##   pop                      a bone turning more than limits.pop_deg in one frame
##   loop                     a looping clip whose last frame doesn't meet its first
##   held_grip                a held item's grip marker drifting from its hand bone
## Config:
##   "scene", "player": "AnimationPlayer", "skeleton": "Rig", "sprites": ["Body"],
##   "clips": [], "skip_clips": [], "fps": 30, "floor_y": 0, "feet": ["LeftFoot", "RightFoot"],
##   "airborne": ["jump"], "held": [{"item": "path/to/Item", "grip": "Grip", "hand": "RightHand", "max_gap": 3}],
##   "limits": {"sink": 2, "float": 4, "pop_deg": 30, "loop_px": 2, "loop_deg": 5, "baseline_px": 1, "alpha": 0.5}

var config: Dictionary
var findings: Array[GVFinding] = []
var lines: PackedStringArray = []
var frames_looked: int = 0
var clips_seen: int = 0


func _init(check_config: Dictionary) -> void:
	config = check_config


func limit(key: String, default: float) -> float:
	return float((config.get("limits", {}) as Dictionary).get(key, default))


func check(root: Node) -> void:
	check_sprites(root)
	check_clips(root)


# --- sprite frames ----------------------------------------------------------------------------------

func check_sprites(root: Node) -> void:
	var sprites: Array[AnimatedSprite2D] = []
	var names: Array = config.get("sprites", []) as Array
	if names.is_empty():
		for found: Node in root.find_children("*", "AnimatedSprite2D", true, false):
			sprites.append(found as AnimatedSprite2D)
	else:
		for n: Variant in names:
			var s := root.get_node_or_null(NodePath(str(n))) as AnimatedSprite2D
			if s == null:
				findings.append(GVFinding.new("sprites", GVFinding.FAIL, "", "no AnimatedSprite2D at '%s'" % n))
			else:
				sprites.append(s)
	for sprite: AnimatedSprite2D in sprites:
		if sprite.sprite_frames == null:
			continue
		for anim: StringName in sprite.sprite_frames.get_animation_names():
			if _skipped(str(anim)):
				continue
			check_sprite_anim(str(root.get_path_to(sprite)), sprite, anim)


static func frame_image(tex: Texture2D) -> Image:
	var image: Image
	var region := Rect2i()
	if tex is AtlasTexture:
		var at := tex as AtlasTexture
		image = at.atlas.get_image()
		region = Rect2i(at.region)
	else:
		image = tex.get_image()
	if image == null:
		return null
	if image.is_compressed():
		image.decompress()
	return image.get_region(region) if region.has_area() else image


## The lowest row (from the top) with a pixel at or above `alpha`, or -1 if nothing is drawn.
static func lowest_row(image: Image, alpha: float) -> int:
	for y: int in range(image.get_height() - 1, -1, -1):
		for x: int in image.get_width():
			if image.get_pixel(x, y).a >= alpha:
				return y
	return -1


func check_sprite_anim(where: String, sprite: AnimatedSprite2D, anim: StringName) -> void:
	var frames: SpriteFrames = sprite.sprite_frames
	var count: int = frames.get_frame_count(anim)
	var sizes: Dictionary = {}
	var baselines: PackedFloat32Array = []
	var label: String = "%s \"%s\"" % [where, anim]
	for i: int in count:
		var tex: Texture2D = frames.get_frame_texture(anim, i)
		if tex == null:
			findings.append(GVFinding.new("frame_empty", GVFinding.FAIL, "art", "%s frame %d has no texture" % [label, i]).on(where))
			continue
		frames_looked += 1
		var size: Vector2i = Vector2i(tex.get_size())
		sizes[size] = true
		var image: Image = frame_image(tex)
		if image == null:
			continue
		var row: int = lowest_row(image, limit("alpha", 0.5))
		if row < 0:
			findings.append(GVFinding.new("frame_empty", GVFinding.WARN, "art", "%s frame %d draws nothing" % [label, i]).on(where))
			continue
		# Where the feet are relative to the sprite's origin (frames of different sizes shift when centred).
		baselines.append(float(row) + 0.5 - (float(size.y) / 2.0 if sprite.centered else 0.0))
	lines.append("%-30s %d frame(s), sizes %s" % [label, count, ", ".join(sizes.keys().map(func(v: Variant) -> String: return "%dx%d" % [(v as Vector2i).x, (v as Vector2i).y]))])
	if sizes.size() > 1:
		findings.append(GVFinding.new("frame_size", GVFinding.WARN, "art", "%s mixes frame sizes (%s): the sprite jumps when it changes" % [label, ", ".join(sizes.keys().map(func(v: Variant) -> String: return "%dx%d" % [(v as Vector2i).x, (v as Vector2i).y]))]).on(where))
	if baselines.size() > 1:
		var first: float = baselines[0]
		var worst: float = 0.0
		var worst_i: int = 0
		for i: int in baselines.size():
			if absf(baselines[i] - first) > absf(worst):
				worst = baselines[i] - first
				worst_i = i
		if absf(worst) > limit("baseline_px", 1.0):
			findings.append(GVFinding.new("frame_baseline", GVFinding.WARN, "art", "%s frame %d's feet are %.0f px %s than frame 0's: the character bobs or jitters" % [label, worst_i, absf(worst), "higher" if worst < 0.0 else "lower"]).on(where))


## Every frame of a sprite animation side by side, scaled up, with a red line at frame 0's lowest drawn
## row: frames whose feet leave the line jitter. Plain image work, so it runs headless.
static func frame_strip(frames: SpriteFrames, anim: StringName, png: String, alpha: float = 0.5) -> String:
	var images: Array[Image] = []
	var w: int = 0
	var h: int = 0
	for i: int in frames.get_frame_count(anim):
		var tex: Texture2D = frames.get_frame_texture(anim, i)
		var img: Image = frame_image(tex) if tex != null else null
		if img == null:
			continue
		img.convert(Image.FORMAT_RGBA8)
		images.append(img)
		w = maxi(w, img.get_width())
		h = maxi(h, img.get_height())
	if images.is_empty():
		return ""
	var scale: int = maxi(1, 256 / maxi(h, 1))
	var gap: int = 2
	var strip := Image.create((w + gap) * images.size() + gap, h + gap * 2, false, Image.FORMAT_RGBA8)
	strip.fill(Color(0.16, 0.16, 0.18))
	var base: int = lowest_row(images[0], alpha)
	for i: int in images.size():
		var img: Image = images[i]
		# Centre frames of different sizes as a centred sprite does, so a size jump shows as it plays.
		strip.blend_rect(img, Rect2i(Vector2i.ZERO, img.get_size()), Vector2i(gap + i * (w + gap), gap + (h - img.get_height()) / 2))
	if base >= 0:
		for x: int in strip.get_width():
			strip.set_pixel(x, gap + base + (h - images[0].get_height()) / 2, Color(1, 0.2, 0.2))
	strip.resize(strip.get_width() * scale, strip.get_height() * scale, Image.INTERPOLATE_NEAREST)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(png).get_base_dir())
	strip.save_png(png)
	return ProjectSettings.globalize_path(png)


# --- skeleton clips ---------------------------------------------------------------------------------

func _skipped(clip: String) -> bool:
	var only: Array = config.get("clips", []) as Array
	return (config.get("skip_clips", []) as Array).has(clip) or (not only.is_empty() and not only.has(clip))


func check_clips(root: Node) -> void:
	var player := root.get_node_or_null(NodePath(str(config.get("player", "AnimationPlayer")))) as AnimationPlayer
	var skeleton := root.get_node_or_null(NodePath(str(config.get("skeleton", "")))) as Skeleton2D
	if player == null or skeleton == null:
		if config.has("skeleton"):
			findings.append(GVFinding.new("anim2d", GVFinding.FAIL, "", "no %s" % ("AnimationPlayer at '%s'" % config.get("player", "AnimationPlayer") if player == null else "Skeleton2D at '%s'" % config.get("skeleton"))))
		return
	var bones: Array[Bone2D] = []
	for found: Node in skeleton.find_children("*", "Bone2D", true, false):
		bones.append(found as Bone2D)
	var feet: Array[Node2D] = []
	for name: Variant in config.get("feet", []) as Array:
		var foot := skeleton.find_child(str(name), true, false) as Node2D
		if foot == null:
			findings.append(GVFinding.new("anim2d", GVFinding.FAIL, "", "no foot bone '%s' under %s" % [name, skeleton.name]))
		else:
			feet.append(foot)
	player.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	var fps: float = float(config.get("fps", 30))
	for clip: StringName in player.get_animation_list():
		if _skipped(str(clip)):
			continue
		clips_seen += 1
		var anim: Animation = player.get_animation(clip)
		# A clip that doesn't key a bone must not inherit the last clip's pose.
		for b: Bone2D in bones:
			b.apply_rest()
		player.play(clip)
		var steps: int = maxi(1, ceili(anim.length * fps))
		var looping: bool = anim.loop_mode != Animation.LOOP_NONE
		var samples: Array[Dictionary] = []
		for i: int in steps + 1:
			var t: float = minf(i / fps, anim.length - (0.0005 if looping else 0.0))
			player.seek(t, true)
			samples.append(_sample(root, bones, feet))
		player.stop()
		frames_looked += samples.size()
		_judge(str(clip), samples, looping, root)


func _sample(root: Node, bones: Array[Bone2D], feet: Array[Node2D]) -> Dictionary:
	var rot: Dictionary = {}
	var pos: Dictionary = {}
	for b: Bone2D in bones:
		rot[b.name] = b.global_rotation
		pos[b.name] = b.global_position
	var lowest: float = -INF
	for f: Node2D in feet:
		lowest = maxf(lowest, f.global_position.y)
	var gaps: Array[float] = []
	for spec: Variant in config.get("held", []) as Array:
		var h: Dictionary = spec as Dictionary
		var item := root.get_node_or_null(NodePath(str(h.get("item", "")))) as Node2D
		var hand := root.find_child(str(h.get("hand", "")), true, false) as Node2D
		var grip: Node2D = item.get_node_or_null(NodePath(str(h.get("grip", "Grip")))) as Node2D if item != null else null
		gaps.append(grip.global_position.distance_to(hand.global_position) if grip != null and hand != null else -1.0)
	return {"rot": rot, "pos": pos, "foot": lowest, "gaps": gaps}


func _judge(clip: String, samples: Array[Dictionary], looping: bool, root: Node) -> void:
	var floor_y: float = float(config.get("floor_y", 0.0))
	var airborne: bool = (config.get("airborne", []) as Array).has(clip)
	var worst_sink: float = 0.0
	var nearest: float = INF
	var worst_pop: float = 0.0
	var pop_bone: String = ""
	var pop_frame: int = 0
	for i: int in samples.size():
		var s: Dictionary = samples[i]
		var foot: float = float(s["foot"])
		if foot > -INF:
			worst_sink = maxf(worst_sink, foot - floor_y)
			nearest = minf(nearest, absf(foot - floor_y) if foot >= floor_y else floor_y - foot)
		if i > 0:
			var prev: Dictionary = samples[i - 1]["rot"] as Dictionary
			for bone: Variant in s["rot"] as Dictionary:
				var turn: float = absf(rad_to_deg(angle_difference(float(prev[bone]), float((s["rot"] as Dictionary)[bone]))))
				if turn > worst_pop:
					worst_pop = turn
					pop_bone = str(bone)
					pop_frame = i
	var count: int = findings.size()
	if not (config.get("feet", []) as Array).is_empty():
		if worst_sink > limit("sink", 2.0):
			findings.append(GVFinding.new("foot_sink", GVFinding.FAIL, "animation", "\"%s\": a foot goes %.1f px below the floor" % [clip, worst_sink]))
		elif not airborne and nearest > limit("float", 4.0) and nearest < INF:
			findings.append(GVFinding.new("foot_float", GVFinding.FAIL, "animation", "\"%s\": the feet never touch the floor (closest %.1f px above; list it in \"airborne\" if that's meant)" % [clip, nearest]))
	if worst_pop > limit("pop_deg", 30.0):
		findings.append(GVFinding.new("pop", GVFinding.WARN, "animation", "\"%s\": %s turns %.0f° in one frame (frame %d)" % [clip, pop_bone, worst_pop, pop_frame]))
	if looping and samples.size() > 1:
		var a: Dictionary = samples[0]
		var b: Dictionary = samples[samples.size() - 1]
		var off: PackedStringArray = []
		for bone: Variant in a["rot"] as Dictionary:
			var deg: float = absf(rad_to_deg(angle_difference(float((a["rot"] as Dictionary)[bone]), float((b["rot"] as Dictionary)[bone]))))
			var px: float = ((a["pos"] as Dictionary)[bone] as Vector2).distance_to((b["pos"] as Dictionary)[bone] as Vector2)
			if deg > limit("loop_deg", 5.0) or px > limit("loop_px", 2.0):
				off.append("%s %.0f° %.0f px" % [bone, deg, px])
		if not off.is_empty():
			findings.append(GVFinding.new("loop", GVFinding.WARN, "animation", "\"%s\" loops but its end doesn't meet its start: %s" % [clip, ", ".join(off)]))
	var held: Array = config.get("held", []) as Array
	for h: int in held.size():
		var worst_gap: float = 0.0
		for s: Dictionary in samples:
			worst_gap = maxf(worst_gap, float((s["gaps"] as Array)[h]))
		var spec: Dictionary = held[h] as Dictionary
		if worst_gap > float(spec.get("max_gap", 3.0)):
			findings.append(GVFinding.new("held_grip", GVFinding.FAIL, "animation", "\"%s\": %s's grip drifts %.1f px from %s" % [clip, str(spec.get("item")).get_file(), worst_gap, spec.get("hand")]))
	lines.append("%-30s %d frames%s" % ["clip \"%s\"" % clip, samples.size(), "" if findings.size() == count else "  (%d problem(s))" % (findings.size() - count)])

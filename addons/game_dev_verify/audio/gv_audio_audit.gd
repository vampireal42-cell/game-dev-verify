class_name GVAudioAudit
extends RefCounted
## Audio checks: loudness (approximate integrated LUFS, ITU-R BS.1770 K-weighting and gating) and peak
## per category; sounds referenced but missing and files nothing uses; players on buses that don't
## exist or the wrong bus; 3D sounds heard too far or not far enough; and "fired on cue" (run a scene,
## call a method, expect sounds to start). Config:
##   "files": ["res://audio/**"], "roots": ["res://"], "skip": ["res://addons"]
##   "categories": {"ui": {"match": ["*/ui/*"], "lufs": [-26, -16], "peak_db": -1.0}}   first match wins
##   "bus_for": {"*/ui/*": "UI"}             a stream path glob -> the bus its players should use
##   "range_3d": [5, 120], "audible_db": -40  how far a 3D sound should carry (metres, at this level)
##   "range_2d": [200, 3000]                 how far a 2D sound carries (its max_distance, px)
##   "max_seconds": 30                       longest sound measured (compressed ones play in real time)
##   "cues": [{"scene": "res://door.tscn", "call": {"node": "Door", "method": "open"}, "expect": ["*door*"], "within": 1.0}]

const AUDIO_GLOBS: PackedStringArray = ["*.wav", "*.ogg", "*.mp3"]

var config: Dictionary
var host: Node
var findings: Array[GVFinding] = []
var lines: PackedStringArray = []
var counts: Dictionary = {"files": 0, "measured": 0, "players": 0, "cues": 0}


func _init(audio_config: Dictionary, host_node: Node) -> void:
	config = audio_config
	host = host_node


func run() -> void:
	var files: PackedStringArray = []
	for p: String in GVAssetAudit.expand(config.get("files", ["res://"]) as Array):
		if GVTool.matches(p, AUDIO_GLOBS):
			files.append(p)
	for path: String in files:
		counts["files"] = int(counts["files"]) + 1
		await check_loudness(path)
	check_references(files)
	check_players()
	for cue: Variant in config.get("cues", []) as Array:
		await check_cue(cue as Dictionary)


# --- loudness ----------------------------------------------------------------------------------------

func category_for(path: String) -> Dictionary:
	var cats: Dictionary = config.get("categories", {}) as Dictionary
	for name: Variant in cats:
		var c: Dictionary = cats[name] as Dictionary
		if GVTool.matches(path, c.get("match", ["*"]) as Array):
			var out: Dictionary = c.duplicate()
			out["name"] = str(name)
			return out
	return {}


func check_loudness(path: String) -> void:
	var stream: AudioStream = ResourceLoader.load(path) as AudioStream
	if stream == null:
		return
	var max_seconds: float = float(config.get("max_seconds", 30.0))
	var length: float = stream.get_length()
	var channels: Array[PackedFloat32Array] = []
	var rate: float = 44100.0
	if stream is AudioStreamWAV and (stream as AudioStreamWAV).format in [AudioStreamWAV.FORMAT_8_BITS, AudioStreamWAV.FORMAT_16_BITS]:
		var wav := stream as AudioStreamWAV
		rate = float(wav.mix_rate)
		channels = decode_wav(wav, max_seconds)
	elif length > 0.0 and length <= max_seconds:
		rate = AudioServer.get_mix_rate()
		channels = await capture(stream, length)
		if channels.size() == 2 and _same(channels[0], channels[1]):
			channels = [channels[0]]  # a mono sound comes back as two equal channels; count it once
	else:
		lines.append("%-30s not measured (%s)" % [path.get_file(), "longer than %.0f s" % max_seconds if length > max_seconds else "unknown length"])
		return
	if channels.is_empty() or channels[0].is_empty():
		lines.append("%-30s not measured (no samples)" % path.get_file())
		return
	counts["measured"] = int(counts["measured"]) + 1
	var peak: float = 0.0
	for ch: PackedFloat32Array in channels:
		for s: float in ch:
			peak = maxf(peak, absf(s))
	var peak_db: float = linear_to_db(peak) if peak > 0.0 else -INF
	var lufs: float = loudness(channels, rate)
	var cat: Dictionary = category_for(path)
	lines.append("%-30s %-8s %6.1f LUFS  peak %6.1f dBFS  %.2f s" % [path.get_file(), cat.get("name", "-"), lufs, peak_db, length])
	if cat.has("lufs"):
		var r: Array = cat["lufs"] as Array
		if lufs < float(r[0]) or lufs > float(r[1]):
			findings.append(GVFinding.new("loudness", GVFinding.WARN, "sound", "%s is %.1f LUFS; %s sounds should be %s to %s (%s)" % [path.get_file(), lufs, cat["name"], r[0], r[1], "too loud" if lufs > float(r[1]) else "too quiet"]))
	if peak_db > float(cat.get("peak_db", -0.1)):
		findings.append(GVFinding.new("peak", GVFinding.FAIL if peak >= 0.999 else GVFinding.WARN, "sound", "%s peaks at %.1f dBFS%s (limit %s)" % [path.get_file(), peak_db, ": it clips" if peak >= 0.999 else "", cat.get("peak_db", -0.1)]))


## Samples of a PCM WAV as floats per channel (at most max_seconds).
static func decode_wav(wav: AudioStreamWAV, max_seconds: float) -> Array[PackedFloat32Array]:
	var stereo: bool = wav.stereo
	var bytes: int = 2 if wav.format == AudioStreamWAV.FORMAT_16_BITS else 1
	var frame: int = bytes * (2 if stereo else 1)
	var data: PackedByteArray = wav.data
	var frames: int = mini(data.size() / frame, int(max_seconds * wav.mix_rate))
	var out: Array[PackedFloat32Array] = [PackedFloat32Array()]
	if stereo:
		out.append(PackedFloat32Array())
	for c: int in out.size():
		out[c].resize(frames)
	for i: int in frames:
		for c: int in out.size():
			var at: int = i * frame + c * bytes
			out[c][i] = data.decode_s16(at) / 32768.0 if bytes == 2 else data.decode_s8(at) / 128.0
	return out


static func _same(a: PackedFloat32Array, b: PackedFloat32Array) -> bool:
	if a.size() != b.size():
		return false
	for i: int in range(0, a.size(), 7):
		if absf(a[i] - b[i]) > 0.0001:
			return false
	return true


## Plays `stream` into a capture effect on a muted measuring bus (real time) and returns its samples.
func capture(stream: AudioStream, seconds: float) -> Array[PackedFloat32Array]:
	var bus: int = AudioServer.get_bus_index("GVMeasure")
	if bus < 0:
		bus = AudioServer.bus_count
		AudioServer.add_bus()
		AudioServer.set_bus_name(bus, "GVMeasure")
		AudioServer.add_bus_effect(bus, AudioEffectCapture.new())
		AudioServer.set_bus_send(bus, "")
	var cap := AudioServer.get_bus_effect(bus, 0) as AudioEffectCapture
	cap.buffer_length = maxf(seconds + 0.5, 1.0)
	cap.clear_buffer()
	var player := AudioStreamPlayer.new()
	player.stream = stream
	player.bus = "GVMeasure"
	host.add_child(player)
	player.play()
	var left := PackedFloat32Array()
	var right := PackedFloat32Array()
	var started: int = Time.get_ticks_msec()
	while (player.playing or cap.get_frames_available() > 0) and (Time.get_ticks_msec() - started) / 1000.0 < seconds + 1.0:
		await host.get_tree().process_frame
		var got: PackedVector2Array = cap.get_buffer(cap.get_frames_available())
		for v: Vector2 in got:
			left.append(v.x)
			right.append(v.y)
	player.queue_free()
	# The recording starts and ends on mixer frames, so it holds silence around the sound: on a short sound
	# (a 40 ms click) that silence would pull its loudness down by several dB. Only the sound is measured.
	var first: int = 0
	var last: int = left.size() - 1
	while first <= last and absf(left[first]) < 1e-5 and absf(right[first]) < 1e-5:
		first += 1
	while last >= first and absf(left[last]) < 1e-5 and absf(right[last]) < 1e-5:
		last -= 1
	if first > last:
		return [PackedFloat32Array(), PackedFloat32Array()]
	return [left.slice(first, last + 1), right.slice(first, last + 1)]


## Approximate integrated loudness (LUFS) of the channels, BS.1770: K-weighting, 400 ms blocks with 75%
## overlap, absolute gate -70 LUFS and relative gate -10 LU.
static func loudness(channels: Array[PackedFloat32Array], rate: float) -> float:
	var shelf: PackedFloat64Array = _shelf(rate)
	var pass_: PackedFloat64Array = _highpass(rate)
	var weighted: Array[PackedFloat64Array] = []
	for ch: PackedFloat32Array in channels:
		weighted.append(_biquad(_biquad(ch, shelf), pass_))
	var n: int = weighted[0].size()
	var block: int = int(0.4 * rate)
	var step: int = int(0.1 * rate)
	var powers: PackedFloat64Array = []
	if n < block:
		powers.append(_block_power(weighted, 0, n))
	else:
		var at: int = 0
		while at + block <= n:
			powers.append(_block_power(weighted, at, block))
			at += step
	var above: PackedFloat64Array = []
	for p: float in powers:
		if p > 0.0 and -0.691 + 10.0 * log(p) / log(10.0) > -70.0:
			above.append(p)
	if above.is_empty():
		return -70.0
	var rel: float = -0.691 + 10.0 * log(_mean(above)) / log(10.0) - 10.0
	var gated: PackedFloat64Array = []
	for p: float in above:
		if -0.691 + 10.0 * log(p) / log(10.0) > rel:
			gated.append(p)
	return -0.691 + 10.0 * log(_mean(gated if not gated.is_empty() else above)) / log(10.0)


static func _mean(values: PackedFloat64Array) -> float:
	var sum: float = 0.0
	for v: float in values:
		sum += v
	return sum / values.size()


static func _block_power(channels: Array[PackedFloat64Array], from: int, size: int) -> float:
	var total: float = 0.0
	for ch: PackedFloat64Array in channels:
		var sum: float = 0.0
		for i: int in range(from, from + size):
			sum += ch[i] * ch[i]
		total += sum / size
	return total


## Biquad coefficients [b0, b1, b2, a1, a2], normalised by a0.
static func _shelf(rate: float) -> PackedFloat64Array:
	var a: float = pow(10.0, 4.0 / 40.0)
	var w0: float = TAU * 1500.0 / rate
	var alpha: float = sin(w0) / (2.0 * (1.0 / sqrt(2.0)))
	var c: float = cos(w0)
	var sa: float = 2.0 * sqrt(a) * alpha
	var a0: float = (a + 1.0) - (a - 1.0) * c + sa
	return PackedFloat64Array([a * ((a + 1.0) + (a - 1.0) * c + sa) / a0, -2.0 * a * ((a - 1.0) + (a + 1.0) * c) / a0,
		a * ((a + 1.0) + (a - 1.0) * c - sa) / a0, 2.0 * ((a - 1.0) - (a + 1.0) * c) / a0, ((a + 1.0) - (a - 1.0) * c - sa) / a0])


static func _highpass(rate: float) -> PackedFloat64Array:
	var w0: float = TAU * 38.0 / rate
	var alpha: float = sin(w0) / (2.0 * 0.5)
	var c: float = cos(w0)
	var a0: float = 1.0 + alpha
	return PackedFloat64Array([(1.0 + c) / 2.0 / a0, -(1.0 + c) / a0, (1.0 + c) / 2.0 / a0, -2.0 * c / a0, (1.0 - alpha) / a0])


static func _biquad(x: Variant, k: PackedFloat64Array) -> PackedFloat64Array:
	var src := PackedFloat64Array()
	if x is PackedFloat64Array:
		src = x
	else:
		for v: float in x as PackedFloat32Array:
			src.append(v)
	var out := PackedFloat64Array()
	out.resize(src.size())
	var x1: float = 0.0
	var x2: float = 0.0
	var y1: float = 0.0
	var y2: float = 0.0
	for i: int in src.size():
		var x0: float = src[i]
		var y0: float = k[0] * x0 + k[1] * x1 + k[2] * x2 - k[3] * y1 - k[4] * y2
		out[i] = y0
		x2 = x1
		x1 = x0
		y2 = y1
		y1 = y0
	return out


# --- references and players --------------------------------------------------------------------------

## Sounds the project's text refers to that don't exist, and audio files nothing refers to.
func check_references(files: PackedStringArray) -> void:
	var texts: PackedStringArray = []
	for path: String in GVTool.files(PackedStringArray(config.get("roots", ["res://"]) as Array), ["*.gd", "*.tscn", "*.tres", "*.json", "*.cfg"], PackedStringArray(config.get("skip", ["res://addons"]) as Array)):
		texts.append(FileAccess.get_file_as_string(path))
	var all_text: String = "\n".join(texts)
	var ref_re := RegEx.create_from_string("res://[^\"'\\s)]+\\.(?:wav|ogg|mp3)")
	var seen: Dictionary = {}
	for m: RegExMatch in ref_re.search_all(all_text):
		var p: String = m.get_string()
		if not seen.has(p) and not p.contains("*"):
			seen[p] = true
			if not ResourceLoader.exists(p):
				findings.append(GVFinding.new("sound_missing", GVFinding.FAIL, "sound", "%s is referred to but doesn't exist" % p))
	for path: String in files:
		var uid: int = ResourceLoader.get_resource_uid(path)
		if not all_text.contains(path) and (uid == ResourceUID.INVALID_ID or not all_text.contains(ResourceUID.id_to_text(uid))):
			findings.append(GVFinding.new("sound_unused", GVFinding.NOTE, "sound", "%s: nothing refers to it" % path))


## Every audio player in every scene: its bus exists and matches bus_for, and 3D ones carry a sane distance.
func check_players() -> void:
	var buses: Dictionary = {}
	for i: int in AudioServer.bus_count:
		buses[AudioServer.get_bus_name(i)] = true
	var bus_for: Dictionary = config.get("bus_for", {}) as Dictionary
	var range_3d: Array = config.get("range_3d", [5, 120]) as Array
	var audible_db: float = float(config.get("audible_db", -40.0))
	for path: String in GVTool.files(PackedStringArray(config.get("roots", ["res://"]) as Array), ["*.tscn"], PackedStringArray(config.get("skip", ["res://addons"]) as Array)):
		var scene: PackedScene = ResourceLoader.load(path, "PackedScene") as PackedScene
		if scene == null:
			continue
		var root: Node = scene.instantiate(PackedScene.GEN_EDIT_STATE_DISABLED)
		var saved_bus: Dictionary = saved_buses(scene)
		var players: Array[Node] = []
		for type: String in ["AudioStreamPlayer", "AudioStreamPlayer2D", "AudioStreamPlayer3D"]:
			players.append_array(root.find_children("*", type, true, false))
			if root.is_class(type):
				players.append(root)
		for node: Node in players:
			counts["players"] = int(counts["players"]) + 1
			var where: String = "%s: %s" % [path.get_file(), root.get_path_to(node)]
			# The bus getter answers "Master" for a bus that doesn't exist, so read what the scene saved.
			var key: String = str(root.get_path_to(node))
			var bus: String = str(saved_bus.get(key, node.get("bus")))
			if not buses.has(bus):
				findings.append(GVFinding.new("sound_bus", GVFinding.FAIL, "sound", "%s plays on bus '%s', which doesn't exist (Godot falls back to Master silently)" % [where, bus]))
			var stream := node.get("stream") as AudioStream
			var stream_path: String = stream.resource_path if stream != null else ""
			for glob: Variant in bus_for:
				if not stream_path.is_empty() and GVTool.matches(stream_path, [glob]) and bus != str(bus_for[glob]):
					findings.append(GVFinding.new("sound_bus", GVFinding.WARN, "sound", "%s plays %s on '%s'; it should be on '%s'" % [where, stream_path.get_file(), bus, bus_for[glob]]))
			if node is AudioStreamPlayer2D and config.has("range_2d"):
				var f2: GVFinding = range_2d(node as AudioStreamPlayer2D, where, config["range_2d"] as Array)
				if f2 != null:
					findings.append(f2)
			if node is AudioStreamPlayer3D:
				var p3 := node as AudioStreamPlayer3D
				var reach: float = audible_distance(p3, audible_db)
				if is_inf(reach):
					findings.append(GVFinding.new("sound_range", GVFinding.WARN, "sound", "%s can be heard at any distance (set max_distance or an attenuation model)" % where))
				elif reach > float(range_3d[1]) or reach < float(range_3d[0]):
					findings.append(GVFinding.new("sound_range", GVFinding.WARN, "sound", "%s is heard out to %.0f m (expected %s to %s m)" % [where, reach, range_3d[0], range_3d[1]]))
		root.free()


## A 2D player is silent past max_distance; is that within `limits` [min, max] px?
static func range_2d(p: AudioStreamPlayer2D, where: String, limits: Array) -> GVFinding:
	if p.max_distance > float(limits[1]) or p.max_distance < float(limits[0]):
		return GVFinding.new("sound_range", GVFinding.WARN, "sound", "%s is heard out to %.0f px (expected %s to %s px; set max_distance)" % [where, p.max_distance, limits[0], limits[1]])
	return null


## The bus name each node of the scene saved, keyed by its path from the root ("." for the root).
static func saved_buses(scene: PackedScene) -> Dictionary:
	var out: Dictionary = {}
	var state: SceneState = scene.get_state()
	for i: int in state.get_node_count():
		for p: int in state.get_node_property_count(i):
			if state.get_node_property_name(i, p) == &"bus":
				var path: String = str(state.get_node_path(i)).trim_prefix("./")
				out[path if not path.is_empty() else "."] = str(state.get_node_property_value(i, p))
	return out


## How far a 3D player is heard above `level_db`, from its attenuation model, unit size, volume and
## max distance (Godot's formulas). INF when nothing limits it.
static func audible_distance(p: AudioStreamPlayer3D, level_db: float) -> float:
	var reach: float = INF
	var headroom: float = p.volume_db - level_db
	match p.attenuation_model:
		AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE:
			reach = p.unit_size * pow(10.0, headroom / 20.0)
		AudioStreamPlayer3D.ATTENUATION_INVERSE_SQUARE_DISTANCE:
			reach = p.unit_size * pow(10.0, headroom / 40.0)
		AudioStreamPlayer3D.ATTENUATION_LOGARITHMIC:
			reach = p.unit_size * exp(headroom / 20.0)
	if p.max_distance > 0.0:
		reach = minf(reach, p.max_distance)
	return reach


# --- fired on cue ------------------------------------------------------------------------------------

func check_cue(cue: Dictionary) -> void:
	var path: String = str(cue.get("scene", ""))
	var scene: PackedScene = load(path) as PackedScene if ResourceLoader.exists(path) else null
	if scene == null:
		findings.append(GVFinding.new("cue", GVFinding.FAIL, "", "cue scene not found: %s" % path))
		return
	counts["cues"] = int(counts["cues"]) + 1
	var root: Node = scene.instantiate()
	var spy := GVAudioSpy.new()
	host.add_child(spy)
	host.add_child(root)
	await host.get_tree().process_frame
	var call: Dictionary = cue.get("call", {}) as Dictionary
	var target: Node = root.get_node_or_null(str(call.get("node", ".")))
	var since: float = spy.now()
	if target == null or not target.has_method(str(call.get("method", ""))):
		findings.append(GVFinding.new("cue", GVFinding.FAIL, "", "%s: can't call %s on %s" % [path, call.get("method", ""), call.get("node", ".")]))
	else:
		target.callv(str(call["method"]), call.get("args", []) as Array)
		var within: float = float(cue.get("within", 1.0))
		var started: int = Time.get_ticks_msec()
		while (Time.get_ticks_msec() - started) / 1000.0 < within:
			await host.get_tree().process_frame
		for glob: Variant in cue.get("expect", []) as Array:
			if spy.starts(str(glob), since).is_empty():
				findings.append(GVFinding.new("cue", GVFinding.FAIL, "sound", "%s: calling %s() should play a sound matching '%s' within %.1f s; played: %s" % [path, call["method"], glob, within, ", ".join(spy.started_names(since)) if not spy.started_names(since).is_empty() else "nothing"]))
		for glob: Variant in cue.get("expect_not", []) as Array:
			if not spy.starts(str(glob), since).is_empty():
				findings.append(GVFinding.new("cue", GVFinding.FAIL, "sound", "%s: calling %s() played '%s', which it shouldn't" % [path, call["method"], glob]))
	lines.append("cue %s %s(): played %s" % [path.get_file(), call.get("method", ""), ", ".join(spy.started_names(since))])
	root.queue_free()
	spy.queue_free()

extends GVTest
## The audio audit on the example sounds and door scene.


func _texts(audit: GVAudioAudit, check: String) -> PackedStringArray:
	var out: PackedStringArray = []
	for f: GVFinding in audit.findings:
		if f.check == check:
			out.append(f.text)
	return out


func _audit() -> GVAudioAudit:
	var errors: PackedStringArray = []
	var audit := GVAudioAudit.new(GVConfig.load_json("res://examples/audio/audio.json", errors), stage)
	await audit.run()
	return audit


func test_loudness_and_peaks() -> void:
	var a: GVAudioAudit = await _audit()
	assert_eq(a.counts["measured"], 5)
	assert_any_contains(_texts(a, "loudness"), "alarm_too_loud.wav is ")
	assert_any_contains(_texts(a, "loudness"), "whisper_too_quiet.wav is ")
	assert_any_contains(_texts(a, "peak"), "alarm_too_loud.wav peaks at 0.0 dBFS: it clips")
	var all: PackedStringArray = []
	for f: GVFinding in a.findings:
		all.append(f.text)
	assert_none_contains(all, "click_ui.wav is", "the click is in range")


func test_loudness_numbers() -> void:
	# A full-scale 1 kHz sine is about -3 LUFS (K-weighting adds ~0.7 dB at 1 kHz to the -3 dB of a sine).
	var sine := PackedFloat32Array()
	for i: int in 48000:
		sine.append(sin(TAU * 1000.0 * i / 48000.0))
	var lufs: float = GVAudioAudit.loudness([sine], 48000.0)
	assert_almost(lufs, -3.0, 0.5, "got %.2f" % lufs)
	var quiet := PackedFloat32Array()
	for v: float in sine:
		quiet.append(v * 0.1)
	assert_almost(GVAudioAudit.loudness([quiet], 48000.0), lufs - 20.0, 0.2, "-20 dB of gain is -20 LU")


func test_references_and_players() -> void:
	var a: GVAudioAudit = await _audit()
	assert_any_contains(_texts(a, "sound_missing"), "res://examples/audio/sounds/knock.wav is referred to but doesn't exist")
	assert_any_contains(_texts(a, "sound_unused"), "hum_unused.wav")
	assert_any_contains(_texts(a, "sound_bus"), "door.tscn: Alarm plays on bus 'Alarms', which doesn't exist")
	var ranges: PackedStringArray = _texts(a, "sound_range")
	assert_any_contains(ranges, "door.tscn: Alarm is heard out to 1000 m")
	assert_any_contains(ranges, "door.tscn: Whisper is heard out to 2 m")
	assert_none_contains(ranges, "OpenSound", "40 m is in range")


func test_cue_and_spy() -> void:
	var a: GVAudioAudit = await _audit()
	assert_eq(_texts(a, "cue"), PackedStringArray(), "open() plays the door sound")
	assert_any_contains(a.lines, "cue door.tscn open(): played door_open.wav")
	var cue: Dictionary = {"scene": "res://examples/audio/door.tscn", "call": {"node": ".", "method": "open"}, "expect": ["*bell*"], "within": 0.2}
	var b := GVAudioAudit.new({"files": []}, stage)
	await b.check_cue(cue)
	assert_any_contains(_texts(b, "cue"), "should play a sound matching '*bell*' within 0.2 s; played: door_open.wav")


func test_capture_measures_like_decoding() -> void:
	# The real-time capture path (used for OGG, MP3 and compressed WAV) agrees with direct PCM decoding.
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = 44100
	var data := PackedByteArray()
	data.resize(44100 * 2)
	for i: int in 44100:
		data.encode_s16(i * 2, int(sin(TAU * 1000.0 * i / 44100.0) * 6500.0))
	wav.data = data
	var a := GVAudioAudit.new({}, stage)
	var direct: float = GVAudioAudit.loudness(GVAudioAudit.decode_wav(wav, 30.0), 44100.0)
	assert_almost(direct, -17.0, 1.0, "a 0.2 amplitude 1 kHz sine: %.1f" % direct)
	var captured: Array[PackedFloat32Array] = await a.capture(wav, wav.get_length())
	assert_true(captured[0].size() > 30000, "captured %d frames" % captured[0].size())
	var mono: Array[PackedFloat32Array] = [captured[0]]
	assert_almost(GVAudioAudit.loudness(mono, AudioServer.get_mix_rate()), direct, 1.0)

extends Node3D
## An example door: open() plays its sound; knock() refers to a sound file that doesn't exist.


func open() -> void:
	($OpenSound as AudioStreamPlayer3D).play()


func knock() -> void:
	var sound: AudioStream = load("res://examples/audio/sounds/knock.wav")
	($OpenSound as AudioStreamPlayer3D).stream = sound

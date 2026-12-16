extends Node3D
## Example of a costly per-frame script: busy-waits `cost_ms` every frame, and once every
## `spike_every` frames (0 = never) for `spike_ms`, to show up in the probe's script list and hitches.

@export var cost_ms: float = 1.5
@export var spike_every: int = 0
@export var spike_ms: float = 40.0

var _frame: int = 0


func _process(_delta: float) -> void:
	_frame += 1
	var wait_ms: float = cost_ms
	if spike_every > 0 and _frame % spike_every == 0:
		wait_ms = spike_ms
	var until: int = Time.get_ticks_usec() + int(wait_ms * 1000.0)
	while Time.get_ticks_usec() < until:
		pass

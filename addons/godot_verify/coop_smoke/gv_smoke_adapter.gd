class_name GVSmokeAdapter
extends Node
## The part of the co-op smoke test your game writes. Extend this, override what you need, and name
## the script in the smoke config's "adapter". One copy runs in every peer (host and each client),
## added under the peer runner as a child named "Adapter" before the network connects, so its
## nodes have the same paths on every peer (needed for RPCs, spawners and synchronizers).
##
## The runner calls, on every peer, in step order:
##   smoke_step(action, args)  do one thing ("setup", "move", ...); may await
##   smoke_state()             report what this peer sees now, as a JSON-friendly Dictionary
## The host then checks every peer's state against the step's expectations.

## "host" or "client".
var role: String = ""
## 0 for the host, 1..N for the clients.
var index: int = 0


## Does one named action on this peer. The default knows none and reports it.
func smoke_step(action: String, _args: Dictionary) -> void:
	push_error("smoke adapter: unknown action '%s'" % action)


## What this peer sees now. Keys are compared by the step expectations ("players": 2, ...).
func smoke_state() -> Dictionary:
	return {}


## Called on a client just before it leaves on purpose ("_gv_leave"): stop sending (synchronizers,
## RPC streams) the way the game should when a player quits. Under lag, packets about a peer that has
## already gone reach the others late, and Godot logs errors for them ("pinfo is null").
func smoke_leave() -> void:
	pass

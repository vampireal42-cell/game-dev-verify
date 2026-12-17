extends Node3D
## The holder from holder.tscn, but holding the rifle the way many games do: in code, every frame,
## from the hand bone (no BoneAttachment3D). The offset starts wrong (10 cm out of the palm, pointing
## away); the runtime grip fit finds the correction to put under the rifle's mesh and markers.

const OFFSET: Transform3D = Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -0.1))

@onready var skeleton: Skeleton3D = $Holder/Skeleton3D
var rifle: Node3D


func _ready() -> void:
	rifle = $Holder/Skeleton3D/HandAttachment/Rifle
	rifle.reparent(self, false)
	($Holder/AnimationPlayer as AnimationPlayer).play(&"hold")


func _process(_delta: float) -> void:
	var hand: int = skeleton.find_bone("RightHand")
	rifle.global_transform = skeleton.global_transform * skeleton.get_bone_global_pose(hand) * OFFSET

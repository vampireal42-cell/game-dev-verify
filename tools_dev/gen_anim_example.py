"""Writes examples/anim/stick.tscn: a neutral stick figure with clips that are right and clips that are
deliberately wrong, for the animation check's example and tests. Run: python tools_dev/gen_anim_example.py"""
import math, os

# name, parent index, rest position (local)
BONES = [
    ("Hips", -1, (0, 1.0, 0)),
    ("Spine", 0, (0, 0.3, 0)),
    ("Head", 1, (0, 0.3, 0)),
    ("LeftUpLeg", 0, (0.1, -0.05, 0)),
    ("LeftLeg", 3, (0, -0.45, 0)),
    ("LeftFoot", 4, (0, -0.45, 0)),
    ("RightUpLeg", 0, (-0.1, -0.05, 0)),
    ("RightLeg", 6, (0, -0.45, 0)),
    ("RightFoot", 7, (0, -0.45, 0)),
    ("RightArm", 1, (-0.2, 0.25, 0)),
    ("RightForeArm", 9, (-0.25, 0, 0)),
    ("RightHand", 10, (-0.25, 0, 0)),
]
REST = {n: p for n, _, p in BONES}


def quat_axis(axis, deg):
    h = math.radians(deg) / 2
    s = math.sin(h)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(h))


def f(v):
    return ("%g" % round(v, 5))


class Clip:
    def __init__(self, name, length, loop):
        self.name, self.length, self.loop, self.tracks = name, length, loop, []

    def pos(self, bone, keys):  # keys: [(t, (x,y,z))]
        self.tracks.append(("position_3d", "Skeleton3D:" + bone, [k for t, p in keys for k in (t, 1, *p)]))
        return self

    def rot(self, bone, keys):  # keys: [(t, quat)]
        self.tracks.append(("rotation_3d", "Skeleton3D:" + bone, [k for t, q in keys for k in (t, 1, *q)]))
        return self

    def method(self, name, times):
        self.tracks.append(("method", name, times))
        return self

    def text(self, rid):
        out = ['[sub_resource type="Animation" id="%s"]' % rid, 'resource_name = "%s"' % self.name,
               "length = %s" % f(self.length), "loop_mode = %d" % (1 if self.loop else 0)]
        for i, (kind, path, keys) in enumerate(self.tracks):
            p = "tracks/%d/" % i
            if kind == "method":
                out += [p + 'type = "method"', p + "imported = false", p + "enabled = true", p + 'path = NodePath(".")',
                        p + "interp = 1", p + "loop_wrap = true",
                        p + 'keys = {"times": PackedFloat32Array(%s), "transitions": PackedFloat32Array(%s), "values": [%s]}' % (
                            ", ".join(f(t) for t in keys), ", ".join("1" for _ in keys),
                            ", ".join('{"args": [], "method": &"%s"}' % path for _ in keys))]
            else:
                out += [p + 'type = "%s"' % kind, p + "imported = false", p + "enabled = true",
                        p + 'path = NodePath("%s")' % path, p + "interp = 1", p + "loop_wrap = true",
                        p + "keys = PackedFloat32Array(%s)" % ", ".join(f(k) for k in keys)]
        return "\n".join(out) + "\n"


def foot(side, phase, lift=0.1, stride=0.25, sink=0.0):
    """In-place walk at 1 m/s, facing +Z: planted for half the cycle while the foot moves back."""
    x, y, z = REST[side + "Foot"]
    keys = []
    for t, (dz, dy) in [(0.0, (stride, 0)), (0.5, (-stride, 0)), (0.75, (0, lift)), (0.95, (stride, 0.03)), (1.0, (stride, 0))]:
        tt = (t + phase) % 1.0
        keys.append((tt, (x, y + dy, z + dz)))
    keys.sort()
    # keep the cycle closed: add both ends
    if keys[0][0] > 0:
        keys.insert(0, (0.0, keys[-1][1]))
    if keys[-1][0] < 1.0:
        keys.append((1.0, keys[0][1]))
    return keys


clips = [
    Clip("idle", 1.0, True).pos("Hips", [(0, REST["Hips"]), (1, REST["Hips"])]),
    Clip("walk", 1.0, True).pos("LeftFoot", foot("Left", 0.0)).pos("RightFoot", foot("Right", 0.5)).method("footstep", [0.0, 0.5]),
    # wrong on purpose:
    Clip("walk_sink", 1.0, True).pos("LeftFoot", [(0, (0, -0.45, 0)), (0.5, (0, -0.53, 0)), (1, (0, -0.45, 0))]).method("footstep", [0.3]),
    Clip("slide", 1.0, True).pos("LeftFoot", [(0, (0, -0.45, 0)), (0.5, (0.3, -0.45, 0)), (1, (0, -0.45, 0))]),
    Clip("hover", 1.0, True).pos("Hips", [(0, (0, 1.3, 0)), (1, (0, 1.3, 0))]),
    Clip("pop", 1.0, True).rot("Spine", [(0, (0, 0, 0, 1)), (1, quat_axis((0, 1, 0), 30))])
        .rot("Head", [(0, (0, 0, 0, 1)), (0.49, (0, 0, 0, 1)), (0.5, quat_axis((0, 1, 0), 90)), (1, quat_axis((0, 1, 0), 90))]),
    # the arm swings forward and the forearm folds in: the gun ends up through the chest
    Clip("aim_through_body", 1.0, False).rot("RightArm", [(0, (0, 0, 0, 1)), (1, quat_axis((0, 1, 0), 90))])
        .rot("RightForeArm", [(0, (0, 0, 0, 1)), (1, quat_axis((0, 1, 0), 90))]),
]

ids = {c.name: "anim_%s" % c.name for c in clips}
lines = ['[gd_scene format=3]', '', '[ext_resource type="Script" path="res://examples/anim/stick.gd" id="script"]', '']
lines.append('[sub_resource type="BoxMesh" id="gun_mesh"]\nsize = Vector3(0.06, 0.12, 0.4)\n')
for c in clips:
    lines.append(c.text(ids[c.name]))
lines.append('[sub_resource type="AnimationLibrary" id="lib"]\n_data = {%s}\n' % ", ".join('&"%s": SubResource("%s")' % (c.name, ids[c.name]) for c in clips))
# State machine: Start -> idle <-> walk, idle -> aim; "orphan" can't be reached; walk -> idle snaps (0 s).
for s in ["idle", "walk", "aim", "orphan"]:
    clip = {"aim": "aim_through_body", "orphan": "hover"}.get(s, s)
    lines.append('[sub_resource type="AnimationNodeAnimation" id="n_%s"]\nanimation = &"%s"\n' % (s, clip))
trans = [("Start", "idle", 0.0), ("idle", "walk", 0.2), ("walk", "idle", 0.0), ("idle", "aim", 0.15), ("aim", "idle", 0.15)]
for i, (a, b, x) in enumerate(trans):
    lines.append('[sub_resource type="AnimationNodeStateMachineTransition" id="t%d"]\nxfade_time = %s\n' % (i, f(x)))
sm = ['[sub_resource type="AnimationNodeStateMachine" id="sm"]']
for i, s in enumerate(["idle", "walk", "aim", "orphan"]):
    sm += ['states/%s/node = SubResource("n_%s")' % (s, s), 'states/%s/position = Vector2(%d, 100)' % (s, 200 + 150 * i)]
sm.append("transitions = [%s]" % ", ".join('"%s", "%s", SubResource("t%d")' % (a, b, i) for i, (a, b, _) in enumerate(trans)))
lines.append("\n".join(sm) + "\n")

lines.append('[node name="Stick" type="Node3D"]\nscript = ExtResource("script")\n')
sk = ['[node name="Skeleton3D" type="Skeleton3D" parent="."]']
for i, (n, p, pos) in enumerate(BONES):
    b = "bones/%d/" % i
    sk += [b + 'name = "%s"' % n, b + "parent = %d" % p, b + "rest = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, %s, %s, %s)" % tuple(f(v) for v in pos),
           b + "enabled = true", b + "position = Vector3(%s, %s, %s)" % tuple(f(v) for v in pos),
           b + "rotation = Quaternion(0, 0, 0, 1)", b + "scale = Vector3(1, 1, 1)"]
lines.append("\n".join(sk) + "\n")
lines.append('[node name="HandAttachment" type="BoneAttachment3D" parent="Skeleton3D"]\nbone_name = "RightHand"\nbone_idx = 11\n')
lines.append('[node name="Gun" type="Node3D" parent="Skeleton3D/HandAttachment"]\n')
lines.append('[node name="Mesh" type="MeshInstance3D" parent="Skeleton3D/HandAttachment/Gun"]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0.15)\nmesh = SubResource("gun_mesh")\n')
lines.append('[node name="Grip" type="Marker3D" parent="Skeleton3D/HandAttachment/Gun"]\n')
lines.append('[node name="AnimationPlayer" type="AnimationPlayer" parent="."]\nlibraries = {&"": SubResource("lib")}\n')
lines.append('[node name="AnimationTree" type="AnimationTree" parent="."]\nactive = false\ntree_root = SubResource("sm")\nanim_player = NodePath("../AnimationPlayer")\n')

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(here, "examples", "anim", "stick.tscn"), "w", newline="\n") as fh:
    fh.write("\n".join(lines))
print("wrote examples/anim/stick.tscn")

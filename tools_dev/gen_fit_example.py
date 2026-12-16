"""Writes examples/fit/holder.tscn: a neutral figure that holds a rifle in two hands, with the rifle
attached wrong on purpose (turned sideways, into the chest) for the grip-fit solver, and clips where
limbs pass through the body for the limb clipping check. The arms are posed with two-bone IK, so the
right answer is known: the rifle level, pointing +Z, grip in the right hand, foregrip in the left.
Run: python tools_dev/gen_fit_example.py"""
import math, os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "fit")
ARM = 0.33
BONES = [  # name, parent, rest position (local)
    ("Hips", -1, (0, 1.0, 0)), ("Spine", 0, (0, 0.3, 0)), ("Head", 1, (0, 0.3, 0)),
    ("LeftUpLeg", 0, (0.1, -0.05, 0)), ("LeftLeg", 3, (0, -0.45, 0)), ("LeftFoot", 4, (0, -0.45, 0)),
    ("RightUpLeg", 0, (-0.1, -0.05, 0)), ("RightLeg", 6, (0, -0.45, 0)), ("RightFoot", 7, (0, -0.45, 0)),
    ("LeftArm", 1, (0.18, 0.25, 0)), ("LeftForeArm", 9, (ARM, 0, 0)), ("LeftHand", 10, (ARM, 0, 0)),
    ("RightArm", 1, (-0.18, 0.25, 0)), ("RightForeArm", 12, (-ARM, 0, 0)), ("RightHand", 13, (-ARM, 0, 0)),
]
IDX = {b[0]: i for i, b in enumerate(BONES)}


# --- small vector and quaternion helpers (x, y, z, w) ---
def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def mul(a, k): return tuple(x * k for x in a)
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a): return mul(a, 1.0 / math.sqrt(dot(a, a)))
def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)
def qinv(q): return (-q[0], -q[1], -q[2], q[3])
def qrot(q, v): return qmul(qmul(q, (*v, 0.0)), qinv(q))[:3]
def qaxis(axis, deg):
    h = math.radians(deg) / 2
    return (*mul(norm(axis), math.sin(h)), math.cos(h))
def arc(u, v):
    u, v = norm(u), norm(v)
    c = cross(u, v); w = 1.0 + dot(u, v)
    if w < 1e-6:
        return (0.0, 1.0, 0.0, 0.0)
    return tuple(x / math.sqrt(dot(c, c) + w * w) for x in (*c, w))


def two_bone(shoulder, rest_dir, target, pole):
    """Local rotations (upper, fore) that put the hand on target with the elbow toward pole."""
    d = sub(target, shoulder); dist = math.sqrt(dot(d, d))
    u = norm(d)
    cos_a = max(-1.0, min(1.0, (ARM * ARM + dist * dist - ARM * ARM) / (2 * ARM * dist)))
    v = norm(sub(pole, mul(u, dot(pole, u))))
    elbow = add(shoulder, mul(add(mul(u, cos_a), mul(v, math.sqrt(1 - cos_a * cos_a))), ARM))
    q1 = arc(rest_dir, sub(elbow, shoulder))
    q2 = arc(rest_dir, qrot(qinv(q1), sub(target, elbow)))
    return q1, q2


def f(v): return "%g" % round(v, 5)


SPINE_Y = 1.3
L_SHOULDER, R_SHOULDER = (0.18, 1.55, 0.0), (-0.18, 1.55, 0.0)
GRIP, FOREGRIP = (-0.05, 1.35, 0.3), (-0.05, 1.35, 0.55)
rq1, rq2 = two_bone(R_SHOULDER, (-1, 0, 0), GRIP, (-1, -1, 0))
lq1, lq2 = two_bone(L_SHOULDER, (1, 0, 0), FOREGRIP, (1, -1, 0))
sq1, sq2 = two_bone(L_SHOULDER, (1, 0, 0), sub(FOREGRIP, (0, 0, 0.12)), (1, -1, 0))  # left hand 12 cm short
cq1, cq2 = two_bone(L_SHOULDER, (1, 0, 0), (-0.04, 1.42, 0.06), (1, -1, 0.3))  # left hand into the chest
IDENT = (0.0, 0.0, 0.0, 1.0)


class Clip:
    def __init__(self, name, length, loop):
        self.name, self.length, self.loop, self.tracks = name, length, loop, []

    def rot(self, bone, keys):
        self.tracks.append(("Skeleton3D:" + bone, [k for t, q in keys for k in (t, 1, *q)]))
        return self

    def text(self, rid):
        out = ['[sub_resource type="Animation" id="%s"]' % rid, 'resource_name = "%s"' % self.name,
               "length = %s" % f(self.length), "loop_mode = %d" % (1 if self.loop else 0)]
        for i, (path, keys) in enumerate(self.tracks):
            p = "tracks/%d/" % i
            out += [p + 'type = "rotation_3d"', p + "imported = false", p + "enabled = true", p + 'path = NodePath("%s")' % path,
                    p + "interp = 1", p + "loop_wrap = true", p + "keys = PackedFloat32Array(%s)" % ", ".join(f(k) for k in keys)]
        return "\n".join(out) + "\n"


def hold(c):
    for bone, q in [("RightArm", rq1), ("RightForeArm", rq2), ("LeftArm", lq1), ("LeftForeArm", lq2)]:
        c.rot(bone, [(0, q), (1, q)])
    return c


clips = [
    Clip("idle", 1.0, True).rot("Spine", [(0, IDENT), (1, IDENT)]),
    # right: both hands on the rifle, a slight sway of the upper body
    hold(Clip("hold", 1.0, True)).rot("Spine", [(0, IDENT), (0.5, qaxis((0, 1, 0), 5)), (1, IDENT)]),
    # the left hand stops 12 cm short of the foregrip: a clip made for another gun (support-hand IK fixes it)
    Clip("hold_short", 1.0, True).rot("RightArm", [(0, rq1), (1, rq1)]).rot("RightForeArm", [(0, rq2), (1, rq2)])
        .rot("LeftArm", [(0, sq1), (1, sq1)]).rot("LeftForeArm", [(0, sq2), (1, sq2)]),
    # wrong on purpose: the left hand reaches into the chest; the left leg swings through the right
    Clip("arm_through_chest", 1.0, False).rot("LeftArm", [(0, IDENT), (1, cq1)]).rot("LeftForeArm", [(0, IDENT), (1, cq2)]),
    Clip("legs_cross", 1.0, False).rot("LeftUpLeg", [(0, IDENT), (1, qaxis((0, 0, 1), -25))]),
]

lines = ['[gd_scene format=3]', '', '[sub_resource type="BoxMesh" id="rifle_mesh"]', "size = Vector3(0.05, 0.08, 0.62)", ""]
for c in clips:
    lines.append(c.text("anim_" + c.name))
lines.append('[sub_resource type="AnimationLibrary" id="lib"]\n_data = {%s}\n' % ", ".join('&"%s": SubResource("anim_%s")' % (c.name, c.name) for c in clips))
lines.append('[node name="Holder" type="Node3D"]\n')
sk = ['[node name="Skeleton3D" type="Skeleton3D" parent="."]']
for i, (n, p, pos) in enumerate(BONES):
    b = "bones/%d/" % i
    sk += [b + 'name = "%s"' % n, b + "parent = %d" % p, b + "rest = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, %s, %s, %s)" % tuple(f(v) for v in pos),
           b + "enabled = true", b + "position = Vector3(%s, %s, %s)" % tuple(f(v) for v in pos), b + "rotation = Quaternion(0, 0, 0, 1)", b + "scale = Vector3(1, 1, 1)"]
lines.append("\n".join(sk) + "\n")
lines.append('[node name="HandAttachment" type="BoneAttachment3D" parent="Skeleton3D"]\nbone_name = "RightHand"\nbone_idx = %d\n' % IDX["RightHand"])
# Attached wrong: turned to point back, so the barrel goes through the chest, and tilted down 20°.
hand = qmul(rq1, rq2)
wrong = qmul(qinv(hand), qmul(qaxis((0, 1, 0), 160), qaxis((1, 0, 0), 20)))
x, y, z, w = wrong
m = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
# .tscn Transform3D lists the basis row by row (Basis(xx, xy, xz, yx, ...)), then the origin.
cols = [m[r][c] for r in range(3) for c in range(3)]
lines.append('[node name="Rifle" type="Node3D" parent="Skeleton3D/HandAttachment"]\ntransform = Transform3D(%s, 0, 0, 0)\n' % ", ".join(f(v) for v in cols))
lines.append('[node name="Mesh" type="MeshInstance3D" parent="Skeleton3D/HandAttachment/Rifle"]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0.19)\nmesh = SubResource("rifle_mesh")\n')
lines.append('[node name="Grip" type="Marker3D" parent="Skeleton3D/HandAttachment/Rifle"]\n')
lines.append('[node name="Foregrip" type="Marker3D" parent="Skeleton3D/HandAttachment/Rifle"]\ntransform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0.25)\n')
lines.append('[node name="AnimationPlayer" type="AnimationPlayer" parent="."]\nlibraries = {&"": SubResource("lib")}\n')
with open(os.path.join(OUT, "holder.tscn"), "w", newline="\n") as fh:
    fh.write("\n".join(lines))
# The answer, for the tests: the rifle's rotation in the right hand's space when the body is at rest.
print("wrote examples/fit/holder.tscn; right answer: rifle rotation in hand space =", tuple(round(x, 4) for x in qinv(hand)))

"""Writes examples/anim2d/: a neutral 2D walker with sprite-frame animations (one with a frame drawn
3 px low, one mixing frame sizes) and a Skeleton2D rig with clips right and wrong.
Run: python tools_dev/gen_anim2d_example.py"""
import os, struct, zlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "anim2d")


def png(name, frames, w, h):
    """frames: list of (x0, y0, x1, y1) opaque boxes, one per frame, laid out left to right."""
    W = w * len(frames)
    px = [[(0, 0, 0, 0)] * W for _ in range(h)]
    for i, (x0, y0, x1, y1) in enumerate(frames):
        for y in range(y0, y1):
            for x in range(x0, x1):
                px[y][i * w + x] = (200, 140, 90, 255)
    raw = b"".join(b"\0" + b"".join(bytes(p) for p in row) for row in px)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(os.path.join(OUT, name), "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# 32x32 frames; the figure stands with its feet on row 31 (bottom). Frame 2 of "walk" is drawn 3 px high.
png("walk.png", [(10, 6, 22, 32), (11, 6, 23, 32), (10, 3, 22, 29), (9, 6, 21, 32)], 32, 32)
png("idle.png", [(10, 6, 22, 32), (10, 7, 22, 32)], 32, 32)
png("big.png", [(12, 8, 26, 36)], 36, 36)

lines = ['[gd_scene format=3]', '',
         '[ext_resource type="Texture2D" path="res://examples/anim2d/walk.png" id="walk"]',
         '[ext_resource type="Texture2D" path="res://examples/anim2d/idle.png" id="idle"]',
         '[ext_resource type="Texture2D" path="res://examples/anim2d/big.png" id="big"]', '']
atlas = []
for sheet, n in [("walk", 4), ("idle", 2)]:
    for i in range(n):
        rid = "%s%d" % (sheet, i)
        atlas.append(rid)
        lines += ['[sub_resource type="AtlasTexture" id="%s"]' % rid, 'atlas = ExtResource("%s")' % sheet, "region = Rect2(%d, 0, 32, 32)" % (i * 32), ""]
def anim(name, frames, loop=True):
    return '{"frames": [%s], "loop": %s, "name": &"%s", "speed": 8.0}' % (
        ", ".join('{"duration": 1.0, "texture": %s}' % f for f in frames), "true" if loop else "false", name)
lines += ['[sub_resource type="SpriteFrames" id="frames"]', "animations = [%s]" % ", ".join([
    anim("idle", ['SubResource("idle0")', 'SubResource("idle1")']),
    anim("walk", ['SubResource("walk%d")' % i for i in range(4)]),
    anim("mixed_sizes", ['SubResource("idle0")', 'ExtResource("big")']),
]), ""]


def track(i, path, times, values):
    p = "tracks/%d/" % i
    return [p + 'type = "value"', p + "imported = false", p + "enabled = true", p + 'path = NodePath("%s")' % path, p + "interp = 1",
            p + "loop_wrap = true", p + 'keys = {"times": PackedFloat32Array(%s), "transitions": PackedFloat32Array(%s), "update": 0, "values": [%s]}' % (
                ", ".join(str(t) for t in times), ", ".join("1" for _ in times), ", ".join(values))]


clips = {
    "stand": [track(0, "Rig/Hip:position", [0, 1], ["Vector2(0, -40)", "Vector2(0, -40)"])],
    "crouch_sink": [track(0, "Rig/Hip:position", [0, 0.5, 1], ["Vector2(0, -40)", "Vector2(0, -34)", "Vector2(0, -40)"])],
    "hover": [track(0, "Rig/Hip:position", [0, 1], ["Vector2(0, -52)", "Vector2(0, -52)"])],
    "snap": [track(0, "Rig/Hip/Chest:rotation", [0, 0.49, 0.5, 1], ["0.0", "0.0", "1.5708", "1.5708"])],
}
for name, tracks in clips.items():
    lines += ['[sub_resource type="Animation" id="a_%s"]' % name, 'resource_name = "%s"' % name, "length = 1.0", "loop_mode = 1"]
    for t in tracks:
        lines += t
    lines.append("")
lines += ['[sub_resource type="AnimationLibrary" id="lib"]', "_data = {%s}" % ", ".join('&"%s": SubResource("a_%s")' % (n, n) for n in clips), ""]
lines += ['[node name="Walker" type="Node2D"]', '',
          '[node name="Body" type="AnimatedSprite2D" parent="."]', "position = Vector2(0, -16)", 'sprite_frames = SubResource("frames")', 'animation = &"idle"', '',
          '[node name="Rig" type="Skeleton2D" parent="."]', '']
bones = [("Hip", "Rig", (0, -40)), ("Chest", "Rig/Hip", (0, -20)), ("RightHand", "Rig/Hip/Chest", (10, 4)),
         ("LeftLeg", "Rig/Hip", (-4, 20)), ("LeftFoot", "Rig/Hip/LeftLeg", (0, 20)), ("RightLeg", "Rig/Hip", (4, 20)), ("RightFoot", "Rig/Hip/RightLeg", (0, 20))]
for n, parent, (x, y) in bones:
    lines += ['[node name="%s" type="Bone2D" parent="%s"]' % (n, parent), "position = Vector2(%d, %d)" % (x, y),
              "rest = Transform2D(1, 0, 0, 1, %d, %d)" % (x, y), "auto_calculate_length_and_angle = false", "length = 10.0", ""]
lines += ['[node name="Cup" type="Node2D" parent="Rig/Hip/Chest/RightHand"]', '', '[node name="Grip" type="Marker2D" parent="Rig/Hip/Chest/RightHand/Cup"]', '',
          '[node name="AnimationPlayer" type="AnimationPlayer" parent="."]', 'libraries = {&"": SubResource("lib")}', '']
with open(os.path.join(OUT, "walker.tscn"), "w", newline="\n") as fh:
    fh.write("\n".join(lines))
print("wrote examples/anim2d/")

"""Writes unreal/Example/SourceArt/Walker/walker.gltf: a skinned stick walker (legs, an arm holding a sword
bone with a Tip) and six clips, some right and some wrong on purpose, for the Unreal frame-by-frame anim
check. Run: python tools_dev/gen_walker_gltf.py"""
import base64
import json
import math
import os
import struct

# name, parent, local position (metres, y up, facing +z)
BONES = [
    ("Hips", -1, (0, 1.0, 0)), ("Spine", 0, (0, 0.3, 0)), ("Head", 1, (0, 0.3, 0)),
    ("ArmR", 1, (-0.2, 0.25, 0)), ("ForeArmR", 3, (-0.25, 0, 0)), ("HandR", 4, (-0.25, 0, 0)),
    ("Sword", 5, (0, 0, 0)), ("Grip", 6, (0, 0, 0)), ("Tip", 6, (0, 0, 0.65)),
    ("UpLegL", 0, (0.1, -0.05, 0)), ("LegL", 9, (0, -0.45, 0)), ("FootL", 10, (0, -0.45, 0)),
    ("UpLegR", 0, (-0.1, -0.05, 0)), ("LegR", 12, (0, -0.45, 0)), ("FootR", 13, (0, -0.45, 0)),
]
IDX = {n: i for i, (n, _, _) in enumerate(BONES)}


def world(i):
    n, p, pos = BONES[i]
    if p < 0:
        return pos
    w = world(p)
    return tuple(w[k] + pos[k] for k in range(3))


def quat_y(deg):
    h = math.radians(deg) / 2
    return (0.0, math.sin(h), 0.0, math.cos(h))


buf = bytearray()
views, accessors = [], []


def add(data, fmt, count, typ, comp, target=None, minmax=None):
    while len(buf) % 4:
        buf.append(0)
    off = len(buf)
    buf.extend(b"".join(struct.pack("<" + fmt, *d) if isinstance(d, tuple) else struct.pack("<" + fmt, d) for d in data))
    v = {"buffer": 0, "byteOffset": off, "byteLength": len(buf) - off}
    if target:
        v["target"] = target
    views.append(v)
    a = {"bufferView": len(views) - 1, "componentType": comp, "count": count, "type": typ}
    if minmax:
        a["min"], a["max"] = minmax
    accessors.append(a)
    return len(accessors) - 1


# Mesh: a thin box along each bone to its child (blade included), skinned fully to the parent bone.
pos, joints, weights, idx = [], [], [], []
for i, (n, p, local) in enumerate(BONES):
    if p < 0 or n in ("Grip",):
        continue
    a, b = world(p), world(i)
    if math.dist(a, b) < 0.01:
        continue
    r = 0.02 if n == "Tip" else 0.04
    base = len(pos)
    for end in (a, b):
        for dx, dz in ((-r, -r), (r, -r), (r, r), (-r, r)):
            if abs(b[1] - a[1]) > abs(b[2] - a[2]):  # mostly vertical bone
                pos.append((end[0] + dx, end[1], end[2] + dz))
            elif abs(b[0] - a[0]) > abs(b[2] - a[2]):
                pos.append((end[0], end[1] + dx, end[2] + dz))
            else:
                pos.append((end[0] + dx, end[1] + dz, end[2]))
            joints.append((p, 0, 0, 0))
            weights.append((1.0, 0.0, 0.0, 0.0))
    for q in range(4):
        q2 = (q + 1) % 4
        idx += [base + q, base + q2, base + 4 + q2, base + q, base + 4 + q2, base + 4 + q]
    idx += [base, base + 2, base + 1, base, base + 3, base + 2, base + 4, base + 5, base + 6, base + 4, base + 6, base + 7]
lo = [min(p[k] for p in pos) for k in range(3)]
hi = [max(p[k] for p in pos) for k in range(3)]
a_pos = add(pos, "3f", len(pos), "VEC3", 5126, 34962, (lo, hi))
a_j = add(joints, "4H", len(joints), "VEC4", 5123, 34962)
a_w = add(weights, "4f", len(weights), "VEC4", 5126, 34962)
a_i = add(idx, "I", len(idx), "SCALAR", 5125, 34963)
ibm = []
for i in range(len(BONES)):
    w = world(i)
    ibm.append((1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -w[0], -w[1], -w[2], 1))
a_ibm = add(ibm, "16f", len(ibm), "MAT4", 5126)

FOOT = (0, -0.45, 0)


def foot_keys(phase):
    keys = []
    for t, dz, dy in ((0.0, 0.25, 0), (0.5, -0.25, 0), (0.75, 0, 0.1), (0.95, 0.25, 0.03)):
        keys.append(((t + phase) % 1.0, (FOOT[0], FOOT[1] + dy, FOOT[2] + dz)))
    keys.sort()
    last, first = keys[-1], keys[0]
    span = 1 - last[0] + first[0]
    f = (1 - last[0]) / span
    edge = tuple(last[1][k] + (first[1][k] - last[1][k]) * f for k in range(3))
    if first[0] > 0:
        keys.insert(0, (0.0, edge))
    keys.append((1.0, keys[0][1]))
    return keys


CLIPS = {
    "Stride": [("FootL", "translation", foot_keys(0.0)), ("FootR", "translation", foot_keys(0.5))],
    "Sink": [("FootL", "translation", [(0, FOOT), (0.5, (0, -0.53, 0)), (1, FOOT)])],
    "Slide": [("FootL", "translation", [(0, FOOT), (0.5, (0.3, -0.45, 0)), (1, FOOT)])],
    "Hover": [("Hips", "translation", [(0, (0, 1.3, 0)), (1, (0, 1.3, 0))])],
    "Turn": [("Head", "rotation", [(0, (0, 0, 0, 1)), (0.49, (0, 0, 0, 1)), (0.5, quat_y(90)), (1, quat_y(90))])],
    "Stab": [("ArmR", "rotation", [(0, (0, 0, 0, 1)), (1, quat_y(90))]), ("ForeArmR", "rotation", [(0, (0, 0, 0, 1)), (1, quat_y(90))])],
}
animations = []
for name, tracks in CLIPS.items():
    samplers, channels = [], []
    for bone, path, keys in tracks:
        times = [k[0] for k in keys]
        ti = add(times, "f", len(times), "SCALAR", 5126, None, ([min(times)], [max(times)]))
        vi = add([k[1] for k in keys], "3f" if path == "translation" else "4f", len(keys), "VEC3" if path == "translation" else "VEC4", 5126)
        samplers.append({"input": ti, "output": vi, "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": IDX[bone] + 1, "path": path}})
    animations.append({"name": name, "samplers": samplers, "channels": channels})

nodes = [{"name": "Walker", "mesh": 0, "skin": 0}]
for i, (n, p, local) in enumerate(BONES):
    node = {"name": n, "translation": list(local)}
    kids = [j + 1 for j, (_, pp, _) in enumerate(BONES) if pp == i]
    if kids:
        node["children"] = kids
    nodes.append(node)
gltf = {
    "asset": {"version": "2.0", "generator": "game-dev-verify tools_dev/gen_walker_gltf.py"},
    "scene": 0, "scenes": [{"nodes": [0, 1]}], "nodes": nodes,
    "meshes": [{"name": "Walker", "primitives": [{"attributes": {"POSITION": a_pos, "JOINTS_0": a_j, "WEIGHTS_0": a_w}, "indices": a_i}]}],
    "skins": [{"joints": [i + 1 for i in range(len(BONES))], "inverseBindMatrices": a_ibm, "skeleton": 1}],
    "animations": animations,
    "buffers": [{"byteLength": len(buf), "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(buf)).decode()}],
    "bufferViews": views, "accessors": accessors,
}
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(here, "unreal", "Example", "SourceArt", "Walker", "walker.gltf")
with open(out, "w", newline="\n") as fh:
    json.dump(gltf, fh)
print("wrote", out)

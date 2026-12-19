"""fit CONFIG: where each held item should sit in the hand (Godot's grip fit). The config is anim's (verify/anim.json,
"characters"); a held item is a bone (or socket) with a tip bone, and per item an optional "fit": {"clips": [...],
"frames": 12, "max_evals": 2500}. Unreal samples the frames into reports/gv/fit_raw.json; core/grip_fit.py searches
and reports the placement on Unreal's axes (centimetres, a quaternion) for the socket or attachment.
"""
import fnmatch
import json
import os

import unreal

from . import anim_frames, common

M = ((1, 0, 0), (0, 0, 1), (0, 1, 0))  # Unreal (x, y, z) <-> the core's (x, z, y): y and z swap


def matrix(q):
    """The core's rotation matrix for an Unreal quaternion (reflected: y and z swap)."""
    x, y, z, w = q.x, q.y, q.z, q.w
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    out = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            out[i][j] = sum(M[i][a] * r[a][b] * M[b][j] for a in range(3) for b in range(3))
    return out


def mul_t(R, v):
    """R transposed times v."""
    return [sum(R[k][i] * v[k] for k in range(3)) for i in range(3)]


def mul(R, v):
    return [sum(R[i][k] * v[k] for k in range(3)) for i in range(3)]


def matmul_t(A, B):
    """A transposed times B."""
    return [[sum(A[k][i] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def match(name, globs):
    return any(fnmatch.fnmatch(name.lower(), g.lower()) for g in globs)


def run(argv):
    cfg = common.config(argv)
    out_path = os.path.join(common.project(), "reports", "gv", "fit_raw.json")
    if os.path.exists(out_path):
        os.remove(out_path)
    ext = unreal.AnimPoseExtensions
    opts = unreal.AnimPoseEvaluationOptions()
    world = unreal.AnimPoseSpaces.WORLD
    chars = []
    for ch in cfg.get("characters", []):
        mesh_path = ch.get("mesh", "")
        mesh = unreal.load_asset(mesh_path) if unreal.EditorAssetLibrary.does_asset_exist(mesh_path) else None
        if mesh is None:
            unreal.log_warning("GV|   no mesh at %s" % mesh_path)
            continue
        skeleton = mesh.get_editor_property("skeleton")
        seqs = []
        for data in common.assets(ch.get("clips") or [mesh_path.rsplit("/", 1)[0] + "/*"], ("AnimSequence",)):
            seq = unreal.load_asset(str(data.package_name))
            if seq is not None and seq.get_editor_property("skeleton") == skeleton:
                seqs.append(seq)
        seqs.sort(key=lambda s: s.get_name())
        radii, body = ch.get("radii", {}), float(ch.get("body_radius", 0.07))
        loops = ch.get("loops", ["*"])
        items = []
        names = parents = None
        for spec in ch.get("held", []):
            bone, tip, hand = spec.get("bone", ""), spec.get("tip", ""), spec.get("hand", "")
            item = {"item": bone, "hand": hand, "attached": True}
            items.append(item)
            fit = spec.get("fit", {})
            want = fit.get("clips") or (spec.get("aim_clips", []) + spec.get("support_clips", [])) or ["*"]
            ignore = spec.get("ignore_bones", [hand])
            sup = spec.get("support", {})
            frames = []
            first = True
            for seq in [s for s in seqs if match(s.get_name(), want)]:
                length, per = seq.get_play_length(), int(fit.get("frames", 12))
                looping = match(seq.get_name(), loops)
                for k in range(per):
                    t = length * k / max(per - (0 if looping else 1), 1)
                    pose = ext.get_anim_pose_at_time(seq, min(t, length), opts)
                    if names is None:
                        names = [str(b) for b in ext.get_bone_names(pose)]
                        parents = anim_frames.parents_of(mesh, names)
                    if bone not in names or hand not in names:
                        item["error"] = "need the bones '%s' and '%s'" % (bone, hand)
                        break
                    tf = {b: ext.get_bone_pose(pose, b, world) for b in names}
                    pos = {b: anim_frames.gv(tf[b].translation) for b in names}
                    HR = matrix(tf[hand].rotation)
                    if first:  # the item as it sits now, in hand space and its own space
                        IR = matrix(tf[bone].rotation)
                        o_item = pos[bone]
                        to_item = lambda p: mul_t(IR, [p[i] - o_item[i] for i in range(3)])  # noqa: E731
                        a, b = pos[bone], pos.get(tip, pos[bone])
                        item["t0"] = {"pos": mul_t(HR, [o_item[i] - pos[hand][i] for i in range(3)]), "rot": matmul_t(HR, IR)}
                        item["points"] = [to_item([a[i] + (b[i] - a[i]) * j / 20.0 for i in range(3)]) for j in range(21)]
                        item["grip"] = to_item(pos.get(spec.get("grip", ""), a))
                        item["fore"] = to_item(pos[sup["point"]]) if sup.get("point") in pos else None
                        along = to_item(b)
                        item["barrel"] = along if any(abs(v) > 1e-6 for v in along) else [1, 0, 0]
                        item["up"] = anim_frames.AXES.get(spec.get("up", "+z"), [0, 1, 0])
                        first = False
                    segs = []
                    for i, n in enumerate(names):
                        p = parents[i]
                        if p < 0 or match(n, ignore) or match(names[p], ignore) or n in (bone, tip) or names[p] in (bone, tip):
                            continue
                        a, b = pos[names[p]], pos[n]
                        if sum((a[j] - b[j]) ** 2 for j in range(3)) < 0.0025:
                            continue
                        segs.append([a, b, float(radii.get(names[p], body)), names[p]])
                    frames.append({"clip": seq.get_name(), "t": t, "hand": {"pos": pos[hand], "rot": HR}, "palm": pos[hand],
                                   "support": pos.get(sup.get("hand", "")) if sup else None, "segs": segs,
                                   "aim": match(seq.get_name(), spec.get("aim_clips", [])),
                                   "hold": not spec.get("support_clips") or match(seq.get_name(), spec["support_clips"])})
                if item.get("error"):
                    break
            item["frames"] = frames
        config = dict(ch)
        config.pop("mesh", None)
        chars.append({"character": mesh_path.rsplit("/", 1)[-1], "forward": anim_frames.AXES.get(ch.get("forward", "+x"), [1, 0, 0]),
                      "config": config, "items": items})
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"characters": chars}, fh)
    unreal.log("GV| sampled %d held item(s); searching next" % sum(len(c["items"]) for c in chars))

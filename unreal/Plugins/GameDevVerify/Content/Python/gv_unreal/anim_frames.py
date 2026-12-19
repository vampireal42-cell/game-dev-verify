"""The frame-by-frame half of anim: each character in the config's "characters" has its sequences sampled (bone
poses, soles, held items) and judged with Godot's rules by core/anim_frames.py: feet sinking, floating or sliding,
pops, loops, held items off the hand or through the body, footstep notifies with no landing.
A character (metres; "forward" on Unreal axes, default +x):
  {"mesh": "/Game/Walker/walker", "clips": ["/Game/Walker/*"] (default: every sequence on the mesh's skeleton),
   "fps": 30, "floor_y": 0, "forward": "+x", "feet": [{"bone": "FootL", "sole": 0.05}], "speeds": {"walkerStride": 1.0},
   "airborne": ["*Jump*"], "loops": ["*"] (the sequences that loop: Unreal decides that where they're played),
   "footstep_method": "Footstep" (a notify name),
   "held": [{"bone": "Sword", "tip": "Tip", "grip": "Grip", "hand": "HandR", "max_gap": 0.04,
             "ignore_bones": ["HandR", "ForeArmR", "ArmR"], "support": {"hand": "HandL", "point": "Guard"}, "aim_clips": []}],
   "body_radius": 0.07, "radii": {"Spine": 0.15}, "limits": {...}}
A held item is a bone (or socket) with a tip bone: its points run from one to the other.
"""
import fnmatch

import unreal

from . import common


def gv(v):
    """Unreal component space (cm, z up) to the core's (m, y up)."""
    return [v.x / 100.0, v.z / 100.0, v.y / 100.0]


AXES = {"+x": [1, 0, 0], "-x": [-1, 0, 0], "+y": [0, 0, 1], "-y": [0, 0, -1], "+z": [0, 1, 0], "-z": [0, -1, 0]}


def match(name, globs):
    return any(fnmatch.fnmatch(name.lower(), g.lower()) for g in globs)


def parents_of(mesh, names):
    """Each bone's parent index, from a component of the mesh placed in a level of the check's own."""
    common.new_temp_level("GV_AnimFrames")
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(0, 0, 0))
    comp = actor.get_component_by_class(unreal.SkeletalMeshComponent)
    comp.set_skinned_asset_and_update(mesh) if hasattr(comp, "set_skinned_asset_and_update") else comp.set_skeletal_mesh(mesh)
    index = {n: i for i, n in enumerate(names)}
    out = []
    for n in names:
        p = str(comp.get_parent_bone(n))
        out.append(index.get(p, -1))
    return out


def sample(characters, findings):
    out = []
    opts = unreal.AnimPoseEvaluationOptions()
    world, local = unreal.AnimPoseSpaces.WORLD, unreal.AnimPoseSpaces.LOCAL
    ext = unreal.AnimPoseExtensions
    for ch in characters:
        mesh_path = ch.get("mesh", "")
        mesh = unreal.load_asset(mesh_path) if unreal.EditorAssetLibrary.does_asset_exist(mesh_path) else None
        if mesh is None:
            findings.append(common.finding("anim_character", "fail", "setup", "anim characters: no mesh at %s" % mesh_path, mesh_path))
            continue
        skeleton = mesh.get_editor_property("skeleton")
        want = ch.get("clips", [])
        seqs = []
        for data in common.assets(want or [mesh_path.rsplit("/", 1)[0] + "/*"], ("AnimSequence",)):
            seq = unreal.load_asset(str(data.package_name))
            if seq is not None and seq.get_editor_property("skeleton") == skeleton:
                seqs.append(seq)
        seqs.sort(key=lambda s: s.get_name())
        fps = float(ch.get("fps", 30))
        feet = ch.get("feet", [])
        held = ch.get("held", [])
        speeds = ch.get("speeds", {})
        names = None
        clips = []
        for seq in seqs:
            length = seq.get_play_length()
            n = max(2, int(round(length * fps)) + 1)
            frames = []
            for k in range(n):
                t = min(length, k / fps)
                pose = ext.get_anim_pose_at_time(seq, t, opts)
                if names is None:
                    names = [str(b) for b in ext.get_bone_names(pose)]
                wp = {b: ext.get_bone_pose(pose, b, world) for b in names}
                lp = [ext.get_bone_pose(pose, b, local) for b in names]
                pos = {b: gv(wp[b].translation) for b in names}
                frame = {"t": t,
                         "locals": [[q.rotation.x, q.rotation.y, q.rotation.z, q.rotation.w] + gv(q.translation) for q in lp],
                         "globals": [pos[b] for b in names],
                         "soles": [[pos[f["bone"]][0], pos[f["bone"]][1] - float(f.get("sole", 0)), pos[f["bone"]][2]] if f.get("bone") in pos else [1e6, 1e6, 1e6] for f in feet],
                         "held": []}
                for h in held:
                    bone, tip = h.get("bone", ""), h.get("tip", "")
                    if bone not in pos:
                        frame["held"].append({"missing": True})
                        continue
                    a, b = pos[bone], pos.get(tip, pos[bone])
                    grip = pos.get(h.get("grip", ""), a)
                    s = {"missing": False, "grip": grip, "hand": pos.get(h.get("hand", ""), grip),
                         "barrel": [b[i] - a[i] for i in range(3)],
                         "points": [[a[i] + (b[i] - a[i]) * j / 20.0 for i in range(3)] for j in range(21)]}
                    sup = h.get("support")
                    if sup:
                        s["support"] = pos.get(sup.get("point", ""), [1e6, 1e6, 1e6])
                        s["support_hand"] = pos.get(sup.get("hand", ""))
                    frame["held"].append(s)
                frames.append(frame)
            name = seq.get_name()
            events = []
            if ch.get("footstep_method"):
                try:
                    for ev in unreal.AnimationLibrary.get_animation_notify_events(seq):
                        if str(ev.notify_name if hasattr(ev, "notify_name") else ev.get_editor_property("notify_name")) == ch["footstep_method"]:
                            events.append(float(ev.get_trigger_time()))
                except Exception:  # noqa: BLE001 - notifies are read where the engine's Python offers them
                    pass
            clips.append({"clip": name, "loops": match(name, ch.get("loops", ["*"])), "fps": fps, "length": length,
                          "speed": float(speeds.get(name, 0.0)), "airborne": match(name, ch.get("airborne", [])),
                          "events": events, "frames": frames})
        if names is None:
            findings.append(common.finding("anim_character", "fail", "setup", "%s: no sequences to sample on its skeleton" % mesh_path, mesh_path))
            continue
        for f in feet:
            if f.get("bone") not in names:
                findings.append(common.finding("anim_character", "fail", "setup", "%s: no foot bone '%s'" % (mesh_path, f.get("bone")), mesh_path))
        parents = parents_of(mesh, names)
        for c in clips:
            c["bones"], c["parents"] = names, parents
        config = dict(ch)
        config.pop("mesh", None)
        out.append({"character": mesh_path.rsplit("/", 1)[-1], "forward": AXES.get(ch.get("forward", "+x"), [1, 0, 0]),
                    "config": config, "clips": clips})
    return {"characters": out}

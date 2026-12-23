"""anim [CONFIG]: animation sequences, their skeletons and the meshes that play them.
  anim_wrong_skeleton  a sequence a mesh should play is on another skeleton (imported twice?): the mesh can't
                       play it                                                                          FAIL
  anim_no_skeleton     a sequence with no skeleton                                                      FAIL
  anim_loop_snap       a looping sequence ends somewhere else than it starts: it jumps each loop       WARN
  anim_empty           a sequence one frame long or less                                               NOTE
  anim_unused          a sequence nothing refers to                                                    NOTE
Config (verify/anim.json, all optional):
  {"files": ["/Game/Characters/**"] (default every AnimSequence under /Game),
   "models": {"/Game/Characters/SK_Hero": ["Hero_*"]} (a skeletal mesh and the sequences it plays),
   "loops": ["*Idle", "*Walk"] (the looping sequences; by default told from the name and how Animation Blueprints play it), "snap_m": 0.02, "snap_deg": 5}"""
import math
import re

import unreal

from gv_unreal import common

# Without "loops" in the config, a name is a hint. A one-off in the name (IdleJump, LandRun) isn't a loop.
LOOPS = {"idle", "walk", "run", "sprint", "jog", "loop", "looping", "cycle"}
ONCE = {"jump", "land", "landing", "start", "end", "stop", "enter", "exit", "begin", "to", "from", "attack", "hit", "death",
        "die", "dodge", "roll", "pivot", "transition"}


def words(name):
    return {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)}


def should_loop(path, patterns, plays):
    """Whether a sequence must end where it starts. patterns: the config's "loops", which decide when given. plays:
    the loop setting of each place that plays it. Looping is Unreal's default there, even for a landing, so only
    "never played looping" says anything."""
    if patterns is not None:
        return common.glob(path, patterns)
    if plays and not any(plays):
        return False
    said = words(path.rsplit("/", 1)[-1])
    return bool(said & LOOPS) and ("loop" in said or not said & ONCE)


def played(registry):
    """{sequence path: [looping?, ...]} from the sequence and blend space players of every Animation Blueprint."""
    out = {}
    lib = unreal.BlueprintEditorLibrary
    for data in common.assets(["/Game/*"], ("AnimBlueprint",)):
        try:
            for graph in lib.list_graphs(data.get_asset()):
                for node in unreal.BlueprintGraphEditor.get_graph_editor(graph).list_all_nodes():
                    kind = node.get_class().get_name()
                    if kind == "AnimGraphNode_SequencePlayer":
                        inner = node.get_editor_property("node")
                        clips, loops = [inner.get_editor_property("sequence")], inner.get_editor_property("loop_animation")
                    elif kind == "AnimGraphNode_BlendSpacePlayer":
                        inner = node.get_editor_property("node")
                        space = inner.get_editor_property("blend_space")
                        clips = [s.get_editor_property("animation") for s in space.get_editor_property("sample_data")] if space else []
                        loops = inner.get_editor_property("loop")
                    else:
                        continue
                    for clip in clips:
                        if clip:
                            out.setdefault(clip.get_path_name().split(".")[0], []).append(bool(loops))
        except Exception as e:  # noqa: BLE001 - the names still say something
            unreal.log("GV| %s: its animation players couldn't be read (%s)" % (data.package_name, e))
    return out


def bones(seq):
    for get in (lambda: unreal.AnimationLibrary.get_animation_track_names(seq),
                lambda: [b for b in seq.get_editor_property("skeleton").get_editor_property("bone_tree")]):
        try:
            names = [str(n) for n in get()]
            if names:
                return names
        except Exception:  # noqa: BLE001 - the API moved between engine versions
            pass
    return []


def poses(seq, frames):
    """(first, last) local bone transforms by bone name: at the start and at the very end of the sequence."""
    try:
        opts = unreal.AnimPoseEvaluationOptions()
        a = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, 0.0, opts)
        b = unreal.AnimPoseExtensions.get_anim_pose_at_time(seq, seq.get_play_length(), opts)
        names = [str(n) for n in unreal.AnimPoseExtensions.get_bone_names(a)]
        local = unreal.AnimPoseSpaces.LOCAL
        return {n: (unreal.AnimPoseExtensions.get_bone_pose(a, n, local), unreal.AnimPoseExtensions.get_bone_pose(b, n, local)) for n in names}
    except Exception:  # noqa: BLE001 - older engines: by frame
        out = {}
        for n in bones(seq):
            try:
                out[n] = (unreal.AnimationLibrary.get_bone_pose_for_frame(seq, n, 0, False),
                          unreal.AnimationLibrary.get_bone_pose_for_frame(seq, n, frames - 1, False))
            except Exception:  # noqa: BLE001
                pass
        return out


def label(asset):
    return asset.get_path_name().split(".")[0] if asset else "none"


def angle(a, b):
    """Degrees between two rotations (quaternions)."""
    qa, qb = a.rotation, b.rotation
    dot = abs(qa.x * qb.x + qa.y * qb.y + qa.z * qb.z + qa.w * qb.w)
    return math.degrees(2 * math.acos(min(1.0, dot)))


def run(argv):
    cfg = common.config(argv)
    found, lines = [], []
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    seqs = common.assets(cfg.get("files", ["/Game/*"]), ("AnimSequence",))
    plays = {} if "loops" in cfg else played(registry)
    snap_cm, snap_deg = cfg.get("snap_m", 0.02) * 100, cfg.get("snap_deg", 5)
    loaded = {}
    for data in seqs:
        path = str(data.package_name)
        name = path.rsplit("/", 1)[-1]
        try:
            seq = unreal.EditorAssetLibrary.load_asset(path)
        except Exception as e:  # noqa: BLE001 - Unreal won't load a sequence whose skeleton is gone
            lines.append("%-28s doesn't load" % name)
            found.append(common.finding("anim_no_skeleton", "fail", "art", "%s doesn't load: %s (its skeleton was moved or deleted: reimport it onto the character's skeleton)" % (
                name, str(e).split(": ", 1)[-1]), path))
            continue
        loaded[path] = seq
        skel = seq.get_editor_property("skeleton")
        length = seq.get_play_length()
        frames = unreal.AnimationLibrary.get_num_frames(seq)
        lines.append("%-28s %.2f s, %d frame(s), skeleton %s" % (name, length, frames, skel.get_name() if skel else "none"))
        if skel is None:
            found.append(common.finding("anim_no_skeleton", "fail", "art", "%s has no skeleton: nothing can play it (reimport it onto the character's skeleton)" % name, path))
            continue
        if frames <= 1:
            found.append(common.finding("anim_empty", "note", "art", "%s is %d frame(s) long: a pose, not an animation" % (name, frames), path))
        elif should_loop(path, cfg.get("loops"), plays.get(path, [])):
            worst = None
            for bone, (a, b) in poses(seq, frames).items():
                moved = (a.translation - b.translation).length()
                turned = angle(a, b)
                if moved > snap_cm or turned > snap_deg:
                    if worst is None or turned + moved > worst[1] + worst[2]:
                        worst = (bone, turned, moved)
            if worst:
                found.append(common.finding("anim_loop_snap", "warn", "art", "%s loops but ends %.0f degrees and %.2f m away from where it starts on %s: it jumps each loop (make the last key match the first)" % (
                    name, worst[1], worst[2] / 100, worst[0]), path))
        users = [str(u) for u in registry.get_referencers(path, unreal.AssetRegistryDependencyOptions()) or []]
        if not users:
            found.append(common.finding("anim_unused", "note", "art", "%s: nothing refers to it (no Anim Blueprint, montage or level)" % name, path))
    for mesh_path, patterns in cfg.get("models", {}).items():
        mesh = unreal.EditorAssetLibrary.load_asset(mesh_path) if unreal.EditorAssetLibrary.does_asset_exist(mesh_path) else None
        if mesh is None:
            found.append(common.finding("anim_wrong_skeleton", "fail", "art", "model not found: %s (fix \"models\" in the config)" % mesh_path, mesh_path))
            continue
        want = mesh.get_editor_property("skeleton")
        ok = [want] + list(want.get_editor_property("compatible_skeletons") or []) if want else []
        ok_paths = {s.get_path_name() if hasattr(s, "get_path_name") else str(s) for s in ok if s}
        for path, seq in sorted(loaded.items()):
            if not common.glob(path, patterns):
                continue
            skel = seq.get_editor_property("skeleton")
            if skel is not None and skel.get_path_name() not in ok_paths:
                found.append(common.finding("anim_wrong_skeleton", "fail", "art", "%s is on the skeleton %s, but %s uses %s: it can't play it (reimport the animation onto %s, or mark the skeletons compatible)" % (
                    path.rsplit("/", 1)[-1], label(skel), mesh_path.rsplit("/", 1)[-1], label(want), label(want)), path))
    looked = "Looked at %d animation sequence(s) and %d model(s)." % (len(seqs), len(cfg.get("models", {})))
    if cfg.get("characters"):  # frame by frame: sampled here, judged by the core with Godot's rules
        from . import anim_frames
        raw = anim_frames.sample(cfg["characters"], found)
        more, frame_lines, n = common.core("anim_frames").judge(raw, {})
        found += more
        lines += frame_lines
        looked += " Sampled %d clip(s) of %d character(s), %d frame(s)." % (sum(len(c["clips"]) for c in raw["characters"]), len(raw["characters"]), n)
    common.finish("anim", {"count": len(seqs), "findings": found, "lines": lines, "looked_at": looked}, cfg)

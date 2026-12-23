"""audio CONFIG: loudness and peaks per category (core/audio.py, the same measurement as Godot and Unity, on
each sound's source WAV), and what only Unreal knows: every audio component placed in the maps, and the
sounds nothing uses.
  audio_heard_everywhere  a placed sound with no attenuation: Unreal plays it at full volume everywhere   FAIL
                          (WARN when it waits to be played: a pickup's sound may be meant that way)
  audio_range             attenuated sounds heard nearer or farther than range_3d (inner radius + falloff) WARN
  audio_bus               a sound isn't in the sound class bus_for asks for                              WARN
  audio_unused            a sound nothing refers to                                                       NOTE
  loudness, peak          from core/audio.py                                                              WARN/FAIL
Config: "files": ["/Game/Audio/**"], "scenes": ["/Game/Maps/*"] (default every map), "categories": {...},
"bus_for": {"*click*": "UI"} (sound class names), "range_3d": [5, 120], "max_seconds": 30."""
import os

import unreal

from gv_unreal import common


def prop(obj, name, default=None):
    try:
        return obj.get_editor_property(name)
    except Exception:  # noqa: BLE001
        return default


def attenuation(comp, sound):
    """The attenuation settings a placed sound plays with, or None (then it isn't attenuated at all)."""
    if prop(comp, "override_attenuation"):
        return prop(comp, "attenuation_overrides")
    for owner in (comp, sound):
        asset = prop(owner, "attenuation_settings")
        if asset:
            return prop(asset, "attenuation")
    return None


def run(argv):
    cfg = common.config(argv)
    audio = common.core("audio")
    found, lines = [], []
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    sounds = common.assets(cfg.get("files", ["/Game/*"]), ("SoundWave",))
    measured = 0
    for data in sounds:
        path = str(data.package_name)
        wave = unreal.EditorAssetLibrary.load_asset(path)
        src = ""
        try:
            files = wave.get_editor_property("asset_import_data").extract_filenames()
            src = files[0] if files else ""
        except Exception:  # noqa: BLE001
            pass
        name = path.rsplit("/", 1)[-1]
        if not src or not os.path.exists(src) or not src.lower().endswith(".wav"):
            lines.append("%-30s not measured (its source WAV isn't on disk: %s)" % (name, src or "none recorded"))
        else:
            channels, rate = audio.read_wav(src, cfg.get("max_seconds", 30))
            line, f = audio.measure({"path": path, "channels": channels, "rate": rate, "seconds": len(channels[0]) / float(rate)}, cfg.get("categories", {}))
            lines.append(line)
            found += f
            measured += 1
        users = [str(u) for u in registry.get_referencers(path, unreal.AssetRegistryDependencyOptions()) or []]
        if not users:
            found.append(common.finding("audio_unused", "note", "sound", "%s: nothing refers to it (delete it, or it ships for nothing)" % name, path))
        bus = next((b for g, b in cfg.get("bus_for", {}).items() if common.glob(path, [g])), None)
        if bus:
            cls = prop(wave, "sound_class_object")
            have = cls.get_name() if cls else None
            if have != bus:
                found.append(common.finding("audio_bus", "warn", "sound", "%s is %s; %s sounds belong in the %s sound class (its volume slider won't reach it)" % (
                    name, "in no sound class" if have is None else "in the %s sound class" % have, [g for g in cfg["bus_for"] if common.glob(path, [g])][0], bus), path))
    maps = [str(d.package_name) for d in common.assets(cfg.get("scenes", []), ("World",))]
    lo, hi = cfg.get("range_3d", [0, 1e9])
    placed = 0
    loud = {}
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    for m in maps:
        levels.load_level(m)
        for actor in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
            for comp in actor.get_components_by_class(unreal.AudioComponent):
                sound = prop(comp, "sound")
                if sound is None:
                    continue
                placed += 1
                label = "%s: %s" % (m.rsplit("/", 1)[-1], actor.get_actor_label())
                att = attenuation(comp, sound)
                if att is None or not prop(att, "attenuate", True):
                    # Once per kind of actor: 20 coins made from one Blueprint are one thing to fix.
                    kind = actor.get_class().get_path_name() if not actor.get_class().get_path_name().startswith("/Script/") else label
                    loud.setdefault((m, kind, sound.get_name(), bool(prop(comp, "auto_activate", True))), []).append(label)
                    continue
                inner = prop(att, "attenuation_shape_extents", unreal.Vector(0, 0, 0)).x
                heard = (inner + prop(att, "falloff_distance", 0.0)) / 100.0
                if heard < lo or heard > hi:
                    found.append(common.finding("audio_range", "warn", "sound", "%s is heard to %.0f m; 3D sounds should carry %s to %s m (%s)" % (
                        label, heard, lo, hi, "too short: raise the falloff distance" if heard < lo else "too far: lower the falloff distance"), label))
    for (_, _, sound, at_once), labels in loud.items():
        who = labels[0] + (" and %d more like it" % (len(labels) - 1) if len(labels) > 1 else "")
        found.append(common.finding("audio_heard_everywhere", "fail" if at_once else "warn", "sound",
            "%s: %s with no attenuation: the whole level hears it at full volume (give it attenuation settings, or make it 2D on purpose)" % (
                who, "plays %s" % sound if at_once else "%s, when it's played, plays" % sound), labels[0]))
    res = {"count": len(sounds) + placed, "findings": found, "lines": lines,
           "looked_at": "Looked at %d sound(s) (%d measured) and %d placed sound(s) in %d map(s)." % (len(sounds), measured, placed, len(maps))}
    common.finish("audio", res, cfg)

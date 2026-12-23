"""measure: finds what setting up the checks needs, so the gvx-setup skill fills the configs with real numbers
instead of guesses. Writes reports/gv/measure.json (and .md); nothing here fails, it only reports.
  maps        every map under /Game, the default maps and game mode first
  bodies      Character Blueprints (the default pawn first): capsule radius and height (m), walk speed, jump
              speed, step height, walkable slope, gravity scale
  markers     actors labelled Spawn_, Door_, Goal_ (and other X_ prefixes used three times or more), cameras and
              player starts, per map
  rigs        skeletal meshes: skeleton, height, the animation sequences on that skeleton
  widgets     Widget Blueprints, and the DPI scale rule
  input       Input Actions (value type), mapping contexts, the player input classes
  saves       SaveGame Blueprints and their variables; Blueprints with functions or events named Save*/Load*
  audio, art  folders holding sounds (and sound classes) and meshes and textures
  settings    engine version, gravity, fixed frame rate, the default maps
Opens at most "max_maps" maps (default 30)."""
import os

import unreal

from gv_unreal import common

registry = unreal.AssetRegistryHelpers.get_asset_registry()


MARKERS = ("Spawn_", "Door_", "Goal_")
ASSET_PREFIXES = {"SM", "SK", "SKM", "BP", "BPP", "NS", "M", "MI", "T", "S", "A", "PF", "FX", "P", "L", "ABP", "WBP", "HLOD"}


def could_mark(label, cls):
    """Whether an actor's label can be a marker for the checks. A placed mesh, an asset's own prefix (SM_, BP_) and
    the name Unreal gives an actor by its class (GroupActor_3) aren't."""
    if label.startswith(MARKERS):
        return True
    prefix = label.split("_", 1)[0]
    return prefix.upper() not in ASSET_PREFIXES and not cls.startswith(prefix) and cls not in ("StaticMeshActor", "StaticMeshActor_C")


def safe(fn, default=None):
    """measure reports what it can: a property this engine version hides is left at DEFAULT, not a failure."""
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return default


def assets(class_name):
    flt = unreal.ARFilter(class_paths=[unreal.TopLevelAssetPath(*class_name.rsplit(".", 1))], package_paths=["/Game"],
                          recursive_paths=True, recursive_classes=True)
    return sorted(registry.get_assets(flt), key=lambda a: str(a.package_name))


def blueprints(parent):
    """Blueprints under /Game whose generated class is a PARENT (an unreal class)."""
    out = []
    for a in assets("/Script/Engine.Blueprint"):
        bp = a.get_asset()
        cls = bp.generated_class() if bp else None
        if cls is not None and unreal.MathLibrary.class_is_child_of(cls, parent.static_class()):
            out.append((str(a.package_name), bp, cls))
    return out


def folders(objs):
    return sorted({str(a.package_path) for a in objs})


def round_m(cm):
    return round(cm / 100.0, 3)


def default_object(path):
    try:
        return unreal.load_object(None, path)
    except Exception:  # noqa: BLE001
        return None


def soft(value):
    """A soft path as a package path: /Game/Maps/L_Main.L_Main -> /Game/Maps/L_Main."""
    s = str(value.export_text()) if hasattr(value, "export_text") else str(value)
    s = s.split("'")[1] if "'" in s else s
    return s.split(".")[0] if s.startswith("/Game/") else s


def enum_name(value):
    """<InputActionValueType.AXIS2D: 2> -> AXIS2D."""
    s = str(value)
    return s.split(".")[-1].split(":")[0].strip("<> ")


def own_variables(cls, base):
    """A Blueprint's own variables: what Python lists on its default object and not on BASE's."""
    cdo = unreal.get_default_object(cls)
    known = set(dir(unreal.get_default_object(base)))
    own = sorted(n for n in dir(cdo) if n not in known and not n.startswith("_") and not callable(getattr(cdo, n, None)))
    return ["".join(w.capitalize() for w in n.split("_")) for n in own]  # as the Blueprint names them: gold -> Gold


def body(name, cls):
    cdo = unreal.get_default_object(cls)
    cap = cdo.get_component_by_class(unreal.CapsuleComponent)
    move = cdo.get_component_by_class(unreal.CharacterMovementComponent)
    b = {"blueprint": name, "class": cls.get_name()}
    if cap:
        b["radius"] = round_m(cap.get_unscaled_capsule_radius())
        b["height"] = round_m(cap.get_unscaled_capsule_half_height() * 2)
    if move:
        b["numbers"] = {"walk_speed": round_m(move.get_editor_property("max_walk_speed")),
                        "jump_speed": round_m(move.get_editor_property("jump_z_velocity")),
                        "step_height": round_m(move.get_editor_property("max_step_height")),
                        "slope": round(move.get_walkable_floor_angle(), 1),
                        "gravity_scale": move.get_editor_property("gravity_scale")}
    return b


def run(argv):
    cfg = common.config(argv)
    maps_settings = default_object("/Script/EngineSettings.Default__GameMapsSettings")
    default_map = safe(lambda: soft(maps_settings.get_editor_property("game_default_map")), "")
    editor_map = safe(lambda: soft(maps_settings.get_editor_property("editor_startup_map")), "")
    game_mode = safe(lambda: soft(maps_settings.get_editor_property("global_default_game_mode")), "")
    maps = [str(a.package_name) for a in assets("/Script/Engine.World")]
    maps = [m for m in (default_map, editor_map) if m in maps] + [m for m in maps if m not in (default_map, editor_map)]

    # bodies: the default pawn first
    pawn = ""
    gm = unreal.load_class(None, game_mode) if game_mode and game_mode.startswith("/Game") else None
    if gm is None and game_mode.startswith("/Game"):
        gm = unreal.load_class(None, game_mode + ("" if game_mode.endswith("_C") else "_C"))
    if gm is not None:
        p = unreal.get_default_object(gm).get_editor_property("default_pawn_class")
        pawn = p.get_path_name() if p else ""
    # markers, cameras, player starts: per map
    levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    markers, pawns = {}, {}
    for m in maps[: int(cfg.get("max_maps", 30))]:
        if not levels.load_level(m):
            continue
        labels = {}
        cams, starts, nav = [], 0, False
        for a in actors_sub.get_all_level_actors():
            label = a.get_actor_label()
            if isinstance(a, unreal.CameraActor):
                cams.append(label)
            if isinstance(a, unreal.PlayerStart):
                starts += 1
            if isinstance(a, unreal.NavMeshBoundsVolume):
                nav = True
            if "_" in label and could_mark(label, a.get_class().get_name()):
                labels.setdefault(label.split("_", 1)[0] + "_", []).append(label)
        keep = {p: sorted(ls) for p, ls in labels.items() if p in MARKERS or len(ls) >= 3}
        mode = safe(lambda: unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world().get_world_settings().get_editor_property("default_game_mode"))
        mode_pawn = safe(lambda: unreal.get_default_object(mode).get_editor_property("default_pawn_class").get_path_name(), "") if mode else ""
        if mode_pawn:
            pawns.setdefault(mode_pawn, []).append(m)
        markers[m] = {"prefixes": keep, "cameras": sorted(cams), "player_starts": starts, "nav_bounds": nav,
                      "game_mode": mode.get_name() if mode else ""}

    bodies = []
    for name, bp, cls in blueprints(unreal.Character):
        b = safe(lambda: body(name, cls), {"blueprint": name})
        b["default_pawn"] = cls.get_path_name() == pawn
        b["pawn_in"] = sorted(pawns.get(cls.get_path_name(), []))
        bodies.append(b)
    bodies.sort(key=lambda b: (not b["default_pawn"], not b["pawn_in"]))


    # rigs
    seqs = assets("/Script/Engine.AnimSequence")
    by_skeleton = {}
    for a in seqs:
        s = a.get_tag_value("Skeleton") or ""
        by_skeleton.setdefault(s.split("'")[1] if "'" in s else s, []).append(str(a.package_name))
    rigs = []
    for a in assets("/Script/Engine.SkeletalMesh"):
        mesh = a.get_asset()
        sk = mesh.get_editor_property("skeleton") if mesh else None
        sk_path = sk.get_path_name() if sk else ""
        bounds = mesh.get_bounds() if mesh else None
        rigs.append({"mesh": str(a.package_name), "skeleton": sk_path.split(".")[0],
                     "height": round_m(bounds.box_extent.z * 2) if bounds else None,
                     "animations": sorted(by_skeleton.get(sk_path, []))})

    # widgets
    widgets = [str(a.package_name) for a in assets("/Script/UMGEditor.WidgetBlueprint")]
    ui = default_object("/Script/Engine.Default__UserInterfaceSettings")
    dpi = safe(lambda: str(ui.get_editor_property("ui_scale_rule")).split(".")[-1], "SHORTEST_SIDE (default)")

    # input
    actions = []
    for a in assets("/Script/EnhancedInput.InputAction"):
        ia = a.get_asset()
        actions.append({"action": str(a.package_name), "value": safe(lambda: enum_name(ia.get_editor_property("value_type")), "")})
    contexts = [str(a.package_name) for a in assets("/Script/EnhancedInput.InputMappingContext")]
    input_settings = default_object("/Script/Engine.Default__InputSettings")
    input_classes = {}
    if input_settings:
        for key in ("default_player_input_class", "default_input_component_class"):
            try:
                v = input_settings.get_editor_property(key)
                input_classes[key] = v.get_name() if v else ""
            except Exception:  # noqa: BLE001
                pass

    # saves
    saves = []
    for name, bp, cls in blueprints(unreal.SaveGame):
        saves.append({"blueprint": name, "variables": safe(lambda: own_variables(cls, unreal.SaveGame), [])})
    save_calls = []
    for a in assets("/Script/Engine.Blueprint"):
        bp = a.get_asset()
        cls = bp.generated_class() if bp else None
        if cls is None:
            continue
        found = save_functions(cls)
        if found:
            save_calls.append({"blueprint": str(a.package_name), "functions": found})

    # audio and art
    sounds = assets("/Script/Engine.SoundWave") + assets("/Script/Engine.SoundCue")
    classes = [str(a.package_name) for a in assets("/Script/Engine.SoundClass")]
    meshes = assets("/Script/Engine.StaticMesh")
    textures = assets("/Script/Engine.Texture2D")

    physics = default_object("/Script/Engine.Default__PhysicsSettings")
    settings = {"engine": unreal.SystemLibrary.get_engine_version(),
                "gravity": safe(lambda: round_m(physics.get_editor_property("default_gravity_z")), -9.8),
                "default_map": default_map, "editor_startup_map": editor_map, "game_mode": game_mode, "default_pawn": pawn,
                "dpi_rule": dpi}

    data = {"maps": maps, "bodies": bodies, "markers": markers, "rigs": rigs, "widgets": widgets,
            "input": {"actions": actions, "contexts": contexts, "classes": input_classes},
            "saves": {"save_games": saves, "functions": save_calls},
            "audio": {"folders": folders(sounds), "sound_classes": classes},
            "art": {"model_folders": folders(meshes), "texture_folders": folders(textures)}, "settings": settings}
    lines = ["%d map(s); default %s" % (len(maps), default_map or "none")]
    for b in bodies[:5]:
        lines.append("body %s%s%s: radius %s m, height %s m, walk %s m/s, jump %s m/s" % (
            b["blueprint"], " (default pawn)" if b.get("default_pawn") else "", (" (the pawn in %s)" % ", ".join(b["pawn_in"])) if b.get("pawn_in") else "", b.get("radius"), b.get("height"),
            b.get("numbers", {}).get("walk_speed"), b.get("numbers", {}).get("jump_speed")))
    for m, info in markers.items():
        if info["prefixes"] or info["cameras"]:
            lines.append("%s: %s%s" % (m, ", ".join("%d %s" % (len(v), k) for k, v in sorted(info["prefixes"].items())),
                                        ("; cameras " + ", ".join(info["cameras"])) if info["cameras"] else ""))
    lines.append("%d rig(s), %d widget(s), %d input action(s), %d save game(s), %d sound folder(s), %d art folder(s)" % (
        len(rigs), len(widgets), len(actions), len(saves), len(data["audio"]["folders"]), len(set(data["art"]["model_folders"] + data["art"]["texture_folders"]))))
    count = len(maps) + len(bodies) + len(rigs) + len(widgets) + len(actions)
    common.finish("measure", {"count": count, "findings": [], "lines": lines, "data": data,
                              "looked_at": "Looked at %d map(s), %d character(s), %d rig(s), %d widget(s), %d input action(s)." % (
                                  len(maps), len(bodies), len(rigs), len(widgets), len(actions))}, cfg)


ENGINE_NAMES = None


def save_functions(cls):
    """The Blueprint's own functions and custom events named save or load, as save.json calls them ("SaveGame").
    Python lists them on the class's default object in snake case; the engine's own ones are left out."""
    global ENGINE_NAMES
    if ENGINE_NAMES is None:
        ENGINE_NAMES = set()
        for base in (unreal.Actor, unreal.Pawn, unreal.Character, unreal.GameModeBase, unreal.GameStateBase, unreal.PlayerController,
                     unreal.ActorComponent, unreal.SaveGame, unreal.UserWidget, unreal.GameInstance):
            ENGINE_NAMES.update(dir(unreal.get_default_object(base)))
    try:
        names = dir(unreal.get_default_object(cls))
    except Exception:  # noqa: BLE001
        return []
    own = [n for n in names if n not in ENGINE_NAMES and not n.startswith("_") and ("save" in n or "load" in n)]
    return ["".join(w.capitalize() for w in n.split("_")) for n in own if callable(getattr(unreal.get_default_object(cls), n, None))]

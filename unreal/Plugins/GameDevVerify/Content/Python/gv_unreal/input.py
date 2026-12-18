"""input [CONFIG]: Enhanced Input. Every Input Action and Input Mapping Context under /Game, and the project's
input settings.
  input_unbound         an Input Action no mapping context maps: nothing triggers it                    FAIL
  input_missing_action  a context maps a key to an action that no longer exists                         FAIL
  input_shared          one key on two actions in the same context: one press does both                 WARN
  input_no_gamepad      an action with keys or mouse but nothing on a gamepad                           WARN
  input_no_keys         an action only a gamepad can trigger                                            WARN
  input_old_input       the player input class isn't Enhanced Input, so the contexts never take effect  FAIL
  input_no_remap        no action is player-mappable and user settings are off: players can't rebind    WARN
  input_unused          mapped actions no Blueprint or other asset refers to                           NOTE
Config (verify/input.json, all optional): {"gamepad": true, "keyboard": true, "remap": true,
  "allow_shared": [["IA_Fire", "IA_Submit"]], "ignore": ["IA_Debug*"], "skip": ["/Game/ThirdParty"]}"""
import os
import re

import unreal

from gv_unreal import common


def key_name(key):
    try:
        return str(key.get_editor_property("key_name"))
    except Exception:  # noqa: BLE001
        return str(key)


def mappings(context):
    for prop in ("default_key_mappings", "mappings"):
        try:
            value = context.get_editor_property(prop)
        except Exception:  # noqa: BLE001 - the property moved between engine versions
            continue
        if prop == "default_key_mappings":
            try:
                return list(value.get_editor_property("mappings"))
            except Exception:  # noqa: BLE001
                continue
        return list(value)
    return []


def is_pad(name):
    return name.startswith("Gamepad_") or name.startswith("MixedReality") or name.startswith("OculusTouch")


def run(argv):
    cfg = common.config(argv)
    skip = cfg.get("skip", [])
    ignore = cfg.get("ignore", [])
    want = {k: cfg.get(k, True) is not False for k in ("gamepad", "keyboard", "remap")}
    allowed = [set(p) for p in cfg.get("allow_shared", [])]
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    datas = [d for d in common.assets([], ("InputAction", "InputMappingContext")) if not any(str(d.package_name).startswith(s) for s in skip)]
    actions = {str(d.package_name): unreal.EditorAssetLibrary.load_asset(str(d.package_name)) for d in datas if str(d.asset_class_path.asset_name) == "InputAction"}
    contexts = {str(d.package_name): unreal.EditorAssetLibrary.load_asset(str(d.package_name)) for d in datas if str(d.asset_class_path.asset_name) == "InputMappingContext"}
    found, lines = [], []
    keys_of = {p: [] for p in actions}
    for cpath, context in contexts.items():
        cname = cpath.rsplit("/", 1)[-1]
        by_key = {}
        for m in mappings(context):
            action = m.get_editor_property("action")
            key = key_name(m.get_editor_property("key"))
            if action is None:
                found.append(common.finding("input_missing_action", "fail", "code",
                                            "%s maps %s to an action that no longer exists (deleted?): pressing it does nothing" % (cname, key), cpath))
                continue
            apath = action.get_path_name().split(".")[0]
            keys_of.setdefault(apath, []).append(key)
            if key and key != "None":
                by_key.setdefault(key, set()).add(apath.rsplit("/", 1)[-1])
        for key, names in sorted(by_key.items()):
            if len(names) > 1 and not any(names <= pair for pair in allowed):
                found.append(common.finding("input_shared", "warn", "code", "%s: %s is on %s: one press does both (allow_shared, or separate contexts, if that's meant)"
                                            % (cname, key, " and ".join(sorted(names))), cpath))
        lines.append("%s: %d mapping(s)" % (cname, len(mappings(context))))
    unused = []
    for apath in sorted(actions):
        name = apath.rsplit("/", 1)[-1]
        if common.glob(apath, ignore):
            continue
        keys = [k for k in keys_of.get(apath, []) if k and k != "None"]
        if not keys:
            found.append(common.finding("input_unbound", "fail", "code", "%s is in no mapping context: nothing triggers it" % name, apath))
            continue
        pad = any(is_pad(k) for k in keys)
        board = any(not is_pad(k) for k in keys)
        if want["gamepad"] and not pad:
            found.append(common.finding("input_no_gamepad", "warn", "code", "%s has nothing on a gamepad (%s)" % (name, ", ".join(sorted(set(keys)))), apath))
        if want["keyboard"] and not board:
            found.append(common.finding("input_no_keys", "warn", "code", "%s has nothing on the keyboard or mouse" % name, apath))
        users = [str(r) for r in registry.get_referencers(apath, unreal.AssetRegistryDependencyOptions()) or []]
        if not [u for u in users if u not in contexts]:
            unused.append(name)
    if unused:
        found.append(common.finding("input_unused", "note", "code", "nothing refers to %s: no Blueprint or asset listens for %s" % (", ".join(unused), "them" if len(unused) > 1 else "it")))
    ini = ""
    for f in ("DefaultInput.ini",):
        p = os.path.join(common.project(), "Config", f)
        if os.path.exists(p):
            ini += open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r"^DefaultPlayerInputClass=(\S+)", ini, re.M)
    if contexts and m and "EnhancedPlayerInput" not in m.group(1):
        found.append(common.finding("input_old_input", "fail", "code", "DefaultInput.ini sets the player input class to %s: the mapping contexts never take effect (Project Settings > Input > Default Classes: EnhancedPlayerInput)" % m.group(1)))
    if re.search(r"^\+(ActionMappings|AxisMappings)=", ini, re.M):
        found.append(common.finding("input_old_mappings", "note", "code", "DefaultInput.ini still has old Action/Axis Mappings: Enhanced Input replaces them (deprecated since UE 5.1)"))
    mappable = any(_mappable(a) for a in actions.values())
    user_settings = re.search(r"bEnableUserSettings\s*=\s*True", ini, re.I)
    if actions and want["remap"] and not mappable and not user_settings:
        found.append(common.finding("input_no_remap", "warn", "code", "no Input Action is player-mappable (Player Mappable Key Settings) and Enhanced Input user settings are off: players can't change their keys, which many need"))
    res = {"count": len(actions) + len(contexts), "findings": found,
           "lines": ["%d action(s), %d mapping context(s)" % (len(actions), len(contexts))] + lines,
           "looked_at": "Looked at %d Input Action(s) and %d mapping context(s)." % (len(actions), len(contexts)) if actions or contexts else
           "No Input Actions or mapping contexts%s: the game reads keys directly (key events in Blueprints), which this check can't see." % (
               " (only old Action/Axis Mappings in DefaultInput.ini)" if re.search(r"^\+(ActionMappings|AxisMappings)=", ini, re.M) else "")}
    common.finish("input", res, cfg)


def _mappable(action):
    try:
        return action.get_editor_property("player_mappable_key_settings") is not None
    except Exception:  # noqa: BLE001
        return False

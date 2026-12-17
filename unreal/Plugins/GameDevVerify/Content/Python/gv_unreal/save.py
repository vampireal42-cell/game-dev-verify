"""save CONFIG: the game's own save and load, round trip, in two play sessions (no window): the first changes
the "change" values and calls the save function, the second starts fresh, calls the load function and compares
every tracked value with what was saved.
  save_lost_value   a value came back different after loading (or as the fresh map's: not saved or loaded)  FAIL
  save_error        the save or load function failed, or wasn't found                                          FAIL
  save_untested     nothing in "change": a round trip from the fresh state proves nothing                     WARN
Config (verify/save.json):
  {"runs": [{"name": "midgame", "scene": "/Game/Maps/Level1",
             "save": "Game:SaveGame", "load": "Game:LoadGame",
             "change": {"Game:Gold": 250, "Player:position": [3, 0, 2], "Chest_1:Opened": true},
             "track": ["Chest_2:Opened"] (more values to compare; the change keys always are)}]}
A key is "ActorLabel:Variable" (a Blueprint variable or property) or "ActorLabel:position" (metres); "Player" is the
player's pawn. A function is "ActorLabel:FunctionOrCustomEvent", called with no arguments."""
import math

import unreal

from gv_unreal import common


def editor():
    return unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def game_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()


def find(w, label):
    if label == "Player":
        return unreal.GameplayStatics.get_player_pawn(w, 0)
    for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
        if a.get_actor_label() == label:
            return a
    return None


def read(w, key):
    label, member = key.split(":", 1)
    a = find(w, label)
    if a is None:
        raise KeyError("no actor labelled %s" % label)
    if member == "position":
        p = a.get_actor_location()
        return [round(p.x / 100, 4), round(p.y / 100, 4), round(p.z / 100, 4)]
    try:
        v = a.get_editor_property(member)
    except Exception:  # noqa: BLE001
        v = getattr(a, member)
    return v if isinstance(v, (bool, int, float, str)) else str(v)


def write(w, key, value):
    label, member = key.split(":", 1)
    a = find(w, label)
    if a is None:
        raise KeyError("no actor labelled %s" % label)
    if member == "position":
        a.set_actor_location(unreal.Vector(value[0] * 100, value[1] * 100, value[2] * 100), False, True)
    else:
        try:
            a.set_editor_property(member, value)
        except Exception:  # noqa: BLE001 - not editable on instances: set it as a Blueprint "Set by name" would
            set_by_name(a, member, value)


def set_by_name(obj, name, value):
    """The Set ... Property By Name functions Blueprints use: they write a property the editor won't let
    set_editor_property touch (a variable not editable on instances)."""
    lib = unreal.get_default_object(unreal.SystemLibrary)
    if isinstance(value, bool):
        tries = ["SetBoolPropertyByName"]
    elif isinstance(value, int):
        tries = ["SetIntPropertyByName", "SetInt64PropertyByName", "SetDoublePropertyByName", "SetFloatPropertyByName"]
    elif isinstance(value, float):
        tries = ["SetDoublePropertyByName", "SetFloatPropertyByName"]
    else:
        tries = ["SetStringPropertyByName", "SetNamePropertyByName", "SetTextPropertyByName"]
    last = None
    for fn in tries:
        try:
            lib.call_method(fn, (obj, name, value))
            return
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError("can't set %s: %s" % (name, last))


def call(w, spec):
    label, fn = spec.split(":", 1)
    a = find(w, label)
    if a is None:
        raise KeyError("no actor labelled %s for %s" % (label, spec))
    a.call_method(fn)


def same(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and math.dist(a, b) < 0.01
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) < 1e-4
    return a == b


class Save:
    def __init__(self, argv):
        self.cfg = common.config(argv)
        self.runs = list(self.cfg.get("runs", []))
        self.found, self.lines, self.count = [], [], 0
        self.handle, self.run, self.stage, self.wait = None, None, None, 0

    def start(self):
        self.handle = unreal.register_slate_post_tick_callback(self.tick)

    def begin_play(self, then):
        editor().load_level(self.run["scene"])
        editor().editor_request_begin_play()
        self.stage, self.after, self.waited = "starting", then, 0

    def tick(self, _dt):
        try:
            if self.wait > 0:
                self.wait -= 1
                return
            if self.run is None:
                if not self.runs:
                    return self.finish()
                self.run = self.runs.pop(0)
                self.name = self.run.get("name") or self.run.get("scene", "").rsplit("/", 1)[-1]
                self.keys = list(self.run.get("change", {})) + [k for k in self.run.get("track", []) if k not in self.run.get("change", {})]
                if not self.run.get("change"):
                    self.found.append(common.finding("save_untested", "warn", "", "%s: nothing in \"change\": saving the fresh state and loading it back proves nothing" % self.name))
                if not unreal.EditorAssetLibrary.does_asset_exist(self.run.get("scene", "")):
                    raise RuntimeError("map not found: %s" % self.run.get("scene"))
                return self.begin_play("save")
            w = game_world()
            if self.stage == "starting":
                self.waited += 1
                if self.waited > 1200:
                    raise RuntimeError("play in editor didn't start")
                if w is None or unreal.GameplayStatics.get_world_delta_seconds(w) <= 0 or unreal.GameplayStatics.get_player_pawn(w, 0) is None:
                    return
                self.stage, self.wait = self.after, 3
                return
            if self.stage == "save":
                self.fresh = {k: read(w, k) for k in self.keys}
                for k, v in self.run.get("change", {}).items():
                    write(w, k, v)
                self.saved = {k: read(w, k) for k in self.keys}
                try:
                    call(w, self.run["save"])
                except Exception as e:  # noqa: BLE001
                    self.found.append(common.finding("save_error", "fail", "code", "%s: the save %s failed: %s" % (self.name, self.run.get("save"), e)))
                editor().editor_request_end_play()
                self.stage, self.wait = "restart", 20
                return
            if self.stage == "restart":
                return self.begin_play("load")
            if self.stage == "load":
                try:
                    call(w, self.run["load"])
                except Exception as e:  # noqa: BLE001
                    self.found.append(common.finding("save_error", "fail", "code", "%s: the load %s failed: %s" % (self.name, self.run.get("load"), e)))
                self.stage, self.wait = "compare", 3
                return
            if self.stage == "compare":
                lost = 0
                for k in self.keys:
                    self.count += 1
                    now = read(w, k)
                    if not same(now, self.saved[k]):
                        lost += 1
                        how = "came back as the fresh map's %s: it isn't saved, or isn't loaded" % (now,) if same(now, self.fresh[k]) else "came back as %s" % (now,)
                        self.found.append(common.finding("save_lost_value", "fail", "code", "%s: %s was %s when saved and %s" % (self.name, k, self.saved[k], how), k.split(":")[0]))
                self.lines.append("%-16s %d value(s) round-tripped through %s / %s: %d lost" % (self.name, len(self.keys), self.run.get("save"), self.run.get("load"), lost))
                editor().editor_request_end_play()
                self.run, self.wait = None, 20
        except Exception as e:  # noqa: BLE001 - reported, and the editor still stops
            self.found.append(common.finding("save_error", "fail", "", "%s: %s" % (getattr(self, "name", "?"), e)))
            try:
                editor().editor_request_end_play()
            except Exception:  # noqa: BLE001
                pass
            self.run, self.wait = None, 20

    def finish(self):
        unreal.unregister_slate_post_tick_callback(self.handle)
        common.finish("save", {"count": self.count, "findings": self.found, "lines": self.lines,
                               "looked_at": "Looked at %d value(s)." % self.count}, self.cfg)
        common.done()


SAVE = None


def run(argv):
    global SAVE
    SAVE = Save(argv)  # kept alive for its tick callback
    SAVE.start()

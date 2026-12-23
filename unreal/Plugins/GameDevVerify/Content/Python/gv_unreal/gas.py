"""Exercise granted abilities and observe the live Ability System Component in PIE."""
import unreal

from gv_unreal import common, gameplay, save

FLAGS = ("activated", "granted", "active")
FIELDS = ("attribute", "tag", "stacks")


def validate(step, adapter):
    if not isinstance(step, dict) or not isinstance(step.get("name"), str) or not step["name"].strip():
        raise ValueError("each step needs a name")
    if set(step) - {"name", "activate", "do", "args", "wait_frames", "expect"}:
        raise ValueError("unknown ability step setting")
    if "do" in step and (not adapter or not isinstance(step["do"], str) or not step["do"].strip()):
        raise ValueError("do requires an adapter and action name")
    if "args" in step and ("do" not in step or not isinstance(step["args"], dict)):
        raise ValueError("args requires an adapter action")
    if "activate" in step and (step["activate"] is not True or "do" in step):
        raise ValueError("use activate=true or an adapter action")
    if type(step.get("wait_frames", 1)) is not int or step.get("wait_frames", 1) < 1:
        raise ValueError("wait_frames must be a positive integer")
    gameplay.validate_expectations(step, True)
    for want in step["expect"]:
        key, op = want["key"], want.get("op", "==")
        if key in FLAGS:
            if type(want["value"]) is not bool or op not in ("==", "!="):
                raise ValueError(key + " requires a boolean comparison")
            if key == "activated" and not step.get("activate"):
                raise ValueError("activated needs a cast in this step")
        else:
            field, _, path = key.partition(":")
            if key != "cooldown" and (field not in FIELDS or not path.strip()):
                raise ValueError("unsupported GAS key " + key)
            if field == "attribute" and (path.count(".") != 1 or not all(path.split("."))):
                raise ValueError("use attribute:SetClass.Property")
            if not gameplay.number(want["value"]) or op == "has":
                raise ValueError(key + " requires a numeric comparison")


def load_class(path):
    cls = unreal.load_class(None, path)
    if not cls:
        raise ValueError("missing class " + path)
    return cls


def read_field(lib, system, key):
    field, _, path = key.partition(":")
    if field == "attribute":
        return lib.read_attribute(system, path)
    if field == "tag":
        value = lib.count_tag(system, path)
    elif field == "stacks":
        value = lib.effect_stacks(system, load_class(path))
    else:
        raise ValueError("unsupported GAS key " + key)
    return value if value >= 0 else None


class Scenario(gameplay.Scenario):
    check = "gas"
    validate = staticmethod(validate)

    def __init__(self, cfg):
        super().__init__(cfg)
        self.actor = cfg.get("actor", "Player")
        self.ability = cfg.get("ability")
        if not isinstance(self.ability, str) or not self.ability.startswith("/"):
            raise ValueError("ability must be a full class path")
        self.lib = getattr(unreal, "GVAbilityLibrary", None)
        if not self.lib:
            raise ValueError("run gv-unreal gas to build and load the GameDevVerifyGAS editor module")

    def category(self, step, key):
        return "activation" if key in FLAGS else key.split(":")[0]

    def system(self, world):
        actor = save.find(world, self.actor)
        system = self.lib.find_system(actor) if actor else None
        if not system:
            raise ValueError("no Ability System Component for " + self.actor)
        return system

    def begin(self, run, world, sub, step):
        self.cls = load_class(self.ability)
        self.activated = None
        self.before = self.sample(world, [e["key"] for e in step["expect"] if e.get("op") == "delta"])
        if step.get("activate"):
            system = self.system(world)
            if not self.lib.has_ability(system, self.cls):
                raise ValueError("cannot test activation of an ungranted ability " + self.ability)
            self.activated = self.lib.try_activate(system, self.cls)
        elif "do" in step:
            if self.adapter is None:
                self.adapter = common.load_adapter(self.path, "gv_gas_adapter")
            self.adapter.step(world, step["do"], step.get("args", {}))
        self.due = run.frame + step.get("wait_frames", 1)

    def sample(self, world, keys):
        if not keys:
            return {}
        system = self.system(world)
        granted = self.lib.has_ability(system, self.cls)
        values = {}
        for key in keys:
            if key == "activated":
                value = self.activated
            elif key == "granted":
                value = granted
            elif key == "active":
                value = self.lib.ability_active(system, self.cls) if granted else None
            elif key == "cooldown":
                value = self.lib.cooldown_seconds(system, self.cls) if granted else None
                if value is not None and value < 0:
                    value = None
            else:
                value = read_field(self.lib, system, key)
            values[key] = value
        return values


def run(argv):
    gameplay.run(argv, Scenario)

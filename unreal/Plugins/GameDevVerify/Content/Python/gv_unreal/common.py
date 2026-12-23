"""Shared by the checks inside Unreal: the config, the core's report writer (gv-unreal passes its folder in
GV_CORE), asset lookups and globs."""
import contextlib
import fnmatch
import functools
import importlib.util
import io
import json
import os
import re
import sys

import unreal


PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CHECKOUT = os.path.dirname(os.path.dirname(os.path.dirname(PLUGIN)))  # game-dev-verify's checkout: unreal/Plugins/GameDevVerify


def tools_dir():
    """Where gv-unreal.py and core/ are: the project's tools/ (gv-unreal install), else this checkout's bin/."""
    for d in (os.path.join(project(), "tools"), os.path.join(CHECKOUT, "bin")):
        if os.path.isfile(os.path.join(d, "gv-unreal.py")):
            return d
    return ""


def core_dir():
    """GV_CORE (gv-unreal passes it), else the project's tools/core, else this checkout's core/."""
    given = os.environ.get("GV_CORE", "")
    if given and os.path.isfile(os.path.join(given, "report.py")):
        return given
    for d in (os.path.join(project(), "tools", "core"), os.path.join(CHECKOUT, "core")):
        if os.path.isfile(os.path.join(d, "report.py")):
            return d
    return ""


def core(name):
    path = core_dir()
    if path and path not in sys.path:
        sys.path.insert(0, path)
    return __import__(name)


def finding(check, level, fixer, text, node=""):
    return {"check": check, "level": level, "fixer": fixer, "text": text, "node": node}


def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv[:-1] else default


def project():
    """The project the editor has open. GV_PROJECT (gv-unreal passes it) only when it is that project: an editor
    started from a shell where it names another one (a Godot run, say) still checks its own."""
    own = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
    given = os.environ.get("GV_PROJECT", "")
    try:
        if given and os.path.samefile(given, own):
            return given
    except OSError:
        pass
    return own


def load_adapter(path, name):
    """Load a fresh instance of the project's adapter for this play session."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(project(), path))
    if spec is None or spec.loader is None:
        raise ValueError("expected a Python adapter: %s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def config(argv):
    path = arg(argv, "--config")
    if not path:
        return {}
    if not os.path.isabs(path):
        path = os.path.join(project(), path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


_TEMP_LEVELS = [0]


def new_temp_level(name):
    """Opens a new empty level of the check's own. Unreal saves a new level's map under Saved/, and new_level to a
    name that exists fails (the editor then stays on the map it had, and the check would measure that): each level
    gets a name of its own, and the maps earlier runs left go first."""
    import glob as _glob
    mine = "%s_%d_" % (name, os.getpid())
    for old in _glob.glob(os.path.join(project(), "Saved", name + "*.umap")):
        if mine not in os.path.basename(old):
            try:
                os.remove(old)
            except OSError:
                pass
    _TEMP_LEVELS[0] += 1
    path = "/Temp/%s%d" % (mine, _TEMP_LEVELS[0])
    if not unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level(path):
        raise RuntimeError("could not open an empty level (%s)" % path)
    return path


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


DONE = "GV|done"


# Set by the toolset (gv_unreal.live) when a check runs inside the editor someone has open: then a finished
# check calls it instead of quitting the editor.
LIVE_DONE = None


def done():
    """The check is over. Headless: tells gv-unreal (it stops the editor on this line: -TestExit) and quits the
    editor. Inside an open editor (the toolset): tells the waiting tool call, and leaves the editor alone."""
    if LIVE_DONE is not None:
        LIVE_DONE()
        return
    unreal.log(DONE)
    try:
        unreal.SystemLibrary.quit_editor()
    except Exception:  # noqa: BLE001 - a commandlet has no editor to quit
        pass


def finish(name, res, cfg):
    """Writes the report (reports/gv/NAME.md, .json, .last) with the core, its printout going to the log as GV| lines."""
    report = core("report")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        report.finish(name, res, cfg, os.path.join(project(), "reports", "gv", name + ".md"))
    for line in buf.getvalue().splitlines():
        unreal.log("GV| " + line)


def glob(path, patterns):
    """fnmatch on the package path, or on the asset's name when the pattern has no folder."""
    low = path.lower()
    base = low.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(low if "/" in p else base, p.lower()) for p in patterns)


def referencers(package):
    """The packages that refer to this one."""
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    return sorted({str(p) for p in registry.get_referencers(package, unreal.AssetRegistryDependencyOptions()) or []})


@functools.lru_cache(maxsize=64)
def package_bytes(package):
    if not package.startswith("/Game/"):
        return b""
    base = os.path.join(project(), "Content", *package.split("/")[2:])
    for ext in (".uasset", ".umap"):
        try:
            with open(base + ext, "rb") as fh:
                return fh.read()
        except OSError:
            pass
    return b""


def package_names(package, name):
    """Whether a saved package has this name in it, as a call, a notify or a binding to it does."""
    return re.search(rb"(?<!\w)" + re.escape(name.encode("utf-8")) + rb"(?!\w)", package_bytes(package)) is not None


def assets(patterns, classes=None):
    """Asset data under /Game whose package path matches any pattern (and whose class is one of classes)."""
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    found = []
    for data in registry.get_assets_by_path("/Game", recursive=True):
        package = str(data.package_name)
        kind = str(data.asset_class_path.asset_name)
        if classes and kind not in classes:
            continue
        if not patterns or glob(package, patterns):
            found.append(data)
    return sorted(found, key=lambda d: str(d.package_name))

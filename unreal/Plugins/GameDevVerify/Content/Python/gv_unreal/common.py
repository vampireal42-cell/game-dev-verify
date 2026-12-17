"""Shared by the checks inside Unreal: the config, the core's report writer (gv-unreal passes its folder in
GV_CORE), asset lookups and globs."""
import contextlib
import fnmatch
import io
import json
import os
import sys

import unreal


def core(name):
    path = os.environ.get("GV_CORE", "")
    if path and path not in sys.path:
        sys.path.insert(0, path)
    return __import__(name)


def finding(check, level, fixer, text, node=""):
    return {"check": check, "level": level, "fixer": fixer, "text": text, "node": node}


def arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv[:-1] else default


def project():
    return os.environ.get("GV_PROJECT") or unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())


def config(argv):
    path = arg(argv, "--config")
    if not path:
        return {}
    if not os.path.isabs(path):
        path = os.path.join(project(), path)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


DONE = "GV|done"


def done():
    """Tells gv-unreal the check is over (it stops the editor on this line: -TestExit) and quits the editor."""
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

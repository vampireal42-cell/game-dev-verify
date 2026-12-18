"""startup: opens each map after an empty one (garbage collected between), and measures how long the load
took, how much memory it added, roughly how much texture memory it needs, and which files it pulls in are
biggest. The editor's load is not a cooked build's (assets aren't cooked, no BeginPlay runs): a guide to
compare maps and catch one that suddenly got heavy, not a promise.
Config (verify/startup.json; optional: the game's default map):
  {"scenes": ["/Game/Maps/Main"], "budget_ms": 3000, "memory_mb": 1024, "texture_mb": 512, "big_file_mb": 50,
   "biggest": 5, "repeats": 2 (the fastest counts)}
Findings, the same as Godot's and Unity's: startup_scene (fail), startup_slow (fail), startup_memory (fail),
startup_textures (warn), startup_big_file (note).
"""
import os
import time

import unreal

from gv_unreal import common
from gv_unreal.perf import memory_mb

# Bytes per texel by compression setting, as cooked for desktop (BC1 half a byte; BC3/BC5/BC7 one; HDR eight).
BYTES = {"TC_DEFAULT": 1.0, "TC_NORMALMAP": 1.0, "TC_MASKS": 1.0, "TC_GRAYSCALE": 1.0, "TC_ALPHA": 1.0,
         "TC_HDR": 8.0, "TC_HDR_COMPRESSED": 1.0, "TC_EDITOR_ICON": 4.0, "TC_VECTOR_DISPLACEMENTMAP": 4.0, "TC_BC7": 1.0}


def default_map():
    try:
        settings = unreal.find_object(None, "/Script/EngineSettings.Default__GameMapsSettings")
        m = str(settings.get_editor_property("game_default_map").export_text()) if settings else ""
    except Exception:  # noqa: BLE001 - no setting: no default
        return ""
    return m.split(".")[0].strip("\"'") if m.startswith("/Game/") else ""


def files_of(package):
    """The package's files on disk under Content (.umap/.uasset and their .uexp/.ubulk), in MB."""
    base = os.path.join(common.project(), "Content", package[len("/Game/"):].replace("/", os.sep))
    return sum(os.path.getsize(base + ext) for ext in (".umap", ".uasset", ".uexp", ".ubulk") if os.path.exists(base + ext)) / 1048576.0


def dependencies(registry, package):
    options = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True,
                                                    include_searchable_names=False, include_soft_management_references=False,
                                                    include_hard_management_references=False)
    seen, todo = set(), [package]
    while todo:
        p = todo.pop()
        for d in registry.get_dependencies(p, options) or []:
            d = str(d)
            if d.startswith("/Game/") and d not in seen and d != package:
                seen.add(d)
                todo.append(d)
    return sorted(seen)


def texture_mb(registry, package):
    for data in registry.get_assets_by_package_name(package) or []:
        if str(data.asset_class_path.asset_name) not in ("Texture2D", "TextureCube"):
            continue
        tex = unreal.load_asset(str(data.package_name) + "." + str(data.asset_name))
        if tex is None:
            return 0.0
        x, y = tex.blueprint_get_size_x(), tex.blueprint_get_size_y()
        kind = str(tex.get_editor_property("compression_settings")).rsplit(".", 1)[-1].split(":")[0].strip()
        return x * y * BYTES.get(kind, 1.0) * 4 / 3 / 1048576.0  # with mipmaps
    return 0.0


def run(argv):
    cfg = common.config(argv)
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    level_editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    scenes = cfg.get("scenes") or [m for m in [default_map()] if m]
    found, lines, data, count = [], [], {}, 0
    if not scenes:
        common.finish("startup", {"count": 0, "findings": [], "lines": [], "data": {},
                                  "looked_at": "No maps: list them in \"scenes\" (the project has no game default map)."}, cfg)
        return
    budget, mem_budget, tex_budget = cfg.get("budget_ms", 3000), cfg.get("memory_mb", 1024), cfg.get("texture_mb", 512)
    for path in scenes:
        name = path.rsplit("/", 1)[-1]
        if not unreal.EditorAssetLibrary.does_asset_exist(path):
            found.append(common.finding("startup_scene", "fail", "", "can't find %s" % path, path))
            continue
        best, memory = None, 0.0
        for _ in range(max(1, cfg.get("repeats", 2))):
            level_editor.new_level("/Temp/GvStartupEmpty")
            unreal.SystemLibrary.collect_garbage()
            before = memory_mb()
            t0 = time.perf_counter()
            ok = level_editor.load_level(path)
            ms = (time.perf_counter() - t0) * 1000.0
            if not ok:
                best = None
                break
            if best is None or ms < best:
                best, memory = ms, max(0.0, memory_mb() - before)
        if best is None:
            found.append(common.finding("startup_scene", "fail", "", "%s didn't load" % path, path))
            continue
        count += 1
        deps = [(d, files_of(d)) for d in dependencies(registry, path)]
        tex = sum(texture_mb(registry, d) for d, _ in deps)
        disk = sum(mb for _, mb in deps) + files_of(path)
        lines.append("%-24s load %6.0f ms, +%.1f MB memory, ~%.2f MB textures, %d file(s) %.2f MB on disk" % (name, best, memory, tex, len(deps), disk))
        for d, mb in sorted(deps, key=lambda x: -x[1])[:cfg.get("biggest", 5)]:
            lines.append("    %9.1f KB  %s" % (mb * 1024, d))
            if mb >= cfg.get("big_file_mb", 50):
                found.append(common.finding("startup_big_file", "note", "art", "%s pulls in %s, %.1f MB on disk" % (name, d, mb), d))
        if best > budget:
            found.append(common.finding("startup_slow", "fail", "code", "%s takes %.0f ms to load in the editor, budget %.0f ms" % (name, best, budget), path))
        if memory > mem_budget:
            found.append(common.finding("startup_memory", "fail", "code", "%s adds %.0f MB of memory, budget %.0f MB" % (name, memory, mem_budget), path))
        if tex > tex_budget:
            found.append(common.finding("startup_textures", "warn", "art", "%s's textures need about %.0f MB, budget %.0f MB (smaller textures, a lower max size, fewer 4K maps)" % (
                name, tex, tex_budget), path))
        data[path] = {"load_ms": round(best, 1), "memory_mb": round(memory, 1), "texture_mb": round(tex, 1), "files": len(deps), "disk_mb": round(disk, 2)}
    common.finish("startup", {"count": count, "findings": found, "lines": lines, "data": data,
                              "looked_at": "Looked at %d map(s), each opened after an empty one." % count}, cfg)

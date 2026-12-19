"""load: loads every asset under /Game (and the skip list's complement), compiles every Blueprint, opens every
map. Before each one it logs a marker ("GV|asset /Game/X Class"), so gv-unreal can tell which asset each
error and warning the engine logs belongs to. Writes what it looked at to --out as JSON."""
import json

import unreal


def _arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv[:-1] else default


def run(argv):
    out = _arg(argv, "--out")
    root = _arg(argv, "--root", "/Game")
    skip = [s for s in (_arg(argv, "--skip", "") or "").split(",") if s]
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    assets = registry.get_assets_by_path(root, recursive=True)
    seen = []
    only = _arg(argv, "--only-file")
    if only:  # gv-unreal changed: the changed packages and everything that refers to them, however far up
        with open(only, encoding="utf-8") as fh:
            wanted = {l.strip() for l in fh if l.strip()}
        ref_options = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True)
        todo = list(wanted)
        while todo:
            for ref in registry.get_referencers(todo.pop(), ref_options) or []:
                ref = str(ref)
                if ref.startswith("/Game/") and ref not in wanted:
                    wanted.add(ref)
                    todo.append(ref)
        assets = [a for a in assets if str(a.package_name) in wanted]
        unreal.log("GV| %d changed package(s) and what refers to them: %d asset(s)" % (len(wanted), len(assets)))
    level_editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    options = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True,
                                                    include_searchable_names=False, include_soft_management_references=False,
                                                    include_hard_management_references=False)

    def missing(package):
        """Packages under /Game this one depends on that no longer exist. The log doesn't always say: a material
        instance whose parent was deleted loads quietly with no parent."""
        gone = []
        for dep in registry.get_dependencies(package, options) or []:
            dep = str(dep)
            # A map's _BuiltData is its baked lighting: made by Build > Build Lighting, often kept out of git.
            if dep.startswith("/Game/") and not dep.endswith("_BuiltData") and not registry.get_assets_by_package_name(dep):
                gone.append(dep)
        return sorted(set(gone))

    for data in sorted(assets, key=lambda a: str(a.package_name)):
        package = str(data.package_name)
        if any(package.startswith(s) for s in skip):
            continue
        kind = str(data.asset_class_path.asset_name)
        unreal.log("GV|asset %s %s" % (package, kind))
        item = {"package": package, "class": kind, "loaded": False, "missing": missing(package)}
        asset = unreal.EditorAssetLibrary.load_asset(package)
        item["loaded"] = asset is not None
        if isinstance(asset, unreal.Blueprint):
            unreal.BlueprintEditorLibrary.compile_blueprint(asset)
            item["compiled"] = True
            parent = None
            try:
                parent = asset.get_editor_property("parent_class")
            except Exception:  # noqa: BLE001 - older engines don't expose it
                pass
            item["parent"] = parent.get_name() if parent else None
        if kind == "World":
            item["opened"] = bool(level_editor.load_level(package))
            if item["opened"]:
                actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
                item["actors"] = len(actors)
                empty = []
                for actor in actors:
                    for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
                        if comp.get_editor_property("static_mesh") is None:
                            empty.append("%s.%s" % (actor.get_actor_label(), comp.get_name()))
                item["empty_meshes"] = empty
        seen.append(item)
    unreal.log("GV|end")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump({"assets": seen}, fh, indent=1)
    unreal.log("GV| loaded %d asset(s)" % len(seen))

"""data CONFIG: game data against rules, every value side by side (core/data_check.py: the Godot and Unity data
checks' config and findings). A record is a data table row, a data asset, or a Blueprint's defaults (the item,
enemy or level Blueprints many games keep their numbers in).
  {"sets": [{"name": "items", "files": ["/Game/Data/Items/*"], "class": "ItemData",
             "fields": {"Weight": {"min": 0, "max": 50}, "Title": {"required": true}, "Icon": {"exists": true}},
             "unique": ["Id"], "table": ["Id", "Weight"]}]}
"class" is the row struct, the asset's class or the Blueprint's parent class (any in its chain); field names are
as the editor shows them, spaces left out (Max Health or MaxHealth)."""
import unreal

from gv_unreal import common


def plain(value):
    """A property value as the rules read it: numbers and text as they are, an asset as its path, a name or enum as
    its text."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (unreal.Name, unreal.Text)):
        return str(value)
    if isinstance(value, unreal.Object):
        return value.get_path_name()
    if isinstance(value, unreal.EnumBase):
        return value.name
    try:
        return [plain(v) for v in value]
    except TypeError:
        return str(value)


def class_chain(asset):
    """The class names of an asset (or a Blueprint's generated class) and its parents: Blueprint parents through
    their Blueprints, then the native classes as far as Python can see them. Blueprint classes appear both as
    BP_Item_C and BP_Item."""
    names = []
    bel = unreal.BlueprintEditorLibrary
    bp = asset if isinstance(asset, unreal.Blueprint) else None
    cls = bp.generated_class() if bp else asset.get_class()
    for _ in range(32):
        if not cls:
            break
        names.append(cls.get_name())
        try:
            bp = bel.get_blueprint_for_class(cls) if not bp else bp
            parent = bel.get_blueprint_parent_class(bp) if bp else None
        except Exception:  # noqa: BLE001
            parent = None
        bp = None
        cls = parent
    return names + [n[:-2] for n in names if n.endswith("_C")]


def props(obj, fields):
    out = {}
    for field in fields:
        for name in (field, common_snake(field)):
            try:
                out[field] = plain(obj.get_editor_property(name))
                break
            except Exception:  # noqa: BLE001 - not a property of this object under that name
                continue
    return out


def common_snake(name):
    """MaxHealth -> max_health: how Python sees a C++ or Blueprint property."""
    out = ""
    for i, ch in enumerate(name.replace(" ", "")):
        if ch.isupper() and i and not name[i - 1].isupper():
            out += "_"
        out += ch.lower()
    return out


def records(spec):
    """[(name, {field: value})] for one set."""
    wanted = list(spec.get("fields", {})) + [c for c in spec.get("table", []) + spec.get("unique", []) if c not in spec.get("fields", {})]
    cls = spec.get("class", "")
    out = []
    for data in common.assets(spec.get("files", [])):
        path = str(data.package_name)
        asset = unreal.EditorAssetLibrary.load_asset(path)
        if isinstance(asset, unreal.DataTable):
            struct = asset.get_editor_property("row_struct")
            if cls and (not struct or struct.get_name() not in (cls, "F" + cls)):
                continue
            columns = [str(c) for c in unreal.DataTableFunctionLibrary.get_data_table_column_names(asset)]
            values = {c: [str(v) for v in unreal.DataTableFunctionLibrary.get_data_table_column_as_string(asset, c)] for c in columns}
            for i, row in enumerate(unreal.DataTableFunctionLibrary.get_data_table_row_names(asset)):
                record = {}
                for field in wanted:
                    key = next((c for c in columns if c.replace(" ", "").lower() == field.replace(" ", "").lower()), None)
                    if key is not None:
                        record[field] = values[key][i]
                out.append(("%s.%s" % (path.rsplit("/", 1)[-1], row), record))
            continue
        target = asset
        if isinstance(asset, unreal.Blueprint):
            if cls and cls not in class_chain(asset):
                continue
            target = unreal.get_default_object(asset.generated_class())
        elif cls and cls not in class_chain(asset):
            continue
        out.append((path.rsplit("/", 1)[-1], props(target, wanted)))
    return out


def exists(value):
    path = str(value).split(".")[0].strip("'\"")
    return unreal.EditorAssetLibrary.does_asset_exist(path)


def run(argv):
    cfg = common.config(argv)
    rules = common.core("data_check")
    found, lines, count = [], [], 0
    for spec in cfg.get("sets", []):
        recs = records(spec)
        count += len(recs)
        more, table = rules.check_set(spec, recs, exists)
        found += more
        lines += table
    res = {"count": count, "findings": found, "lines": lines,
           "looked_at": "Looked at %d record(s) in %d set(s)." % (count, len(cfg.get("sets", [])))}
    common.finish("data", res, cfg)

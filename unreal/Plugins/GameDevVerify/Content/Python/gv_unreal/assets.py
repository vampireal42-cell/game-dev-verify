"""assets CONFIG: static meshes and textures against rules per asset type, and a credits row for every asset
(core/credits.py). The config keys are the Godot and Unity asset checks'; sizes are in metres, given as
[width, height, depth] with height up (Unreal's Z), so one config reads the same in every engine.
  "models": ["/Game/Art/**"], "textures": ["/Game/Art/**"], "audio": [] (credits only)
  "types": {"prop": {"match": ["*crate*"], "size_min": [0.1, 0.1, 0.1], "size_max": [5, 5, 5], "upright": false,
            "pivot": "base"|"center"|"any", "tris": 5000, "materials": 4, "collision": "required"|"optional"|"none"}}
  "texture_rules": {"max_size": 2048, "power_of_two": true, "mipmaps": ["*ground*"], "pixel_art": ["/Game/Sprites/*"],
                    "multiple_of": 16}
  "credits": {"file": "CREDITS.md", "file_column": "File", "ai_column": "AI tool"}
Findings: model_size (with a hint when 100 times off: made in metres or millimetres), model_upright, model_pivot,
model_tris, model_materials, model_collision, texture_size, texture_npot, texture_mipmaps, texture_pixel_art,
texture_grid, credits_missing, credits_ai_blank."""
import os

import unreal

from gv_unreal import common



def meshes():
    """The static mesh tools: the editor subsystem, or the older library where the subsystem isn't up."""
    return unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.EditorStaticMeshLibrary


def source_name(asset):
    try:
        files = asset.get_editor_property("asset_import_data").extract_filenames()
        return os.path.basename(files[0]) if files else ""
    except Exception:  # noqa: BLE001
        return ""


def collision_shapes(mesh):
    """Simple collision shapes in the mesh's body setup (boxes, spheres, capsules, convex hulls)."""
    try:
        geom = mesh.get_editor_property("body_setup").get_editor_property("agg_geom")
        return sum(len(geom.get_editor_property(k)) for k in ("box_elems", "sphere_elems", "sphyl_elems", "convex_elems"))
    except Exception:  # noqa: BLE001
        return max(0, meshes().get_simple_collision_count(mesh))


def label(value):
    return getattr(value, "name", str(value)).replace("TF_", "").replace("TC_", "")


def triangles(mesh):
    for call in (lambda: mesh.get_num_triangles(0), lambda: meshes().get_number_verts(mesh, 0) // 2):
        try:
            return int(call())
        except Exception:  # noqa: BLE001 - not every engine version has get_num_triangles in Python
            continue
    return 0


def model(path, mesh, tname, rule, found, lines):
    name = path.rsplit("/", 1)[-1]
    box = mesh.get_bounding_box()
    lo, hi = box.min, box.max
    size = [(hi.x - lo.x) / 100, (hi.z - lo.z) / 100, (hi.y - lo.y) / 100]  # [width, height, depth] in metres
    tris = triangles(mesh)
    mats = len(mesh.get_editor_property("static_materials"))
    simple = collision_shapes(mesh)
    complex_as_simple = False
    try:
        flag = mesh.get_editor_property("body_setup").get_editor_property("collision_trace_flag")
        complex_as_simple = flag == unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE
    except Exception:  # noqa: BLE001
        pass
    lines.append("%-24s %-8s %.3g x %.3g x %.3g m, %d tris, %d material(s), %d collision shape(s)" % (name, tname or "-", size[0], size[1], size[2], tris, mats, simple))
    if not rule:
        return
    smin, smax = rule.get("size_min", [0, 0, 0]), rule.get("size_max", [1e9] * 3)
    if any(s < a for s, a in zip(size, smin)) or any(s > b for s, b in zip(size, smax)):
        def fits(f):
            return all(a <= s * f <= b for s, a, b in zip(size, smin, smax))
        hint = ""
        if fits(100):
            hint = ": 100 times too small, so it was probably made in metres (Unreal works in centimetres: scale it up 100 in the source, or the import's Uniform Scale)"
        elif fits(0.01) or fits(0.1):
            hint = ": 10 or 100 times too big (made in millimetres, or scaled twice? check the import's Uniform Scale)"
        found.append(common.finding("model_size", "fail", "art", "%s is %.3g x %.3g x %.3g m; a %s should be %s to %s%s" % (
            name, size[0], size[1], size[2], tname, " x ".join("%g" % v for v in smin), " x ".join("%g" % v for v in smax), hint), path))
    if rule.get("upright") and size[1] < max(size[0], size[2]):
        found.append(common.finding("model_upright", "fail", "art", "%s is lying down: %.2f m tall, %.2f m long (exported Y up? rotate it in the source, or the import's rotation)" % (
            name, size[1], max(size[0], size[2])), path))
    pivot = rule.get("pivot", "any")
    tol = max(2.0, (hi.z - lo.z) * 0.02)
    if pivot == "base" and abs(lo.z) > tol:
        found.append(common.finding("model_pivot", "fail", "art", "%s's pivot is %.2f m %s its base: placed on the ground it %s (move the pivot to the bottom in the source)" % (
            name, abs(lo.z) / 100, "above" if lo.z < 0 else "below", "sinks into it" if lo.z < 0 else "floats"), path))
    if pivot == "center":
        c = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, (lo.z + hi.z) / 2)
        if max(abs(v) for v in c) > tol:
            found.append(common.finding("model_pivot", "fail", "art", "%s's pivot is off its centre" % name, path))
    if "tris" in rule and tris > rule["tris"]:
        found.append(common.finding("model_tris", "warn", "art", "%s has %d triangles; a %s should have at most %d" % (name, tris, tname, rule["tris"]), path))
    if "materials" in rule and mats > rule["materials"]:
        found.append(common.finding("model_materials", "warn", "art", "%s uses %d materials; a %s should use at most %d (each one is a draw call)" % (name, mats, tname, rule["materials"]), path))
    collision = rule.get("collision", "optional")
    has = simple > 0 or complex_as_simple
    if collision == "required" and not has:
        found.append(common.finding("model_collision", "fail", "art", "%s has no collision: things pass through it (add simple collision in the mesh editor, or import with collision)" % name, path))
    if collision == "none" and has:
        found.append(common.finding("model_collision", "warn", "art", "%s has collision, but a %s shouldn't" % (name, tname), path))


def texture(path, tex, rules, found, lines):
    name = path.rsplit("/", 1)[-1]
    w, h = tex.blueprint_get_size_x(), tex.blueprint_get_size_y()
    try:
        source = tex.get_editor_property("source")
        w, h = source.get_size_x(), source.get_size_y()
    except Exception:  # noqa: BLE001 - the imported size is close enough
        pass
    max_size = tex.get_editor_property("max_texture_size")
    mips = tex.get_editor_property("mip_gen_settings")
    no_mips = mips == unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS
    filt = tex.get_editor_property("filter")
    comp = tex.get_editor_property("compression_settings")
    imported = max(w, h) if not max_size else min(max(w, h), max_size)
    lines.append("%-24s %dx%d, max size %s, mipmaps %s, filter %s, compression %s" % (name, w, h, max_size or "none", "off" if no_mips else "on", label(filt), label(comp)))
    limit = rules.get("max_size", 0)
    if limit and imported > limit:
        found.append(common.finding("texture_size", "warn", "art", "%s is %dx%d and loads at %d; the limit is %d (set its Maximum Texture Size to %d, or its LOD group)" % (name, w, h, imported, limit, limit), path))
    pot = w & (w - 1) == 0 and h & (h - 1) == 0
    pixel = common.glob(path, rules.get("pixel_art", []))
    if rules.get("power_of_two") and not pot and not pixel:
        found.append(common.finding("texture_npot", "warn", "art", "%s is %dx%d, not a power of two: no mipmaps and no streaming" % (name, w, h), path))
    if common.glob(path, rules.get("mipmaps", [])) and no_mips:
        found.append(common.finding("texture_mipmaps", "warn", "art", "%s has no mipmaps: it shimmers when seen from afar" % name, path))
    if pixel:
        wrong = []
        if filt != unreal.TextureFilter.TF_NEAREST:
            wrong.append("filter %s (Nearest keeps pixels sharp)" % label(filt))
        if not no_mips:
            wrong.append("mipmaps on")
        if comp not in (unreal.TextureCompressionSettings.TC_EDITOR_ICON, unreal.TextureCompressionSettings.TC_VECTOR_DISPLACEMENTMAP):
            wrong.append("compression %s (smears pixels: UserInterface2D keeps them)" % label(comp))
        if wrong:
            found.append(common.finding("texture_pixel_art", "fail", "art", "%s is pixel art but loads blurred: %s" % (name, ", ".join(wrong)), path))
        grid = rules.get("multiple_of", 0)
        if grid and (w % grid or h % grid):
            found.append(common.finding("texture_grid", "warn", "art", "%s is %dx%d, not whole %d px tiles" % (name, w, h, grid), path))


def run(argv):
    cfg = common.config(argv)
    found, lines = [], []
    types = cfg.get("types", {})
    models = common.assets(cfg.get("models", []), ("StaticMesh",)) if cfg.get("models") else []
    textures = common.assets(cfg.get("textures", []), ("Texture2D",)) if cfg.get("textures") else []
    sounds = common.assets(cfg.get("audio", []), ("SoundWave",)) if cfg.get("audio") else []
    credited = []
    for data in models:
        path = str(data.package_name)
        mesh = unreal.EditorAssetLibrary.load_asset(path)
        tname, rule = next(((n, r) for n, r in types.items() if common.glob(path, r.get("match", []))), (None, None))
        model(path, mesh, tname, rule, found, lines)
        credited.append((path.rsplit("/", 1)[-1], [path.rsplit("/", 1)[-1], source_name(mesh), path]))
    for data in textures:
        path = str(data.package_name)
        tex = unreal.EditorAssetLibrary.load_asset(path)
        texture(path, tex, cfg.get("texture_rules", {}), found, lines)
        credited.append((path.rsplit("/", 1)[-1], [path.rsplit("/", 1)[-1], source_name(tex), path]))
    for data in sounds:
        path = str(data.package_name)
        credited.append((path.rsplit("/", 1)[-1], [path.rsplit("/", 1)[-1], source_name(unreal.EditorAssetLibrary.load_asset(path)), path]))
    data_out = {}
    if "credits" in cfg:
        credit_findings, tools = common.core("credits").check(common.project(), cfg["credits"], credited)
        found += credit_findings
        data_out["ai_tools"] = tools
        if tools:
            lines.append("credits: " + ", ".join("%s %d" % kv for kv in sorted(tools.items())))
    res = {"count": len(models) + len(textures), "findings": found, "lines": lines, "data": data_out,
           "looked_at": "Looked at %d mesh(es), %d texture(s)%s." % (len(models), len(textures), " and %d sound(s) for credits" % len(sounds) if sounds else "")}
    common.finish("assets", res, cfg)

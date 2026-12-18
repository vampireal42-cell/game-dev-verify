using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity assets CONFIG: imported models and textures against rules per asset type, and a credits row for
    /// every asset (who made it, the licence, which AI tool if any). The Godot asset audit's config keys:
    ///   "models": ["Assets/Art/**/*.fbx"], "textures": ["Assets/Art/**/*.png"], "audio": [...] (credits only)
    ///   "types": {"prop": {"match": ["*crate*"], "size_min": [0.1, 0.1, 0.1], "size_max": [5, 5, 5], "upright": false,
    ///             "pivot": "base"|"center"|"any", "tris": 5000, "materials": 4, "collision": "required"|"optional"|"none"}}
    ///            first type whose "match" fits wins
    ///   "texture_rules": {"max_size": 2048, "power_of_two": true, "mipmaps": ["*ground*"], "pixel_art": ["Assets/Sprites/**"],
    ///                     "multiple_of": 16}
    ///   "credits": {"file": "CREDITS.md", "file_column": "File", "ai_column": "AI tool"}
    /// Findings: model_size (with a hint when it's 100 times off: centimetres), model_upright, model_pivot,
    /// model_tris, model_materials, model_collision, texture_size, texture_npot, texture_mipmaps, texture_pixel_art,
    /// texture_grid, credits_missing, credits_ai_blank.
    /// </summary>
    public static class AssetsCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result();
            var models = Gv.Find(Gv.Strings(config, "models"));
            var textures = Gv.Find(Gv.Strings(config, "textures"));
            var audio = Gv.Find(Gv.Strings(config, "audio"));
            var types = Gv.Object(config, "types");
            foreach (string path in models)
            {
                r.Count++;
                var kv = types.FirstOrDefault(t => Gv.AnyGlob(path, Gv.Strings(t.Value as Dictionary<string, object>, "match")));
                Model(path, kv.Key, kv.Value as Dictionary<string, object>, r);
            }
            var rules = Gv.Object(config, "texture_rules");
            foreach (string path in textures)
            {
                r.Count++;
                Texture(path, rules, r);
            }
            if (config.ContainsKey("credits")) Credits(Gv.Object(config, "credits"), models.Concat(textures).Concat(audio).ToList(), r);
            r.LookedAt = $"Looked at {models.Count} model(s), {textures.Count} texture(s){(audio.Count > 0 ? $" and {audio.Count} sound(s) for credits" : "")}.";
            return r;
        }

        /// <summary>A renderer's box in its rest pose. A skinned mesh's own bounds are Unity's loose box round
        /// every bone through every clip (taller, deeper and lower than the model): the size and pivot of a
        /// character are those of its mesh as modelled, placed where the renderer is.</summary>
        static Bounds RestBounds(Renderer rd)
        {
            if (!(rd is SkinnedMeshRenderer smr) || smr.sharedMesh == null)
                return rd.bounds;
            var local = smr.sharedMesh.bounds;
            var m = smr.transform.localToWorldMatrix;
            var b = new Bounds(m.MultiplyPoint3x4(local.min), Vector3.zero);
            for (int i = 0; i < 8; i++)
                b.Encapsulate(m.MultiplyPoint3x4(new Vector3((i & 1) == 0 ? local.min.x : local.max.x,
                    (i & 2) == 0 ? local.min.y : local.max.y, (i & 4) == 0 ? local.min.z : local.max.z)));
            return b;
        }

        static void Model(string path, string typeName, Dictionary<string, object> type, Result r)
        {
            string file = Path.GetFileName(path);
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (asset == null)
            {
                r.Findings.Add(new Finding("model_size", Finding.Fail, "art", $"{file} doesn't import as a model").On(path));
                return;
            }
            var go = (GameObject)Object.Instantiate(asset);
            try
            {
                go.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
                var renderers = go.GetComponentsInChildren<Renderer>(true);
                var b = renderers.Length > 0 ? RestBounds(renderers[0]) : new Bounds();
                foreach (var rd in renderers) b.Encapsulate(RestBounds(rd));
                long tris = go.GetComponentsInChildren<MeshFilter>(true).Where(m => m.sharedMesh != null).Select(m => m.sharedMesh)
                    .Concat(go.GetComponentsInChildren<SkinnedMeshRenderer>(true).Where(s => s.sharedMesh != null).Select(s => s.sharedMesh))
                    .Sum(m => Enumerable.Range(0, m.subMeshCount).Sum(i => (long)m.GetIndexCount(i)) / 3);
                int mats = renderers.SelectMany(rd => rd.sharedMaterials).Where(m => m != null).Distinct().Count();
                Vector3 s = b.size;
                r.Lines.Add($"{file,-28} {typeName ?? "-",-8} {s.x:0.##} x {s.y:0.##} x {s.z:0.##} m, {tris} tris, {mats} material(s)");
                if (type == null) return;
                Vector3 V(string key, Vector3 fallback) => type.TryGetValue(key, out var v) && v is List<object> l && l.Count == 3
                    ? new Vector3(System.Convert.ToSingle(l[0]), System.Convert.ToSingle(l[1]), System.Convert.ToSingle(l[2])) : fallback;
                Vector3 lo = V("size_min", Vector3.zero), hi = V("size_max", Vector3.one * 1e9f);
                if (s.x < lo.x || s.y < lo.y || s.z < lo.z || s.x > hi.x || s.y > hi.y || s.z > hi.z)
                {
                    float big = Mathf.Max(s.x / hi.x, s.y / hi.y, s.z / hi.z), small = Mathf.Max(lo.x / Mathf.Max(s.x, 1e-6f), lo.y / Mathf.Max(s.y, 1e-6f), lo.z / Mathf.Max(s.z, 1e-6f));
                    string hint = big >= 30f ? ": about 100 times too big, so it was probably made in centimetres (set the model's Scale Factor, or Convert Units)"
                        : small >= 30f ? ": about 100 times too small (metres exported as centimetres? check the Scale Factor)" : "";
                    r.Findings.Add(new Finding("model_size", Finding.Fail, "art",
                        $"{file} is {s.x:0.##} x {s.y:0.##} x {s.z:0.##} m; a {typeName} should be {lo.x:0.##} x {lo.y:0.##} x {lo.z:0.##} to {hi.x:0.##} x {hi.y:0.##} x {hi.z:0.##}{hint}").On(path));
                }
                if (type.TryGetValue("upright", out var up) && up is bool ub && ub && s.y < Mathf.Max(s.x, s.z))
                    r.Findings.Add(new Finding("model_upright", Finding.Fail, "art", $"{file} is lying down: {s.y:0.##} m tall, {Mathf.Max(s.x, s.z):0.##} m long (exported with Z up? rotate it in the source, or Bake Axis Conversion)").On(path));
                string pivot = type.TryGetValue("pivot", out var pv) ? pv as string ?? "any" : "any";
                float tol = Mathf.Max(0.02f, s.y * 0.02f);
                if (pivot == "base" && Mathf.Abs(b.min.y) > tol)
                    r.Findings.Add(new Finding("model_pivot", Finding.Fail, "art", $"{file}'s pivot is {Mathf.Abs(b.min.y):0.##} m {(b.min.y < 0 ? "above" : "below")} its base: placed on the ground it {(b.min.y < 0 ? "sinks into it" : "floats")} (move the pivot to the bottom in the source)").On(path));
                if (pivot == "center" && b.center.magnitude > tol)
                    r.Findings.Add(new Finding("model_pivot", Finding.Fail, "art", $"{file}'s pivot is {b.center.magnitude:0.##} m from its centre").On(path));
                if (type.ContainsKey("tris") && tris > Gv.Number(type, "tris", 0))
                    r.Findings.Add(new Finding("model_tris", Finding.Warn, "art", $"{file} has {tris} triangles; a {typeName} should have at most {Gv.Number(type, "tris", 0)}").On(path));
                if (type.ContainsKey("materials") && mats > Gv.Number(type, "materials", 0))
                    r.Findings.Add(new Finding("model_materials", Finding.Warn, "art", $"{file} uses {mats} materials; a {typeName} should use at most {Gv.Number(type, "materials", 0)} (each one is a draw call)").On(path));
                string collision = type.TryGetValue("collision", out var cv) ? cv as string ?? "optional" : "optional";
                bool hasCollider = go.GetComponentsInChildren<Collider>(true).Length > 0 || (AssetImporter.GetAtPath(path) as ModelImporter)?.addCollider == true;
                if (collision == "required" && !hasCollider)
                    r.Findings.Add(new Finding("model_collision", Finding.Fail, "art", $"{file} has no collision: things pass through it (tick Generate Colliders in its import settings, or add colliders on its prefab and use that)").On(path));
                if (collision == "none" && hasCollider)
                    r.Findings.Add(new Finding("model_collision", Finding.Warn, "art", $"{file} has collision, but a {typeName} shouldn't").On(path));
            }
            finally
            {
                Object.DestroyImmediate(go);
            }
        }

        static void Texture(string path, Dictionary<string, object> rules, Result r)
        {
            string file = Path.GetFileName(path);
            var imp = AssetImporter.GetAtPath(path) as TextureImporter;
            if (imp == null) return;
            imp.GetSourceTextureWidthAndHeight(out int w, out int h);
            int imported = Mathf.Min(Mathf.Max(w, h), imp.maxTextureSize);
            r.Lines.Add($"{file,-28} {w}x{h}, imported at most {imp.maxTextureSize}, {imp.textureType}, mipmaps {(imp.mipmapEnabled ? "on" : "off")}, {imp.textureCompression}");
            int max = (int)Gv.Number(rules, "max_size", 0);
            if (max > 0 && imported > max)
                r.Findings.Add(new Finding("texture_size", Finding.Warn, "art", $"{file} is {w}x{h} and imports at up to {imp.maxTextureSize}; the limit is {max} (set its Max Size to {max}, or make it smaller)").On(path));
            bool pot = Mathf.IsPowerOfTwo(w) && Mathf.IsPowerOfTwo(h);
            bool pixel = Gv.AnyGlob(path, Gv.Strings(rules, "pixel_art"));
            if (rules.TryGetValue("power_of_two", out var p2) && p2 is bool p2b && p2b && !pot && imp.npotScale == TextureImporterNPOTScale.None
                && imp.textureType != TextureImporterType.Sprite && imp.textureType != TextureImporterType.GUI)
                r.Findings.Add(new Finding("texture_npot", Finding.Warn, "art", $"{file} is {w}x{h}, not a power of two: it can't be compressed on many platforms and has no mipmaps on some").On(path));
            if (Gv.AnyGlob(path, Gv.Strings(rules, "mipmaps")) && !imp.mipmapEnabled)
                r.Findings.Add(new Finding("texture_mipmaps", Finding.Warn, "art", $"{file} has no mipmaps: it shimmers when seen from afar (tick Generate Mipmaps)").On(path));
            if (pixel)
            {
                var wrong = new List<string>();
                if (imp.filterMode != FilterMode.Point) wrong.Add($"filter {imp.filterMode} (Point keeps pixels sharp)");
                if (imp.mipmapEnabled) wrong.Add("mipmaps on");
                if (imp.textureCompression != TextureImporterCompression.Uncompressed) wrong.Add($"compression {imp.textureCompression} (smears pixels)");
                if (wrong.Count > 0)
                    r.Findings.Add(new Finding("texture_pixel_art", Finding.Fail, "art", $"{file} is pixel art but imports blurred: {string.Join(", ", wrong)}").On(path));
            }
            int grid = (int)Gv.Number(rules, "multiple_of", 0);
            if (pixel && grid > 0 && (w % grid != 0 || h % grid != 0))
                r.Findings.Add(new Finding("texture_grid", Finding.Warn, "art", $"{file} is {w}x{h}, not whole {grid} px tiles").On(path));
        }

        static void Credits(Dictionary<string, object> c, List<string> files, Result r)
        {
            string credits = c.TryGetValue("file", out var f) ? f as string : "CREDITS.md";
            string fileCol = c.TryGetValue("file_column", out var fc) ? fc as string : "File";
            string aiCol = c.TryGetValue("ai_column", out var ac) ? ac as string : "AI tool";
            string full = Path.Combine(Gv.Project, credits);
            var rows = File.Exists(full) ? Table(File.ReadAllText(full)) : new List<Dictionary<string, string>>();
            if (!File.Exists(full))
                r.Findings.Add(new Finding("credits_missing", Finding.Fail, "art", $"no credits file at {credits}: every asset needs a row saying who made it, the licence and the AI tool, if any"));
            var tools = new Dictionary<string, int>();
            foreach (string path in files)
            {
                string name = Path.GetFileName(path);
                var row = rows.FirstOrDefault(x => x.TryGetValue(fileCol, out var v) && (v.Trim('`', ' ') == name || v.Trim('`', ' ') == path));
                if (row == null)
                {
                    if (File.Exists(full)) r.Findings.Add(new Finding("credits_missing", Finding.Fail, "art", $"{name} has no row in {credits}").On(path));
                    continue;
                }
                string ai = row.TryGetValue(aiCol, out var a) ? a.Trim() : "";
                if (ai.Length == 0)
                    r.Findings.Add(new Finding("credits_ai_blank", Finding.Warn, "art", $"{name}'s {aiCol} column is empty in {credits} (write \"none\" if no AI tool was used)").On(path));
                else tools[ai] = tools.TryGetValue(ai, out var n) ? n + 1 : 1;
            }
            if (tools.Count > 0) r.Lines.Add("credits: " + string.Join(", ", tools.Select(t => $"{t.Key} {t.Value}")));
            r.Data["ai_tools"] = tools.ToDictionary(t => t.Key, t => (object)t.Value);
        }

        /// <summary>Rows of the first markdown table, keyed by its header cells.</summary>
        static List<Dictionary<string, string>> Table(string text)
        {
            var rows = new List<Dictionary<string, string>>();
            string[] head = null;
            foreach (string raw in text.Split('\n'))
            {
                string line = raw.Trim();
                if (!line.StartsWith("|"))
                {
                    if (head != null) break;
                    continue;
                }
                var cells = line.Trim('|').Split('|').Select(x => x.Trim()).ToArray();
                if (head == null) head = cells;
                else if (cells.All(x => x.Trim('-', ':').Length == 0)) continue;
                else rows.Add(Enumerable.Range(0, Mathf.Min(head.Length, cells.Length)).ToDictionary(i => head[i], i => cells[i]));
            }
            return rows;
        }
    }
}

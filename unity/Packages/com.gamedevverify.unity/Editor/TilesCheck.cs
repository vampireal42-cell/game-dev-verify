#if GV_TILEMAP
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Tilemaps;

namespace GameDevVerify
{
    /// <summary>
    /// gv-unity tiles [CONFIG]: does each Tile's collision match what it draws, as Godot's tiles check asks of a
    /// TileSet. Unity lists every Tile asset (in "tiles", default all of Assets) with its sprite's place in its
    /// picture and its collision (Grid: the whole cell; Sprite: the sprite's physics shape) in
    /// reports/gv/tiles_raw.json; gv-unity reads the pictures and grades each tile (core/tiles.py lists the codes).
    /// Config (verify/tiles.json): {"tiles": ["Assets/Tiles"], "alpha": 0.5, "area_slack": 0.25, "solid_share": 0.9,
    ///   "skip": ["Deco*"]}.
    /// </summary>
    public static class TilesCheck
    {
        public static Result Run(string[] args, Dictionary<string, object> config)
        {
            var r = new Result { Partial = true };
            var roots = Gv.Strings(config, "tiles");
            string[] folders = roots.Count > 0 ? roots.ToArray() : new[] { "Assets" };
            var missing = folders.Where(f => !AssetDatabase.IsValidFolder(f.TrimEnd('/'))).ToList();
            if (missing.Count > 0) { r.Error = "tiles folder not found: " + string.Join(", ", missing); return r; }
            var tiles = new List<object>();
            var findings = new List<object>();
            foreach (var guid in AssetDatabase.FindAssets("t:Tile", folders.Select(f => f.TrimEnd('/')).ToArray()))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                var tile = AssetDatabase.LoadAssetAtPath<Tile>(path);
                if (tile == null) continue;
                if (tile.sprite == null)
                {
                    if (tile.colliderType != Tile.ColliderType.None)
                        findings.Add(new Dictionary<string, object> { ["check"] = "tile_invisible", ["level"] = "fail", ["fixer"] = "art",
                            ["text"] = $"{tile.name} ({path}): collision on a tile with no sprite (an invisible wall)", ["node"] = path });
                    continue;
                }
                var entry = Describe(tile, path);
                if (entry != null) tiles.Add(entry);
            }
            Directory.CreateDirectory(Report.Folder(Gv.Project));
            File.WriteAllText(Path.Combine(Report.Folder(Gv.Project), "tiles_raw.json"),
                Json.Write(new Dictionary<string, object> { ["findings"] = findings, ["tiles"] = tiles }));
            r.Count = tiles.Count + findings.Count;
            r.Lines.Add($"listed {tiles.Count} tile(s); reading their pictures next");
            return r;
        }

        static Dictionary<string, object> Describe(Tile tile, string path)
        {
            var sprite = tile.sprite;
            string texPath = AssetDatabase.GetAssetPath(sprite.texture);
            if (string.IsNullOrEmpty(texPath)) return null;
            // The sprite's rect is in the imported texture; the picture on disk may be bigger (a max size on import).
            float sx = 1f, sy = 1f;
            if (AssetImporter.GetAtPath(texPath) is TextureImporter importer)
            {
                importer.GetSourceTextureWidthAndHeight(out int w0, out int h0);
                if (w0 > 0 && h0 > 0) { sx = w0 / (float)sprite.texture.width; sy = h0 / (float)sprite.texture.height; }
            }
            var rect = sprite.rect;
            int texH = Mathf.RoundToInt(sprite.texture.height * sy);
            float w = rect.width * sx, h = rect.height * sy;
            var shapes = new List<object>();
            if (tile.colliderType == Tile.ColliderType.Grid)
            {
                float hw = w / 2f, hh = h / 2f;
                shapes.Add(new List<object> { P(-hw, -hh), P(hw, -hh), P(hw, hh), P(-hw, hh) });
            }
            else if (tile.colliderType == Tile.ColliderType.Sprite)
            {
                float ppu = sprite.pixelsPerUnit;
                var pivot = sprite.pivot;  // pixels from the rect's bottom-left
                var pts = new List<Vector2>();
                for (int i = 0; i < sprite.GetPhysicsShapeCount(); i++)
                {
                    pts.Clear();
                    sprite.GetPhysicsShape(i, pts);
                    // Sprite units from the pivot -> pixels from the rect's centre, y down.
                    shapes.Add(pts.Select(p => (object)P((p.x * ppu + pivot.x - rect.width / 2f) * sx, -(p.y * ppu + pivot.y - rect.height / 2f) * sy)).ToList());
                }
            }
            return new Dictionary<string, object>
            {
                ["name"] = tile.name, ["path"] = path, ["texture"] = Path.GetFullPath(Path.Combine(Gv.Project, texPath)),
                ["rect"] = new List<object> { rect.x * sx, texH - (rect.y + rect.height) * sy, w, h },
                ["collider"] = tile.colliderType.ToString().ToLowerInvariant(), ["shapes"] = shapes,
            };
        }

        static List<object> P(float x, float y) => new List<object> { x, y };
    }
}
#endif

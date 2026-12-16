"""Writes examples/tileset/tiles.png and tileset.tres: six 16 px tiles, one right and the rest wrong in one
way each, for the TileSet check. Run: python tools_dev/gen_tileset_example.py"""
import os, struct, zlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "tileset")
T = 16
# per tile: which rows (0..15) are opaque
rows = [range(16), range(8), range(16), [], range(4), range(16)]
w, h = T * len(rows), T
px = [[(0, 0, 0, 0)] * w for _ in range(h)]
for i, opaque in enumerate(rows):
    for y in opaque:
        for x in range(T):
            px[y][i * T + x] = (110, 90 + i * 20, 70, 255)
raw = b"".join(b"\0" + b"".join(bytes(p) for p in row) for row in px)
def chunk(t, d):
    return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
with open(os.path.join(OUT, "tiles.png"), "wb") as fh:
    fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

full = "-8, -8, 8, -8, 8, 8, -8, 8"
tiles = [
    ("0:0", full, False),                     # solid, full collision: right
    ("1:0", full, False),                     # top half drawn, full collision: an invisible lower half
    ("2:0", None, False),                     # solid drawing, no collision
    ("3:0", full, False),                     # nothing drawn, full collision: an invisible wall
    ("4:0", "-8, -8, 8, -8, 8, -4, -8, -4", True),  # thin platform, one-way: right
    ("5:0", "-8, -8, 12, -8, 12, 8, -8, 8", False), # collision sticks 4 px out of the tile
]
lines = ['[gd_resource type="TileSet" format=3]', "", '[ext_resource type="Texture2D" path="res://examples/tileset/tiles.png" id="1"]', "",
         '[sub_resource type="TileSetAtlasSource" id="src"]', 'texture = ExtResource("1")']
for coords, poly, one_way in tiles:
    lines.append("%s/0 = 0" % coords)
    if poly:
        lines.append("%s/0/physics_layer_0/polygon_0/points = PackedVector2Array(%s)" % (coords, poly))
        if one_way:
            lines.append("%s/0/physics_layer_0/polygon_0/one_way = true" % coords)
lines += ["", "[resource]", "physics_layer_0/collision_layer = 1", 'sources/0 = SubResource("src")', ""]
with open(os.path.join(OUT, "tileset.tres"), "w", newline="\n") as fh:
    fh.write("\n".join(lines))
print("wrote examples/tileset/tiles.png and tileset.tres")

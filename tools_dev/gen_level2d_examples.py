"""Writes examples/level2d/platformer.tscn and topdown.tscn: neutral 2D levels built from rectangles,
right in some places and wrong in others, for the 2D level audit. Run: python tools_dev/gen_level2d_examples.py"""
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def scene(name, rects, markers):
    """rects: [(name, x0, y0, x1, y1)]; markers: [(name, x, y, rot_deg)]"""
    out = ["[gd_scene format=3]", ""]
    for i, (_, x0, y0, x1, y1) in enumerate(rects):
        out += ['[sub_resource type="RectangleShape2D" id="r%d"]' % i, "size = Vector2(%g, %g)" % (x1 - x0, y1 - y0), ""]
    out += ['[node name="%s" type="Node2D"]' % name, "", '[node name="Solid" type="Node2D" parent="."]', ""]
    for i, (n, x0, y0, x1, y1) in enumerate(rects):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        out += ['[node name="%s" type="StaticBody2D" parent="Solid"]' % n, "position = Vector2(%g, %g)" % (cx, cy), "",
                '[node name="Shape" type="CollisionShape2D" parent="Solid/%s"]' % n, 'shape = SubResource("r%d")' % i, "",
                '[node name="Look" type="ColorRect" parent="Solid/%s"]' % n, "offset_left = %g" % (-(x1 - x0) / 2), "offset_top = %g" % (-(y1 - y0) / 2),
                "offset_right = %g" % ((x1 - x0) / 2), "offset_bottom = %g" % ((y1 - y0) / 2), "color = Color(0.4, 0.45, 0.5, 1)", ""]
    out += ['[node name="Markers" type="Node2D" parent="."]', ""]
    for n, x, y, rot in markers:
        out += ['[node name="%s" type="Marker2D" parent="Markers"]' % n, "position = Vector2(%g, %g)" % (x, y)]
        if rot:
            out.append("rotation = %g" % (rot * 3.141592653589793 / 180))
        out.append("")
    with open(os.path.join(HERE, "examples", "level2d", name.lower() + ".tscn"), "w", newline="\n") as fh:
        fh.write("\n".join(out))


# Platformer (y down; floor top at 600). Jump: 72 px up, 160 px across.
scene("Platformer", [
    ("Ground", 0, 600, 400, 640),
    ("LedgeA", 480, 550, 640, 570),      # 80 px gap, 50 up: fine
    ("LedgeB", 720, 490, 880, 510),      # 80 px gap, 60 up: fine
    ("LedgeFar", 1150, 490, 1300, 510),  # 270 px from LedgeB: too far
    ("LowCeiling", 150, 560, 250, 580),  # 20 px above the floor
], [
    ("Spawn_Start", 60, 600, 0),
    ("Goal_Ledge", 800, 490, 0),
    ("Goal_Far", 1220, 490, 0),
    ("Goal_Buried", 350, 625, 0),
    ("Door_Tunnel", 200, 579, 0),
    ("Door_Open", 40, 579, 0),
])

# Top-down room 800x600 split by a wall at x 400 with a 40 px gap; a sealed vault; a 20 px slit.
walls = [
    ("North", 0, -20, 800, 0), ("South", 0, 600, 800, 620), ("West", -20, 0, 0, 600), ("East", 800, 0, 820, 600),
    ("SplitTop", 390, 0, 410, 300), ("SplitBottom", 390, 340, 410, 600),
    ("VaultN", 590, 90, 710, 100), ("VaultS", 590, 200, 710, 210), ("VaultW", 590, 100, 600, 200), ("VaultE", 700, 100, 710, 200),
    ("SlitTop", 190, 0, 210, 100), ("SlitBottom", 190, 120, 210, 200),
]
scene("Topdown", walls, [
    ("Spawn_A", 100, 400, 0),
    ("Goal_Room", 600, 500, 0),
    ("Goal_Vault", 650, 150, 0),
    ("Door_Mid", 400, 320, 0),
    ("Door_Slit", 200, 110, 0),
])
print("wrote examples/level2d/*.tscn")

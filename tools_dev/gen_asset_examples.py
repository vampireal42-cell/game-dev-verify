"""Writes tiny neutral glTF models and PNG textures for the asset audit example and tests.
Run: python tools_dev/gen_asset_examples.py"""
import base64, json, os, struct, zlib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "examples", "assets")


def box(sx, sy, sz, ox=0.0, oy=0.0, oz=0.0):
    """A box from (ox - sx/2, oy, oz - sz/2) to (ox + sx/2, oy + sy, oz + sz/2): base at oy."""
    x0, x1, y0, y1, z0, z1 = ox - sx / 2, ox + sx / 2, oy, oy + sy, oz - sz / 2, oz + sz / 2
    faces = [  # 4 corners each, outward
        [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
        [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)],
        [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)],
        [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
        [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)],
        [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
    ]
    verts, idx = [], []
    for f in faces:
        b = len(verts)
        verts += f
        idx += [b, b + 1, b + 2, b, b + 2, b + 3]
    return verts, idx


def gltf(name, nodes):
    """nodes: list of (node_name, verts, idx, scale)."""
    buf, views, accessors, meshes, gnodes = b"", [], [], [], []
    for i, (nname, verts, idx, scale) in enumerate(nodes):
        vb = b"".join(struct.pack("<3f", *v) for v in verts)
        ib = b"".join(struct.pack("<H", j) for j in idx)
        ib += b"\0" * ((4 - len(ib) % 4) % 4)
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(vb)})
        buf += vb
        views.append({"buffer": 0, "byteOffset": len(buf), "byteLength": len(idx) * 2})
        buf += ib
        mn = [min(v[k] for v in verts) for k in range(3)]
        mx = [max(v[k] for v in verts) for k in range(3)]
        accessors.append({"bufferView": len(views) - 2, "componentType": 5126, "count": len(verts), "type": "VEC3", "min": mn, "max": mx})
        accessors.append({"bufferView": len(views) - 1, "componentType": 5123, "count": len(idx), "type": "SCALAR"})
        meshes.append({"name": nname, "primitives": [{"attributes": {"POSITION": len(accessors) - 2}, "indices": len(accessors) - 1}]})
        node = {"name": nname, "mesh": i}
        if scale != (1, 1, 1):
            node["scale"] = list(scale)
        gnodes.append(node)
    doc = {"asset": {"version": "2.0", "generator": "game-dev-verify example"}, "scene": 0,
           "scenes": [{"nodes": list(range(len(gnodes)))}], "nodes": gnodes, "meshes": meshes,
           "accessors": accessors, "bufferViews": views,
           "buffers": [{"byteLength": len(buf), "uri": "data:application/octet-stream;base64," + base64.b64encode(buf).decode()}]}
    with open(os.path.join(OUT, "models", name + ".gltf"), "w", newline="\n") as fh:
        json.dump(doc, fh, indent=1)


def png(name, w, h, rgb):
    raw = b"".join(b"\0" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    with open(os.path.join(OUT, "textures", name + ".png"), "wb") as fh:
        fh.write(data)


v, i = box(1, 1, 1)
gc_v, gc_i = box(1, 1, 1)
gltf("crate", [("Crate", v, i, (1, 1, 1)), ("Crate-convcol", gc_v, gc_i, (1, 1, 1))])  # right: base pivot, convex collision
v, i = box(0.2, 0.2, 2.0, oz=0.0)
gltf("pole_lying", [("Pole", v, i, (1, 1, 1))])            # a tall pole exported lying down (Z-up)
v, i = box(100, 100, 100)
gltf("crate_huge", [("Crate", v, i, (1, 1, 1))])           # exported in centimetres
v, i = box(1, 1, 1, oy=-0.5)
gltf("crate_centred", [("Crate", v, i, (1, 1, 1)), ("Crate-col", *box(1, 1, 1, oy=-0.5), (1, 1, 1))])  # pivot in the middle, trimesh collision
v, i = box(1, 1, 1)
gltf("crate_mirrored", [("Crate", v, i, (-1, 1, 1))])      # negative scale
png("ground_256", 256, 256, (90, 110, 80))
png("sign_300x200", 300, 200, (200, 190, 150))
print("wrote examples/assets/models/*.gltf and textures/*.png")

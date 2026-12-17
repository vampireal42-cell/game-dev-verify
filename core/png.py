"""Minimal PNG read and write (8-bit greyscale, RGB, RGBA, palette; not interlaced), standard library only."""
import struct
import zlib


def read(path):
    """Returns (width, height, rows) with rows a list of bytearrays of RGBA pixels."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, palette, trns = 8, b"", None, None
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            w, h, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    if depth != 8 or interlace:
        raise ValueError("only 8-bit, non-interlaced PNGs")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour]
    raw = zlib.decompress(idat)
    stride = w * channels
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        ftype = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - channels] if x >= channels else 0
            b = prev[x]
            c = prev[x - channels] if x >= channels else 0
            if ftype == 1:
                line[x] = (line[x] + a) & 255
            elif ftype == 2:
                line[x] = (line[x] + b) & 255
            elif ftype == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif ftype == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        out = bytearray(w * 4)
        for x in range(w):
            px = line[x * channels:(x + 1) * channels]
            if colour == 6:
                out[x * 4:x * 4 + 4] = px
            elif colour == 2:
                out[x * 4:x * 4 + 4] = bytes(px) + b"\xff"
            elif colour == 0:
                out[x * 4:x * 4 + 4] = bytes([px[0]] * 3) + b"\xff"
            elif colour == 4:
                out[x * 4:x * 4 + 4] = bytes([px[0]] * 3) + bytes([px[1]])
            else:
                k = px[0]
                alpha = trns[k] if trns and k < len(trns) else 255
                out[x * 4:x * 4 + 4] = palette[k * 3:k * 3 + 3] + bytes([alpha])
        rows.append(out)
    return w, h, rows


def write(path, w, h, rows):
    """rows: RGBA bytearrays."""
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))

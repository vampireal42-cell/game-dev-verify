"""Loudness and peaks for any engine: the engine hands over each sound's samples, this measures them against
the categories in the config, the same way Godot's audio audit does. Standard library only.

loudness(): approximate integrated loudness in LUFS (ITU-R BS.1770: K-weighting, 400 ms blocks with 75%
overlap, absolute gate -70 LUFS, relative gate -10 LU).

    python core/audio.py PROJECT CONFIG
reads PROJECT/reports/gv/audio/engine.json, written by the engine's side of the audio check:
    {"count", "findings", "lines", "looked_at", "sounds": [{"path", "samples" (a float32 little-endian file,
     channels interleaved), "rate", "channels", "seconds"}]}
adds loudness and peak findings per category and writes the audio report.
Config: "categories": {"ui": {"match": ["*click*"], "lufs": [-26, -16], "peak_db": -1.0}}, first match wins."""
import array
import fnmatch
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import report  # noqa: E402


def _shelf(rate):
    a = 10 ** (4.0 / 40.0)
    w0 = 2 * math.pi * 1500.0 / rate
    alpha = math.sin(w0) / (2 * (1 / math.sqrt(2)))
    c = math.cos(w0)
    sa = 2 * math.sqrt(a) * alpha
    a0 = (a + 1) - (a - 1) * c + sa
    return (a * ((a + 1) + (a - 1) * c + sa) / a0, -2 * a * ((a - 1) + (a + 1) * c) / a0,
            a * ((a + 1) + (a - 1) * c - sa) / a0, 2 * ((a - 1) - (a + 1) * c) / a0, ((a + 1) - (a - 1) * c - sa) / a0)


def _highpass(rate):
    w0 = 2 * math.pi * 38.0 / rate
    alpha = math.sin(w0) / (2 * 0.5)
    c = math.cos(w0)
    a0 = 1 + alpha
    return ((1 + c) / 2 / a0, -(1 + c) / a0, (1 + c) / 2 / a0, -2 * c / a0, (1 - alpha) / a0)


def _biquad(x, k):
    b0, b1, b2, a1, a2 = k
    x1 = x2 = y1 = y2 = 0.0
    out = [0.0] * len(x)
    for i, x0 in enumerate(x):
        y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        out[i] = y0
        x2, x1, y2, y1 = x1, x0, y1, y0
    return out


def loudness(channels, rate):
    """channels: a list of sample sequences (floats, -1..1). Returns LUFS (-70 for silence)."""
    shelf, hp = _shelf(rate), _highpass(rate)
    weighted = [_biquad(_biquad(ch, shelf), hp) for ch in channels]
    n = len(weighted[0])
    block, step = int(0.4 * rate), int(0.1 * rate)
    starts = [0] if n < block else range(0, n - block + 1, step)
    size = min(n, block)
    powers = [sum(sum(v * v for v in ch[s:s + size]) / max(size, 1) for ch in weighted) for s in starts]

    def lufs(p):
        return -0.691 + 10 * math.log10(p)

    above = [p for p in powers if p > 0 and lufs(p) > -70]
    if not above:
        return -70.0
    rel = lufs(sum(above) / len(above)) - 10
    gated = [p for p in above if lufs(p) > rel] or above
    return lufs(sum(gated) / len(gated))


def peak_db(channels):
    peak = max((abs(v) for ch in channels for v in ch), default=0.0)
    return (20 * math.log10(peak) if peak > 0 else -math.inf), peak


def category_for(path, categories):
    for name, cat in categories.items():
        if any(fnmatch.fnmatch(path.lower(), p.lower()) or fnmatch.fnmatch(os.path.basename(path).lower(), p.lower())
               for p in cat.get("match", [])):
            return dict(cat, name=name)
    return {"name": "-"}


def measure(sound, categories):
    """Lines and findings for one sound: {"path", "channels" (lists of floats), "rate", "seconds"}."""
    chans = sound["channels"]
    if len(chans) == 2 and chans[0] == chans[1]:
        chans = chans[:1]  # a mono sound stored as two equal channels counts once
    name = os.path.basename(sound["path"])
    lufs = loudness(chans, sound["rate"])
    pdb, peak = peak_db(chans)
    cat = category_for(sound["path"], categories)
    line = "%-30s %-8s %6.1f LUFS  peak %6.1f dBFS  %.2f s" % (name, cat["name"], lufs, pdb, sound["seconds"])
    found = []
    if "lufs" in cat:
        lo, hi = cat["lufs"]
        if lufs < lo or lufs > hi:
            found.append(report.finding("loudness", "warn", "sound", "%s is %.1f LUFS; %s sounds should be %s to %s (%s)"
                                        % (name, lufs, cat["name"], lo, hi, "too loud" if lufs > hi else "too quiet"), sound["path"]))
    limit = float(cat.get("peak_db", -0.1))
    if pdb > limit:
        found.append(report.finding("peak", "fail" if peak >= 0.999 else "warn", "sound", "%s peaks at %.1f dBFS%s (limit %s)"
                                    % (name, pdb, ": it clips" if peak >= 0.999 else "", limit), sound["path"]))
    return line, found


def read_wav(path, max_seconds=30.0):
    """(channels as lists of floats, rate) of a PCM WAV (8, 16, 24 or 32 bit), at most max_seconds of it."""
    import wave
    with wave.open(path, "rb") as w:
        n, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = min(w.getnframes(), int(rate * max_seconds))
        raw = w.readframes(frames)
    if width == 1:
        data = [(b - 128) / 128.0 for b in raw]
    elif width == 2:
        data = [v / 32768.0 for v in array.array("h", raw)]
    elif width == 3:
        data = [int.from_bytes(raw[i:i + 3], "little", signed=True) / 8388608.0 for i in range(0, len(raw), 3)]
    else:
        data = [v / 2147483648.0 for v in array.array("i", raw)]
    return [data[i::n] for i in range(n)], rate


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    project, config_path = argv[0], argv[1]
    path = config_path if os.path.isabs(config_path) else os.path.join(project, config_path)
    config = json.load(open(path, encoding="utf-8"))
    folder = os.path.join(project, "reports", "gv", "audio")
    engine = json.load(open(os.path.join(folder, "engine.json"), encoding="utf-8"))
    res = {"count": engine["count"], "findings": list(engine["findings"]), "lines": list(engine["lines"]),
           "looked_at": engine["looked_at"], "data": {"sounds": {}}}
    categories = config.get("categories", {})
    for s in engine.get("sounds", []):
        data = array.array("f")
        with open(os.path.join(folder, s["samples"]), "rb") as fh:
            data.frombytes(fh.read())
        if sys.byteorder == "big":
            data.byteswap()
        n = s["channels"]
        sound = {"path": s["path"], "rate": s["rate"], "seconds": s["seconds"], "channels": [data[i::n].tolist() for i in range(n)]}
        line, found = measure(sound, categories)
        res["lines"].append(line)
        res["findings"] += found
        res["count"] += 1
    return report.finish("audio", res, config, os.path.join(project, "reports", "gv", "audio.md"))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

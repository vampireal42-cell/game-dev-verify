"""core/audio.py: loudness and peaks, for every engine's audio check."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "core"))
import audio  # noqa: E402

RATE = 48000


def sine(freq, amp, seconds=1.0):
    return [amp * math.sin(2 * math.pi * freq * i / RATE) for i in range(int(RATE * seconds))]


class Audio(unittest.TestCase):
    def test_full_scale_1k_sine_is_about_minus_3_lufs(self):
        # BS.1770: a 0 dBFS 997 Hz sine in one channel reads -3.01 LUFS.
        self.assertAlmostEqual(audio.loudness([sine(997, 1.0)], RATE), -3.01, delta=0.1)

    def test_20_db_quieter_is_20_lu_lower(self):
        self.assertAlmostEqual(audio.loudness([sine(997, 0.1)], RATE), -23.01, delta=0.1)

    def test_silence(self):
        self.assertEqual(audio.loudness([[0.0] * RATE], RATE), -70.0)

    def test_peak(self):
        db, peak = audio.peak_db([sine(440, 0.5)])
        self.assertAlmostEqual(db, -6.02, delta=0.05)
        self.assertAlmostEqual(peak, 0.5, delta=0.001)

    def test_read_wav(self):
        import struct
        import tempfile
        import wave
        path = os.path.join(tempfile.mkdtemp(), "s.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(b"".join(struct.pack("<hh", int(16384 * math.sin(i / 10)), 0) for i in range(4800)))
        chans, rate = audio.read_wav(path)
        self.assertEqual((len(chans), rate, len(chans[0])), (2, RATE, 4800))
        self.assertAlmostEqual(max(chans[0]), 0.5, delta=0.01)
        self.assertEqual(max(chans[1]), 0.0)

    def test_categories_and_findings(self):
        cats = {"ui": {"match": ["*click*"], "lufs": [-26, -16], "peak_db": -1.0}, "sfx": {"match": ["*"], "lufs": [-30, -12]}}
        self.assertEqual(audio.category_for("Assets/Audio/click.wav", cats)["name"], "ui")
        self.assertEqual(audio.category_for("Assets/Audio/door.wav", cats)["name"], "sfx")
        _, found = audio.measure({"path": "Assets/click.wav", "rate": RATE, "seconds": 1.0, "channels": [sine(997, 1.0)]}, cats)
        self.assertEqual(sorted(f["check"] for f in found), ["loudness", "peak"])
        self.assertEqual([f["level"] for f in found if f["check"] == "peak"], ["fail"])


if __name__ == "__main__":
    unittest.main()

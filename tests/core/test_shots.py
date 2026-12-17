"""core/shots.py: the comparison every engine's shots check uses."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "core"))
import shots  # noqa: E402


def image(w, h, paint=None):
    rows = [bytearray(b"\x20\x20\x20\xff" * w) for _ in range(h)]
    for (x, y), c in (paint or {}).items():
        rows[y][x * 4:x * 4 + 4] = bytes(c)
    return w, h, rows


def square(x0, y0, size=4):
    return {(x, y): (240, 240, 240, 255) for x in range(x0, x0 + size) for y in range(y0, y0 + size)}


class Shots(unittest.TestCase):
    def test_same_picture_is_unchanged(self):
        r = shots.compare(image(20, 20, square(5, 5)), image(20, 20, square(5, 5)))
        self.assertEqual(r["pixels"], 0)
        self.assertIsNone(r["box"])

    def test_a_one_pixel_shift_is_forgiven(self):
        r = shots.compare(image(20, 20, square(5, 5)), image(20, 20, square(6, 5)))
        self.assertEqual(r["pixels"], 0)

    def test_without_shift_it_counts(self):
        r = shots.compare(image(20, 20, square(5, 5)), image(20, 20, square(6, 5)), shift=0)
        self.assertGreater(r["pixels"], 0)

    def test_a_new_thing_is_a_change_with_its_box(self):
        r = shots.compare(image(20, 20), image(20, 20, square(10, 12)))
        self.assertEqual(r["pixels"], 16)
        self.assertEqual(r["box"], (10, 12, 4, 4))
        self.assertAlmostEqual(r["changed"], 16 / 400.0)

    def test_small_noise_is_within_tolerance(self):
        r = shots.compare(image(10, 10), image(10, 10, {(3, 3): (40, 40, 40, 255)}))
        self.assertEqual(r["pixels"], 0)

    def test_ignored_rectangles(self):
        r = shots.compare(image(20, 20), image(20, 20, square(10, 12)), ignore=[(8, 10, 8, 8)])
        self.assertEqual(r["pixels"], 0)

    def test_size_change(self):
        self.assertTrue(shots.compare(image(10, 10), image(12, 10))["size_changed"])

    def test_side_by_side(self):
        w, h, rows = shots.side_by_side([image(10, 6), image(10, 8)])
        self.assertEqual((w, h, len(rows)), (28, 8, 8))


if __name__ == "__main__":
    unittest.main()

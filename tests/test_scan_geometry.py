import unittest
from math import sqrt

from stm_calibration.core.scan_geometry import ScanPlane


class ScanPlaneTests(unittest.TestCase):
    def test_unequal_axis_scaling_preserves_scan_rotation(self):
        # A 2 by 4 scan scaled by (3, 1/2) before the 45-degree clockwise rotation.
        plane = ScanPlane.from_angle(6, 2, 45)
        x, y = plane.physical_point(1, 0)
        self.assertAlmostEqual(x, 4 / sqrt(2))
        self.assertAlmostEqual(y, -2 / sqrt(2))

    def test_quarter_turn_keeps_tile_and_hover_pixel_aligned(self):
        plane = ScanPlane.from_angle(2, 3, 90)
        pixels = [bytes((i, 0, 0)) for i in range(6)]
        rgb = b"".join(pixels)
        blank = bytes(3)

        left = plane.tile_ppm(rgb, 2, 3, (0, 0, 2, 2), blank)
        right = plane.tile_ppm(rgb, 2, 3, (2, 0, 3, 2), blank)
        self.assertEqual(left, b"P6\n2 2\n255\n" + b"".join(pixels[i] for i in (4, 2, 5, 3)))
        self.assertEqual(right, b"P6\n1 2\n255\n" + pixels[0] + pixels[1])
        self.assertEqual(plane.source_pixel(0, 0, 2, 3), (0, 2))
        self.assertEqual(plane.source_pixel(2, 1, 2, 3), (1, 0))

    def test_corner_outside_rotated_scan_has_no_pixel(self):
        plane = ScanPlane.from_angle(8, 8, 45)
        self.assertIsNone(plane.source_pixel(0, 0, 8, 8))

    def test_drag_delta_follows_rotated_raster_with_unequal_pixel_pitch(self):
        plane = ScanPlane.from_angle(120, 40, 35)
        dx, dy = plane.rotate(18, -10)
        columns, rows = plane.source_delta(dx, dy, 20, 20)
        self.assertAlmostEqual(columns, 3)
        self.assertAlmostEqual(rows, -5)


if __name__ == "__main__":
    unittest.main()

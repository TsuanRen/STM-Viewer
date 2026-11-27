from math import isinf, isnan
import unittest

from stm_calibration.core.scan_render import process_values


class SurfaceProcessingTests(unittest.TestCase):
    def test_plane_fit_preserves_detail_on_a_sloped_scan(self):
        detail = (1, -2, 1)
        samples = [1e-9 * (8 + 3 * x - 5 * y + detail[x])
                   for y in range(4) for x in range(3)]
        result = process_values(samples, 3, "Plane fit")
        for value, expected in zip(result, detail * 4):
            self.assertAlmostEqual(value / 1e-9, expected)

    def test_paraboloid_fit_removes_full_quadratic_including_xy(self):
        detail = (1, -4, 6, -4, 1)
        samples = [18 - 2 * x + 5 * y + 3 * x * x - 4 * x * y + 2 * y * y + detail[x]
                   for y in range(4) for x in range(5)]
        result = process_values(samples, 5, "Paraboloid fit")
        for value, expected in zip(result, detail * 4):
            self.assertAlmostEqual(value, expected)

    def test_surface_fits_ignore_missing_pixels_and_keep_gaps(self):
        for mode in ("Plane fit", "Paraboloid fit"):
            with self.subTest(mode=mode):
                samples = [7 + 2 * x - 3 * y for y in range(4) for x in range(4)]
                samples[0] = float("nan")
                samples[6] = float("inf")
                result = process_values(samples, 4, mode)
                self.assertTrue(isnan(result[0]))
                self.assertTrue(isinf(result[6]))
                for index, value in enumerate(result):
                    if index not in (0, 6):
                        self.assertAlmostEqual(value, 0)

    def test_paraboloid_fit_uses_available_axis_on_single_row_scan(self):
        samples = [2 * x * x - 3 * x + 4 for x in range(5)]
        for value in process_values(samples, 5, "Paraboloid fit"):
            self.assertAlmostEqual(value, 0)


if __name__ == "__main__":
    unittest.main()

import unittest
from math import hypot, isnan

from stm_calibration.ui.cross_section import line_length, mean_peak_spacing, sample_line


class CrossSectionTests(unittest.TestCase):
    def test_length_uses_different_calibrated_pitches_for_each_axis(self):
        self.assertAlmostEqual(line_length((1, 0), (4, 2), (2e-9, 5e-9)), hypot(6, 10) * 1e-9, places=20)

    def test_bilinear_profile_follows_the_line_between_pixel_centers(self):
        # f(x, y) = x + 2y + xy on a 3-by-2 raster.
        forward = sample_line([0, 1, 2, 2, 4, 6], 3, (0, 0), (2, 1))
        reverse = sample_line([0, 1, 2, 2, 4, 6], 3, (2, 1), (0, 0))
        self.assertEqual(len(forward), 4)
        for index, (actual, reverse_value) in enumerate(zip(forward, reversed(reverse))):
            t = index / 3
            self.assertAlmostEqual(actual, 4 * t + 2 * t ** 2)
            self.assertAlmostEqual(actual, reverse_value)

    def test_missing_values_create_gaps_and_spare_unaffected_pixels(self):
        missing = float("nan")
        horizontal = sample_line([1, 3, missing, missing], 2, (0, 0), (1, 0))
        self.assertEqual(horizontal, (1, 3))
        diagonal = sample_line([1, 3, missing, 4], 2, (0, 0), (1, 1))
        self.assertEqual((diagonal[0], diagonal[-1]), (1, 4))
        self.assertTrue(isnan(diagonal[1]))

    def test_mean_peak_spacing_uses_spatial_order_and_distinct_positions(self):
        self.assertAlmostEqual(mean_peak_spacing([11, 1, 7, 4, 7]), 10 / 3)
        self.assertEqual(mean_peak_spacing([6, 1]), 5)
        self.assertIsNone(mean_peak_spacing([1, 1]))


if __name__ == "__main__":
    unittest.main()

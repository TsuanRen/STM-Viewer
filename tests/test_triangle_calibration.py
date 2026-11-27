import unittest
from math import sqrt

from stm_calibration.core.triangle_calibration import fit_triangle


class TriangleCalibrationTests(unittest.TestCase):
    def test_slanted_edges_recover_unequal_factors(self):
        # Corrected vectors are (4, 1.5) and (-2, 6), with dot product 1.
        result = fit_triangle((2, .5), (-1, 2), sqrt(18.25), sqrt(40), 87.87890360333854)
        self.assertAlmostEqual(result.x_scale, 2)
        self.assertAlmostEqual(result.y_scale, 3)

    def test_angle_resolves_factors_when_lengths_alone_are_insufficient(self):
        # The two vectors have equal absolute components but opposite X signs.
        # Scaling them by (2, 1) gives length sqrt(5) and cosine -3/5.
        result = fit_triangle((1, 1), (-1, 1), sqrt(5), sqrt(5), 126.86989764584402)
        self.assertAlmostEqual(result.x_scale, 2)
        self.assertAlmostEqual(result.y_scale, 1)
        self.assertAlmostEqual(result.first_error, 0)
        self.assertAlmostEqual(result.second_error, 0)
        self.assertAlmostEqual(result.angle_error, 0)

    def test_inconsistent_but_usable_measurement_reports_residual(self):
        result = fit_triangle((1, 0), (0, 1), 2, 3, 85)
        self.assertEqual((result.x_scale, result.y_scale), (2, 3))
        self.assertAlmostEqual(result.angle_error, 5)

    def test_nearly_collinear_selection_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "collinear"):
            fit_triangle((1, 0), (1, 0.0001), 1, 1, 60)

    def test_reference_and_scale_must_be_physical(self):
        for inputs in ((0, 1, 90), (1, float("nan"), 90), (1, 1, 180)):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                fit_triangle((1, 0), (0, 1), *inputs)
        with self.assertRaisesRegex(ValueError, "positive"):
            fit_triangle((2, 1), (2, -1), 1, 10, 20)


if __name__ == "__main__":
    unittest.main()

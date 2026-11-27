import math
import unittest

from stm_calibration.core.scan_fft import FrequencyMask, ScanFFT
from stm_calibration.core.scan_render import display_spectrum_ppm, ppm, spectrum_source_pixel


class ScanFFTTests(unittest.TestCase):
    def test_downsampled_spectrum_shows_and_reads_the_strongest_bin(self):
        values = [-100, -100, -10, -100, -100, -8, 0, -100]
        colors = b"".join(bytes([index] * 3) for index in range(len(values)))
        bounds = (1, 0, 2, 1)
        image = display_spectrum_ppm(values, colors, 4, 2, 2, 1, bounds)
        self.assertEqual(image, ppm(1, 1, bytes([6] * 3)))
        self.assertEqual(spectrum_source_pixel(values, 4, 2, 2, 1, 1, 0), (2, 1))

    def test_rectangular_odd_scan_removes_both_peaks_and_keeps_dc(self):
        width, height = 5, 3
        samples = [4 + 2 * math.cos(math.tau * x / width + math.tau * y / height)
                   for y in range(height) for x in range(width)]
        fft = ScanFFT(samples, width, height)
        # The positive peak is at (3, 2) in the shifted raster.
        fft.set_masks((FrequencyMask("rectangle", 0.6, 2 / 3, 0.8, 1.0),))
        spectrum = fft.display_values()
        self.assertEqual(spectrum[2 * width + 3], -120)
        self.assertEqual(spectrum[1], -120)
        self.assertAlmostEqual(spectrum[width + 2], 0)
        for value in fft.reconstruct():
            self.assertAlmostEqual(value, 4)

    def test_nyquist_bin_is_its_own_partner_on_even_axis(self):
        samples = [3 + 2 * (-1) ** x for y in range(2) for x in range(4)]
        fft = ScanFFT(samples, 4, 2)
        fft.set_masks((FrequencyMask("ellipse", 0, 0.5, 0.25, 1),))
        for value in fft.reconstruct():
            self.assertAlmostEqual(value, 3)

    def test_ellipse_keeps_frequency_at_bounding_box_corner(self):
        samples = [4 + math.cos(math.tau * (x + y) / 7) for y in range(7) for x in range(7)]
        fft = ScanFFT(samples, 7, 7)
        fft.set_masks((FrequencyMask("ellipse", 4.5 / 7, 4.5 / 7, 1, 1),))
        for got, expected in zip(fft.reconstruct(), samples):
            self.assertAlmostEqual(got, expected)

    def test_editing_or_disabling_masks_recovers_original_coefficients(self):
        samples = [3, 1, 3, 1]
        fft = ScanFFT(samples, 4, 1)
        original = fft.display_values()
        fft.set_masks((FrequencyMask("rectangle", 0, 0, 0.25, 1),))
        self.assertNotEqual(fft.display_values(), original)
        fft.set_masks(())
        self.assertEqual(fft.display_values(), original)
        self.assertIs(fft.reconstruct(), samples)

    def test_missing_pixels_are_restored_after_filtering(self):
        samples = [1, float("nan"), 3]
        fft = ScanFFT(samples, 3, 1)
        fft.set_masks((FrequencyMask("rectangle", 0, 0, 1 / 3, 1),))
        filtered = fft.reconstruct()
        self.assertTrue(math.isnan(filtered[1]))
        self.assertAlmostEqual(filtered[0], 2)
        self.assertAlmostEqual(filtered[2], 2)


if __name__ == "__main__":
    unittest.main()

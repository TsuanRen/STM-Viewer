import tkinter as tk
import unittest

from stm_calibration.ui.fft_panel import FFTPanel


class FFTPanelTests(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.view_changes = []
        self.panel = FFTPanel(root, tk.Canvas(root), lambda: self.view_changes.append(self.panel.active.get()),
                              lambda: None)
        self.panel.set_context(("Z", "Forward"), available=True)
        self.panel.fft_button.invoke()
        self.panel.sync()

    def test_view_switch_changes_only_when_selecting_the_other_position(self):
        self.assertTrue(self.panel.fft_button.instate(("selected",)))
        self.panel.fft_button.invoke()
        self.panel.scan_button.invoke()
        self.panel.scan_button.invoke()
        self.assertTrue(self.panel.scan_button.instate(("selected",)))
        self.assertFalse(self.panel.fft_button.instate(("selected",)))
        self.assertEqual(self.view_changes, [True, False])

    def _draw_rectangle(self, start, end):
        self.panel.shapes.winfo_children()[1].invoke()
        self.assertTrue(self.panel.begin_drag(*start))
        self.assertTrue(self.panel.finish_drag(*end))

    def test_dragging_small_mask_center_moves_without_resizing(self):
        self.panel.draw((0, 0, 100, 100))
        self._draw_rectangle((46, 46), (54, 54))
        self.assertTrue(self.panel.begin_drag(50, 50))
        self.assertTrue(self.panel.finish_drag(65, 72))
        mask, = self.panel.applied_masks
        for got, expected in zip(mask.bounds, (.61, .68, .69, .76)):
            self.assertAlmostEqual(got, expected)

    def test_small_mask_corner_still_resizes(self):
        self.panel.draw((0, 0, 100, 100))
        self._draw_rectangle((46, 46), (54, 54))
        self.assertTrue(self.panel.begin_drag(54, 54))
        self.assertTrue(self.panel.finish_drag(70, 78))
        mask, = self.panel.applied_masks
        for got, expected in zip(mask.bounds, (.46, .46, .70, .78)):
            self.assertAlmostEqual(got, expected)

    def test_mask_remains_movable_after_zooming_out(self):
        self.panel.draw((0, 0, 100, 100))
        self._draw_rectangle((45, 45), (55, 55))
        self.panel.draw((0, 0, 20, 20))
        self.assertTrue(self.panel.begin_drag(10, 10))
        self.assertTrue(self.panel.finish_drag(12, 12))
        mask, = self.panel.applied_masks
        for got, expected in zip(mask.bounds, (.55, .55, .65, .65)):
            self.assertAlmostEqual(got, expected)

    def test_mask_can_span_a_one_pixel_tall_frequency_display(self):
        self.panel.draw((0, 0, 100, 1))
        self._draw_rectangle((46, 0), (54, 1))
        mask, = self.panel.applied_masks
        self.assertEqual(mask.bounds, (.46, 0, .54, 1))


if __name__ == "__main__":
    unittest.main()

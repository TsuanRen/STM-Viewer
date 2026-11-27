import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from stm_calibration.ui.viewer import ScanViewer


class ScanViewerTests(unittest.TestCase):
    def test_selecting_first_folder_loads_example_scan(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()

        viewer = ScanViewer(root)
        example_dir = Path(__file__).resolve().parents[1] / "examples"
        with patch("stm_calibration.ui.viewer.filedialog.askdirectory", return_value=str(example_dir)):
            viewer._choose_folder()

        self.assertEqual(viewer.directory, example_dir)
        self.assertIsNotNone(viewer.scan)
        self.assertEqual(viewer.scan.path, example_dir / "STM_WTip_WSe2-SL445_038.sxm")
        self.assertIsNotNone(viewer.rgb)

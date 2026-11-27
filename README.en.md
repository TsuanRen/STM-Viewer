# STM Viewer

[简体中文](README.md) | **English** | [日本語](README.ja.md)

STM Viewer is a Windows desktop tool for analyzing Nanonis `.sxm` scans. Calibrate the scan scale, measure line profiles, and use a 2D FFT to inspect and filter periodic stripes in the same application.

- **Calibration** — Enter known X/Y/Z piezo calibration coefficients or pick a reference triangle on the scan. Review the fit errors before applying the suggested X/Y coefficients.
- **Measurement** — Draw a line on the scan to read its length and see the profile along it. Mark peaks on the profile to calculate their mean spacing.
- **FFT and filtering** — Switch between the scan and its 2D spectrum. Draw masks over unwanted frequencies, then switch back to compare the filtered and unfiltered scans.

## Quick start

1. Install Python 3.14 with Tcl/Tk. Open PowerShell in the project root and run the following commands. Running from source requires only the Python standard library and Tkinter.

   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\python.exe -m stm_calibration
   ```

2. Under `Scan files` on the left, click `Open folder…` and select a folder containing `.sxm` files. The app opens the first scan in the list. To try the tungsten diselenide example, select `examples`. [Sample data and license](examples/)
3. In `Display settings` on the right, select the `Channel`, `Direction`, and `Processing` options. Scroll to zoom, drag to pan, or click `Fit` to fit the scan to the window.

Once the virtual environment is set up, you can also double-click `launch_gui.cmd` or run `.\.venv\Scripts\python.exe .\stm_gui.py`.

## Calibration

**If you know the piezo coefficients**, open `Calibration → Manual`, enter the X, Y, and Z coefficients you want to adjust in nm/V, and click `Apply`. X and Y adjust the lateral scan scale. Z scales the height channel only. Click `Restore original` to restore the coefficients from the file.

**If you know the reference geometry**, fit the X/Y coefficients from a triangle.

1. In the scan view, open `Calibration → Triangle`, click `Pick points`, and select A, B, and C in that order. B is the vertex where the two reference sides meet.
2. Enter the reference lengths in `BA length (nm)` and `BC length (nm)`, and enter the included angle at B in `Angle (°)`.
3. Click `Preview` to see the suggested X/Y coefficients and the fit errors for both lengths and the angle. Click `Apply X/Y` to use the result.

Triangle calibration uses the file's original scale and requires the scan dimensions, scan angle, and original X/Y coefficients. The adjustment applies to the current scan in the viewer. The original `.sxm` file stays intact.

## Measurement

1. In `Analyze`, select `Scan` and click `Open Cross Section Module`.
2. Hold the left mouse button and drag from the start point to the end point on the scan. The sidebar shows the `Line length`, and the `Cross Section` window opens with the current channel's profile along the line.
3. Drag the line to move it or drag either endpoint to change its length and direction. Click `Delete crossline` to remove it.
4. To measure mean peak spacing, click `Mark peaks` in the profile window and mark at least two peaks on the trace. Press Enter or double-click to finish marking, then click `Calculate mean spacing` to get the average distance between adjacent marked peaks.

Line length and peak spacing use the calibrated scan scale. If physical scan dimensions are unavailable, distances are displayed in pixels.

## 2D FFT and frequency-domain filtering

1. In `Analyze`, select `FFT`. The spectrum uses the current channel, scan direction, and `Processing` setting. Amplitude is shown in dB relative to the spectrum peak. Enable `Coordinates` and hover over the spectrum to read the frequency coordinates.
2. Enable `MASK`, then select `Ellipse` or `Rectangle` and drag on the spectrum to draw a mask. Drag inside a mask to move it, or drag a corner of the selected mask to resize it. The app masks both the selected frequencies and their conjugate counterparts.
3. Switch back to `Scan` to see the inverse-transformed image. Toggle `MASK` off and on to compare the scan with and without FFT filtering. Use `Undo` to reverse the last mask edit, or `Clear masks` to remove all masks for the current channel and scan direction.

## Browsing, processing, and export

- **Scan files and metadata** — Filter the file list by name or wildcard and click `Refresh` to reload it. Double-click a row in `Scan metadata` to see the full value.
- **Background correction** — `Raw` skips background correction. `Line mean` subtracts each row's mean, and `Line fit` subtracts a fitted line from each row. The default `Plane fit` removes overall tilt, and `Paraboloid fit` removes a quadratic background.
- **Display settings** — Change the palette, show the scale bar and coordinates, or use `Align to lab coordinates` to orient the scan in the lab coordinate system. Use `Auto range` to set the color limits automatically, enter `Lower` and `Upper` limits manually, or drag the histogram sliders.
- **PNG export** — Click `Export PNG…` to save the current scan or FFT spectrum at the original pixel dimensions, using the current palette and color limits.

## Installation and development

To install the app into the virtual environment and launch it from other directories, run the following commands from the project root.

```powershell
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\stm-calibration.exe
```

| Path | Contents |
| --- | --- |
| [stm_calibration/core/](stm_calibration/core/) | SXM parsing, scan processing, FFT, coordinate transforms, and triangle calibration |
| [stm_calibration/ui/](stm_calibration/ui/) | Tkinter main window and analysis panels |
| [stm_calibration/assets/](stm_calibration/assets/) | Window icon bundled with the app |
| [tests/](tests/) | Unit tests |
| [pyproject.toml](pyproject.toml) | Python packaging configuration and installed launcher |

Run the tests from the project root.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

## License

The project code is licensed under the [MIT License](LICENSE). The example scan data is licensed under CC BY 4.0. See the [example data notes](examples/README.md) for the source and attribution.

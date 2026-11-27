"""Controls and selection state for fitting a reference triangle."""

import tkinter as tk
from math import isfinite
from tkinter import ttk

from ..core.triangle_calibration import fit_triangle
from .ui_theme import MONO


POINT_LABELS = ("A", "B", "C")


class TrianglePanel(ttk.Frame):
    def __init__(self, parent, on_selection_changed, apply_scales):
        super().__init__(parent, padding=4)
        self.on_selection_changed = on_selection_changed
        self.apply_scales = apply_scales
        self.scan = self.original_xy = self.result = None
        self.points: list[tuple[int, int]] = []
        self.picking = False
        self.reference = [tk.StringVar(self) for _ in range(3)]
        self.status = tk.StringVar(self)
        self.summary = tk.StringVar(self)

        self.columnconfigure((0, 1), weight=1, uniform="triangle")
        self.pick_button = ttk.Button(self, text="Pick points", style="Compact.TButton", command=self._toggle_picking)
        self.pick_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.clear_button = ttk.Button(self, text="Clear points", style="Compact.TButton", command=self.clear)
        self.clear_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        ttk.Label(self, textvariable=self.status, style="Small.TLabel", wraplength=248).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(6, 4))

        self.reference_entries = []
        labels = ("BA length (nm)", "BC length (nm)", "Angle (°)")
        for row, (label, variable) in enumerate(zip(labels, self.reference), start=2):
            ttk.Label(self, text=label, style="Field.TLabel").grid(
                row=row, column=0, sticky="w", pady=2, padx=(0, 5))
            entry = ttk.Entry(self, textvariable=variable, width=9, style="Compact.TEntry", font=(MONO, 10))
            entry.grid(row=row, column=1, sticky="ew", pady=2)
            entry.bind("<Return>", self.preview)
            self.reference_entries.append(entry)

        self.preview_button = ttk.Button(self, text="Preview", style="Compact.TButton", command=self.preview)
        self.preview_button.grid(row=5, column=0, sticky="ew", padx=(0, 4), pady=(5, 0))
        self.apply_button = ttk.Button(self, text="Apply X/Y", style="Compact.Accent.TButton", command=self._apply)
        self.apply_button.grid(row=5, column=1, sticky="ew", padx=(4, 0), pady=(5, 0))
        ttk.Label(self, textvariable=self.summary, style="Small.TLabel", font=(MONO, 9), wraplength=248).grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(5, 0))
        for variable in self.reference:
            variable.trace_add("write", self._invalidate_preview)

    def set_scan(self, scan, original_xy):
        self.scan = scan
        self.original_xy = original_xy
        for variable in self.reference:
            variable.set("")
        for control in (self.pick_button, *self.reference_entries):
            control.configure(state="normal" if scan else "disabled")
        self.clear()

    def clear(self):
        self.points.clear()
        self.picking = False
        self._selection_changed()

    def cancel_picking(self):
        if self.picking:
            self.clear()

    def _toggle_picking(self):
        if self.picking:
            self.cancel_picking()
        elif self.scan:
            self.points.clear()
            self.picking = True
            self._selection_changed()

    def add_point(self, pixel: tuple[int, int] | None):
        if not self.picking:
            return
        letter = POINT_LABELS[len(self.points)]
        if pixel is None or pixel in self.points:
            self.status.set(f"Pick a distinct point inside the scan for {letter}.")
            return
        self.points.append(pixel)
        self.picking = len(self.points) < 3
        self._selection_changed()

    def _selection_changed(self):
        self._invalidate_preview()
        self.pick_button.configure(text="Cancel" if self.picking else "Pick points")
        self.clear_button.configure(state="normal" if self.points else "disabled")
        self.preview_button.configure(state="normal" if len(self.points) == 3 else "disabled")
        if not self.scan:
            text = "Requires scan size, angle and both X/Y coefficients."
        elif self.picking:
            letter = POINT_LABELS[len(self.points)]
            text = "Click B, the vertex." if letter == "B" else f"Click endpoint {letter}."
        elif len(self.points) == 3:
            text = "Enter the reference lengths and angle at B."
        else:
            text = "Pick A, B (vertex), then C."
        self.status.set(text)
        self.on_selection_changed()

    def _invalidate_preview(self, *_args):
        self.result = None
        self.summary.set("")
        self.apply_button.configure(state="disabled")

    def preview(self, _event=None):
        if len(self.points) != 3:
            return
        self._invalidate_preview()
        try:
            first_nm, second_nm, angle = (float(variable.get()) for variable in self.reference)
        except ValueError:
            self.summary.set("Enter two lengths and the angle as numbers.")
            return

        # Raster indices are scan-aligned. Convert pixel differences using the file's
        # original pitch, independent of the current zoom or applied XY factors.
        scan = self.scan
        pitch_x = scan.width_m * 1e9 / scan.width
        pitch_y = scan.height_m * 1e9 / scan.height
        a, b, c = self.points
        first = (a[0] - b[0]) * pitch_x, (b[1] - a[1]) * pitch_y
        second = (c[0] - b[0]) * pitch_x, (b[1] - c[1]) * pitch_y
        try:
            result = fit_triangle(first, second, first_nm, second_nm, angle)
            x = result.x_scale * self.original_xy[0]
            y = result.y_scale * self.original_xy[1]
            if not all(isfinite(value) and value > 0 for value in (x, y)):
                raise ValueError("The resulting coefficients are outside the numerical range.")
        except ValueError as error:
            self.summary.set(str(error))
            return
        self.result = result
        self.summary.set(f"X {x:.6g} · Y {y:.6g} nm/V\n"
                         f"BA error {result.first_error:+.3g} nm\n"
                         f"BC error {result.second_error:+.3g} nm\n"
                         f"Angle error {result.angle_error:+.3g}°")
        self.apply_button.configure(state="normal")

    def _apply(self):
        if self.result is None:
            return
        try:
            self.apply_scales(self.result.x_scale, self.result.y_scale)
        except ValueError as error:
            self.status.set(str(error))
        else:
            self.status.set("X/Y calibration applied.")

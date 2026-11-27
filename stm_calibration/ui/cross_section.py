"""Display a line profile through the processed scan."""

import tkinter as tk
from itertools import groupby
from math import ceil, floor, hypot, isfinite
from tkinter import ttk

from ..core.scan_render import engineering_unit, quantity
from .ui_theme import ACCENT, BORDER, FONT, MONO, MUTED, PANEL


def line_length(start, end, pitch):
    return hypot((end[0] - start[0]) * pitch[0], (end[1] - start[1]) * pitch[1])


def mean_peak_spacing(positions):
    """Return the mean adjacent gap between distinct positions, in axis order."""
    peaks = sorted(set(positions))
    if len(peaks) < 2:
        return None
    return (peaks[-1] - peaks[0]) / (len(peaks) - 1)


def sample_line(values, columns, start, end):
    """Sample at intervals of at most one pixel using bilinear interpolation."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    steps = ceil(hypot(dx, dy))
    if not steps:
        return (values[start[1] * columns + start[0]],)

    samples = []
    for step in range(steps + 1):
        x = start[0] + dx * step / steps
        y = start[1] + dy * step / steps
        col, row = floor(x), floor(y)
        value = 0.0
        for r, wy in ((row, 1 - (y - row)), (row + 1, y - row)):
            for c, wx in ((col, 1 - (x - col)), (col + 1, x - col)):
                if wx and wy:
                    pixel = values[r * columns + c]
                    value += pixel * wx * wy if isfinite(pixel) else float("nan")
        samples.append(value)
    return tuple(samples)


class CrossSectionPanel(ttk.Frame):
    def __init__(self, parent, on_selection_changed):
        super().__init__(parent, padding=(4, 12))
        self.on_selection_changed = on_selection_changed
        self.scan = self.plane = self.values = self.channel = None
        self.points: list[tuple[int, int]] = []
        self.drag_start: tuple[int, int] | None = None
        self.drag_end: tuple[int, int] | None = None
        self.picking = False
        self.window = None
        self.length = 0.0
        self.distance_unit = "m"
        self.samples = ()
        self.peak_positions: list[float] = []  # Fractions of the distance axis.
        self.marking_peaks = False
        self.show_peak_spacing = False
        self.peak_summary = tk.StringVar(self)
        self.length_text = tk.StringVar(self, "—")
        self.status = tk.StringVar(self)

        ttk.Label(self, text="Cross Section", style="Heading.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(self, text="Line length", style="Field.TLabel").grid(row=1, column=0, sticky="w", pady=(10, 0))
        ttk.Label(self, textvariable=self.length_text, style="Result.TLabel", width=13, anchor="e").grid(
            row=1, column=1, sticky="w", padx=(10, 0), pady=(10, 0))
        self.open_button = ttk.Button(self, text="Open Cross Section Module", style="Compact.TButton",
                                      command=self._open_or_pick, state="disabled")
        self.open_button.grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.delete_button = ttk.Button(self, text="Delete crossline", style="Compact.TButton",
                                        command=self._delete_line, state="disabled")
        self.delete_button.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Label(self, textvariable=self.status, style="Small.TLabel", wraplength=248).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))

    def set_scan(self, scan):
        self.scan = scan
        self.plane = self.values = self.channel = None
        self._delete_line()

    def _delete_line(self):
        self.points.clear()
        self._reset_peaks()
        self.drag_start = self.drag_end = None
        self.picking = False
        if self.window is not None:
            self.window.withdraw()
        self._selection_changed()

    def set_data(self, plane, values, channel):
        if values is not self.values or channel is not self.channel:
            self._reset_peaks()
        self.plane, self.values, self.channel = plane, values, channel
        if self.picking and not self._can_pick():
            self.cancel_picking()
        else:
            self._update_profile()

    def _can_pick(self):
        return self.values is not None and self.scan.width * self.scan.height > 1

    def _open_or_pick(self):
        if self.picking:
            self.cancel_picking()
        elif len(self.points) == 2:
            self._show_profile()
        else:
            self._start_picking()

    def _start_picking(self):
        if self._can_pick():
            if self.window is not None:
                self.window.withdraw()
            self.points.clear()
            self._reset_peaks()
            self.picking = True
            self._selection_changed()

    def cancel_picking(self):
        if self.picking:
            self.drag_start = self.drag_end = None
            self.picking = False
            self._selection_changed()

    def begin_line(self, pixel):
        self.drag_start, self.drag_end = pixel, None
        self.status.set("Release inside the scan to finish the line." if pixel is not None
                        else "Start the drag inside the scan.")

    def finish_line(self, pixel):
        start = self.drag_start
        self.drag_start = self.drag_end = None
        if start is None:
            return
        if pixel is None or pixel == start:
            self.status.set("Drag between two different points inside the scan.")
            return
        self.points[:] = [start, pixel]
        self.picking = False
        self._selection_changed()
        self._show_profile()

    def move_line(self, original, endpoint, dc, dr):
        """Apply the drag displacement in source pixels, keeping both ends in the scan."""
        last_col, last_row = self.scan.width - 1, self.scan.height - 1
        if endpoint is None:
            (c0, r0), (c1, r1) = original
            dc = min(max(dc, -min(c0, c1)), last_col - max(c0, c1))
            dr = min(max(dr, -min(r0, r1)), last_row - max(r0, r1))
            points = [(col + dc, row + dr) for col, row in original]
        else:
            col, row = original[endpoint]
            point = min(max(col + dc, 0), last_col), min(max(row + dr, 0), last_row)
            if point == original[1 - endpoint]:
                return False
            points = list(original)
            points[endpoint] = point
        if points == self.points:
            return False
        self.points[:] = points
        self._reset_peaks()
        self._update_profile()
        return True

    def _selection_changed(self):
        self.open_button.configure(text="Cancel" if self.picking else "Open Cross Section Module")
        self.delete_button.state(("!disabled",) if self.points else ("disabled",))
        if self.picking:
            self.status.set("Drag on the scan to draw the line.")
        else:
            self.status.set("Drag the line to move it, or drag an endpoint." if self.points else "")
        self._update_profile()
        self.on_selection_changed()

    def _update_profile(self):
        button_state = ("!disabled",) if self._can_pick() else ("disabled",)
        self.open_button.state(button_state)
        self.samples = ()
        self.length = 0.0
        if len(self.points) == 2:
            pitch = (1.0, 1.0)
            self.distance_unit = "px"
            if self.scan.width_m is not None:
                pitch = self.plane.width / self.scan.width, self.plane.height / self.scan.height
                self.distance_unit = "m"
            self.length = line_length(*self.points, pitch)
            if self.values is not None:
                self.samples = sample_line(self.values, self.scan.width, *self.points)
        length_text = "—"
        if self.length:
            length_text = (quantity(self.length, "m") if self.distance_unit == "m" else f"{self.length:.4g} px")
        self.length_text.set(length_text)
        if self.window is not None:
            self._update_peak_controls()
            if self.window.state() != "withdrawn":
                self._draw_profile()

    def _show_profile(self):
        if self.window is None:
            self.window = tk.Toplevel(self)
            self.window.title("Cross Section")
            self.window.minsize(400, 250)
            self.window.transient(self.winfo_toplevel())
            self.window.protocol("WM_DELETE_WINDOW", self._hide_profile)
            self.window.bind("<Escape>", self._hide_profile)
            self.window.bind("<Return>", self._finish_marking)
            self.window.bind("<KP_Enter>", self._finish_marking)
            layout = ttk.Frame(self.window, padding=12)
            layout.pack(fill="both", expand=True)
            toolbar = ttk.Frame(layout)
            toolbar.pack(fill="x")
            self.mark_peaks_button = ttk.Button(toolbar, text="Mark peaks", style="Compact.TButton",
                                                command=self._start_marking)
            self.mark_peaks_button.pack(side="left")
            self.mean_spacing_button = ttk.Button(toolbar, text="Calculate mean spacing", style="Compact.TButton",
                                                   command=self._calculate_peak_spacing)
            self.mean_spacing_button.pack(side="left", padx=(8, 0))
            ttk.Label(layout, textvariable=self.peak_summary, style="Small.TLabel", wraplength=360).pack(
                anchor="w", pady=(5, 0))
            self.plot = tk.Canvas(layout, width=510, height=306, background=PANEL, highlightthickness=0)
            self.plot.pack(fill="both", expand=True, pady=(6, 0))
            self.plot.bind("<Configure>", self._draw_profile)
            self.plot.bind("<Button-1>", self._mark_peak)
            self.plot.bind("<Double-Button-1>", self._finish_marking)
        self.window.deiconify()
        self.window.lift()
        self._update_peak_controls()
        self._draw_profile()

    def _hide_profile(self, _event=None):
        self._finish_marking()
        self.window.withdraw()

    def _reset_peaks(self):
        self.peak_positions.clear()
        self.marking_peaks = self.show_peak_spacing = False

    def _start_marking(self):
        self._reset_peaks()
        self.marking_peaks = True
        self.plot.focus_set()
        self._update_peak_controls()
        self._draw_profile()

    def _mark_peak(self, event):
        if self.marking_peaks:
            left, right, top, bottom = self._plot_bounds()
            if right > left and left <= event.x <= right and top <= event.y <= bottom:
                position = (event.x - left) / (right - left)
                if position not in self.peak_positions:
                    self.peak_positions.append(position)
                    self._update_peak_controls()
                    self._draw_profile()

    def _finish_marking(self, _event=None):
        if self.marking_peaks:
            self.marking_peaks = False
            self._update_peak_controls()
            return "break"

    def _calculate_peak_spacing(self):
        self.show_peak_spacing = True
        self._update_peak_controls()

    def _update_peak_controls(self):
        count = len(self.peak_positions)
        available = self.length > 0 and any(isfinite(value) for value in self.samples)
        ready = available and not self.marking_peaks
        self.mark_peaks_button.state(("!disabled",) if ready else ("disabled",))
        self.mean_spacing_button.state(("!disabled",) if ready and count >= 2 else ("disabled",))
        self.plot.configure(cursor="crosshair" if self.marking_peaks else "")
        count_text = f"{count} {'peak' if count == 1 else 'peaks'} marked"
        if self.marking_peaks:
            summary = f"{count_text}. Double-click or press Enter to finish."
        elif self.show_peak_spacing:
            spacing = mean_peak_spacing(self.peak_positions) * self.length
            distance = quantity(spacing, "m") if self.distance_unit == "m" else f"{spacing:.4g} px"
            summary = f"Mean peak spacing {distance} · {count_text}"
        else:
            summary = count_text if count else ""
        self.peak_summary.set(summary)

    def _plot_bounds(self):
        return 84, self.plot.winfo_width() - 30, 25, self.plot.winfo_height() - 43

    def _draw_profile(self, _event=None):
        plot = self.plot
        plot.delete("all")
        width, height = plot.winfo_width(), plot.winfo_height()
        finite = [value for value in self.samples if isfinite(value)]
        if not finite:
            plot.create_text(width / 2, height / 2, text="No finite values along this line.", fill=MUTED, font=(FONT, 10))
            return

        low, high = min(finite), max(finite)
        factor, unit = engineering_unit(max(abs(low), abs(high)), self.channel.unit)
        low, high = low / factor, high / factor
        if low == high:
            pad = max(abs(low) * .05, .05)
            low, high = low - pad, high + pad
        distance_factor, distance_unit = (engineering_unit(self.length, "m") if self.distance_unit == "m" else (1, "px"))
        distance = self.length / distance_factor
        left, right, top, bottom = self._plot_bounds()
        if right <= left or bottom <= top:
            return
        label = f"{self.channel.name} ({unit})" if unit else self.channel.name
        plot.create_text(left, 0, anchor="nw", text=label, fill=MUTED, font=(FONT, 10))
        plot.create_text((left + right) / 2, height - 2, anchor="s", text=f"Distance ({distance_unit})",
                         fill=MUTED, font=(FONT, 10))
        for index in range(5):
            fraction = index / 4
            x, y = left + fraction * (right - left), bottom - fraction * (bottom - top)
            plot.create_line(left, y, right, y, fill=BORDER)
            plot.create_line(x, top, x, bottom, fill=BORDER)
            plot.create_text(left - 7, y, anchor="e", text=f"{low + fraction * (high - low):.4g}", fill=MUTED, font=(MONO, 9))
            plot.create_text(x, bottom + 5, anchor="n", text=f"{distance * fraction:.4g}", fill=MUTED, font=(MONO, 9))
        for valid, run in groupby(enumerate(self.samples), key=lambda item: isfinite(item[1])):
            if valid:
                points = [(left + index / (len(self.samples) - 1) * (right - left),
                           bottom - (value / factor - low) / (high - low) * (bottom - top))
                          for index, value in run]
                if len(points) == 1:
                    x, y = points[0]
                    plot.create_oval(x - 2, y - 2, x + 2, y + 2, fill=ACCENT, outline="")
                else:
                    plot.create_line(*points, width=2, fill=ACCENT)
        for position in self.peak_positions:
            x = left + position * (right - left)
            plot.create_line(x, top, x, bottom, fill="#b65020", tags="peak-marker")

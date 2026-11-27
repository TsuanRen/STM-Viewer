"""Desktop viewer for the project's Nanonis SXM scans."""

import tkinter as tk
from array import array
from collections import OrderedDict
from fnmatch import fnmatchcase
from importlib.resources import files
from math import floor, hypot, isfinite
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.font import Font

from ..core.scan_fft import ScanFFT
from ..core.scan_geometry import ScanPlane
from ..core.scan_render import (
    PALETTES, PROCESSING, colorize, display_spectrum_ppm, distribution, engineering_unit,
    palette_colors, ppm, process_values, quantity, scale_length, spectrum_source_pixel,
)
from ..core.sxm import SxmError, read_sxm
from .cross_section import CrossSectionPanel
from .fft_panel import FFTPanel
from .triangle_panel import POINT_LABELS, TrianglePanel
from .ui_theme import (
    BACKGROUND, FIELD, FONT, LAVENDER, MONO, VIEWPORT, VIEWPORT_MUTED,
    configure_theme, draw_scan_mark, heading,
)


VIEWPORT_RGB = bytes.fromhex(VIEWPORT[1:])
TILE_SIZE = 256
EXTRA_CACHED_TILES = 16
PIEZO_AXES = ("X", "Y", "Z")
ORIGINAL_SCALE = (1.0, 1.0, 1.0)
HISTOGRAM_WIDTH = 188
HISTOGRAM_PALETTE_WIDTH = 18
HISTOGRAM_TOP = 15
HISTOGRAM_FOOTER = 29
HISTOGRAM_SLIDERS = (("lower", 16, "#a8e5d0"), ("upper", 40, "#ffc49c"))
HISTOGRAM_SLIDER_HIT_X = 11
HISTOGRAM_SLIDER_HIT_Y = 9
HISTOGRAM_LABEL = VIEWPORT_MUTED
HISTOGRAM_GRID = "#554965"


class ScanViewer:
    def __init__(self, root: tk.Tk, directory: Path | None = None):
        self.root = root
        self.directory = directory
        self.files: list[Path] = []
        self.selected_path = None
        self.scan = None
        self.values = self.stats = self.rgb = None
        self.source_values = self.source_stats = self.fft = None
        self.other_view = (1.0, (0.0, 0.0))
        self.other_limits = None
        self.color_limits = None
        self.unit_factor, self.display_unit = 1.0, ""
        self.photo_tiles: OrderedDict[tuple[int, int], tuple[int, tk.PhotoImage]] = OrderedDict()
        self.piezo_original = (None, None, None)
        self.piezo_scale = ORIGINAL_SCALE
        self.scan_angle = None
        self.scan_plane = self.display_plane = self.image_plane = None
        self.rotation_degrees = 0.0
        self.image_bounds = None
        self.pointer_position = None
        self.zoom = 1.0
        self.pan = (0.0, 0.0)
        self.drag_point = None
        self.pick_on_release = False
        self.cross_section_drag = None
        self.redraw_job = None
        self.histogram_drag = None
        self.recolor_job = None
        self.empty_message = "No scan selected"

        self.filter_text = tk.StringVar(root)
        self.channel = tk.StringVar(root)
        self.direction = tk.StringVar(root)
        self.processing = tk.StringVar(root, "Plane fit")
        self.palette = tk.StringVar(root, "Thermal")
        self.rotation_text = tk.StringVar(root, "0")
        self.align_to_lab = tk.BooleanVar(root, True)
        self.show_coordinates = tk.BooleanVar(root, True)
        self.show_scalebar = tk.BooleanVar(root, True)
        self.lower_text = tk.StringVar(root)
        self.upper_text = tk.StringVar(root)
        self.range_label = tk.StringVar(root, "Color limits")
        self.directory_text = tk.StringVar(root)
        self.file_label = tk.StringVar(root, "Scan image")
        self.zoom_label = tk.StringVar(root, "100%")
        self.status = tk.StringVar(root)
        self.coordinates = tk.StringVar(root)
        self.piezo_text = [tk.StringVar(root) for _ in PIEZO_AXES]
        self.calibration_status = tk.StringVar(root, "No scan selected")

        self._build_window()
        self.filter_text.trace_add("write", lambda *_: self._refresh_files())
        if self.directory is None:
            self._clear_scan("Open a folder to browse scans", "0 scans")
        else:
            self._refresh_files()

    def _build_window(self):
        self.root.title("STM Viewer")
        icon_data = files("stm_calibration").joinpath("assets", "ico.png").read_bytes()
        icon = tk.PhotoImage(master=self.root, data=icon_data, format="png")
        self.root.iconphoto(True, *(icon.subsample((icon.width() + size - 1) // size) for size in (32, 16)))
        self.root.geometry("1280x780")
        self.root.minsize(1050, 710)
        self.root.configure(background=BACKGROUND)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        configure_theme(self.root)

        body = ttk.Frame(self.root, padding=(16, 14, 16, 0), style="Shell.TFrame")
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, minsize=314)
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, minsize=302)
        body.rowconfigure(0, weight=1)
        self._build_viewport(body)
        self._build_library(body)
        self._build_display(body)

        footer = ttk.Frame(self.root, padding=(18, 7, 18, 8), style="Shell.TFrame")
        footer.grid(row=1, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status, style="Status.TLabel", width=1).grid(
            row=0, column=0, sticky="ew", padx=(0, 12))
        ttk.Label(footer, textvariable=self.coordinates, style="Readout.TLabel").grid(row=0, column=1, sticky="e")

    def _build_library(self, parent):
        sidebar = ttk.Frame(parent, style="Shell.TFrame")
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(1, weight=1)

        library = ttk.Frame(sidebar, style="Card.TFrame", padding=(13, 11, 15, 13))
        library.grid(row=0, column=0, sticky="ew")
        library.columnconfigure(0, weight=1)
        heading(library, "folder", text="Scan files").grid(row=0, column=0, sticky="w")
        ttk.Button(library, text="Open folder…", style="Compact.TButton", width=0,
                   command=self._choose_folder).grid(row=0, column=1, padx=(8, 6))
        ttk.Button(library, text="Refresh", style="Compact.TButton", width=0,
                   command=lambda: self._refresh_files(reload=True)).grid(row=0, column=2)
        ttk.Entry(library, textvariable=self.directory_text, state="readonly", style="Compact.TEntry",
                  font=(MONO, 9), width=12).grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        ttk.Label(library, text="Filter by name or wildcard", style="Field.TLabel").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(8, 3))
        ttk.Entry(library, textvariable=self.filter_text, width=12).grid(
            row=3, column=0, columnspan=3, sticky="ew", pady=(0, 7))

        listing = ttk.Frame(library, style="Inset.TFrame")
        listing.grid(row=4, column=0, columnspan=3, sticky="ew")
        listing.columnconfigure(0, weight=1)
        self.file_list = ttk.Treeview(listing, show="tree", height=3, selectmode="browse", style="ScanList.Treeview")
        self.file_list.column("#0", width=190, minwidth=50)
        self.file_list.grid(row=0, column=0, sticky="ew")
        files_scroll = ttk.Scrollbar(listing, orient="vertical", command=self.file_list.yview)
        files_scroll.grid(row=0, column=1, sticky="ns")
        self.file_list.configure(yscrollcommand=files_scroll.set)
        self.file_list.bind("<<TreeviewSelect>>", self._select_file)

        inspector = ttk.Frame(sidebar, style="Card.TFrame", padding=(13, 11, 15, 14))
        inspector.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        inspector.columnconfigure(0, weight=1)
        inspector.rowconfigure(0, weight=1)
        tabs = ttk.Notebook(inspector)
        tabs.grid(row=0, column=0, sticky="nsew")
        table = ttk.Frame(tabs, padding=(0, 9, 0, 0))
        tabs.add(table, text="Scan metadata")
        self.analyze = ttk.Frame(tabs)
        self.analyze.columnconfigure(0, weight=1)
        tabs.add(self.analyze, text="Analyze")
        self.fft_panel = FFTPanel(self.analyze, self.canvas, self._fft_view_changed, self._fft_masks_changed)
        self.fft_panel.grid(row=0, column=0, sticky="ew")
        ttk.Separator(self.analyze).grid(row=1, column=0, sticky="ew", padx=4)
        self.cross_section = CrossSectionPanel(self.analyze, self._cross_section_changed)
        self.cross_section.grid(row=2, column=0, sticky="ew")
        calibration = ttk.Frame(tabs, padding=(0, 9, 0, 0))
        tabs.add(calibration, text="Calibration")
        calibration_tabs = ttk.Notebook(calibration, style="Inner.TNotebook")
        calibration_tabs.pack(fill="both", expand=True)
        manual = ttk.Frame(calibration_tabs, padding=(4, 9))
        calibration_tabs.add(manual, text="Manual")
        self._build_calibration(manual)
        self.triangle = TrianglePanel(calibration_tabs, self._triangle_changed, self._apply_triangle)
        calibration_tabs.add(self.triangle, text="Triangle")
        for notebook in (tabs, calibration_tabs):
            notebook.bind("<<NotebookTabChanged>>", self._inspector_tab_changed)
        tabs.enable_traversal()
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.metadata = ttk.Treeview(table, columns=("field", "value"), show="headings", selectmode="browse")
        self.metadata.heading("field", text="Field", anchor="w")
        self.metadata.heading("value", text="Value", anchor="w")
        self.metadata.column("field", minwidth=92, width=110, anchor="w")
        self.metadata.column("value", minwidth=92, width=125, anchor="w")
        self.metadata.tag_configure("alternate", background=FIELD)
        self.metadata.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.metadata.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.metadata.configure(yscrollcommand=scroll.set)
        self.metadata.bind("<Double-1>", self._show_metadata_value)
        self.metadata.bind("<Return>", self._show_metadata_value)

    def _build_calibration(self, panel):
        panel.columnconfigure(1, weight=1)
        self.piezo_entries = []
        for row, (axis, variable) in enumerate(zip(PIEZO_AXES, self.piezo_text)):
            ttk.Label(panel, text=f"{axis} (nm/V)", style="Field.TLabel").grid(
                row=row, column=0, sticky="w", pady=4, padx=(0, 10))
            entry = ttk.Entry(panel, textvariable=variable, width=12, state="disabled", font=(MONO, 10))
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            entry.bind("<Return>", self._apply_calibration)
            self.piezo_entries.append(entry)

        self.apply_piezo_button = ttk.Button(panel, text="Apply", style="Accent.TButton",
                                             command=self._apply_calibration, state="disabled")
        self.apply_piezo_button.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        self.restore_piezo_button = ttk.Button(panel, text="Restore original",
                                               command=self._restore_calibration, state="disabled")
        self.restore_piezo_button.grid(row=4, column=0, columnspan=2, sticky="ew")
        ttk.Label(panel, textvariable=self.calibration_status, style="Result.TLabel", wraplength=220).grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(12, 0))

    def _build_viewport(self, parent):
        panel = ttk.Frame(parent, style="Card.TFrame", padding=(9, 3, 11, 11))
        panel.grid(row=0, column=1, sticky="nsew", padx=(0, 12))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)
        toolbar = ttk.Frame(panel, padding=(4, 8))
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.columnconfigure(0, weight=1)
        heading(toolbar, "scan", textvariable=self.file_label).grid(
            row=0, column=0, sticky="ew", padx=(0, 7))
        ttk.Button(toolbar, text="−", width=2, style="Zoom.TButton", command=lambda: self._zoom_by(1 / 1.25)).grid(
            row=0, column=1)
        ttk.Label(toolbar, textvariable=self.zoom_label, style="Zoom.TLabel", width=5, anchor="center").grid(
            row=0, column=2, padx=2, sticky="ns")
        ttk.Button(toolbar, text="+", width=2, style="Zoom.TButton", command=lambda: self._zoom_by(1.25)).grid(
            row=0, column=3)
        ttk.Button(toolbar, text="Fit", width=0, command=self._fit).grid(row=0, column=4, padx=(6, 0), sticky="ns")

        self.canvas = tk.Canvas(panel, background=VIEWPORT, highlightthickness=0, width=1, height=1)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.crosshair_lines = tuple(
            self.canvas.create_line(0, 0, 0, 0, fill="#f3f6fc", dash=(7, 6),
                                    state=tk.HIDDEN, tags="scan-crosshair")
            for _ in range(2)
        )
        self.canvas.bind("<Configure>", self._schedule_draw)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda event: self._zoom_by(1.25, (event.x, event.y)))
        self.canvas.bind("<Button-5>", lambda event: self._zoom_by(1 / 1.25, (event.x, event.y)))
        self.canvas.bind("<ButtonPress-1>", self._begin_drag)
        self.canvas.bind("<B1-Motion>", self._move_drag)
        self.canvas.bind("<B1-Motion>", self._track_pointer, add="+")
        self.canvas.bind("<ButtonRelease-1>", self._end_drag)
        self.canvas.bind("<Escape>", self._cancel_canvas_edit)
        self.canvas.bind("<Motion>", self._show_pixel)
        self.canvas.bind("<Enter>", self._show_pixel)
        self.canvas.bind("<Leave>", self._leave_canvas)

    def _build_display(self, parent):
        sidebar = ttk.Frame(parent, style="Shell.TFrame")
        sidebar.grid(row=0, column=2, sticky="nsew")
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(1, weight=1)

        panel = ttk.Frame(sidebar, style="Card.TFrame", padding=(13, 11, 15, 14))
        panel.grid(row=0, column=0, sticky="ew")
        panel.columnconfigure((0, 1), weight=1, uniform="display")
        heading(panel, "settings", text="Display settings").grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(panel, text="Channel", style="Field.TLabel").grid(row=1, column=0, sticky="w", pady=(12, 3))
        ttk.Label(panel, text="Direction", style="Field.TLabel").grid(
            row=1, column=1, sticky="w", pady=(12, 3), padx=(6, 0))
        self.channel_box = ttk.Combobox(panel, textvariable=self.channel, state="readonly", width=10)
        self.channel_box.grid(row=2, column=0, sticky="ew", padx=(0, 6))
        self.channel_box.bind("<<ComboboxSelected>>", self._change_channel)
        self.direction_box = ttk.Combobox(panel, textvariable=self.direction, state="readonly", width=10)
        self.direction_box.grid(row=2, column=1, sticky="ew", padx=(6, 0))
        self.direction_box.bind("<<ComboboxSelected>>", self._update_data)

        ttk.Label(panel, text="Processing", style="Field.TLabel").grid(row=3, column=0, sticky="w", pady=(10, 3))
        ttk.Label(panel, text="Palette", style="Field.TLabel").grid(
            row=3, column=1, sticky="w", pady=(10, 3), padx=(6, 0))
        processing_box = ttk.Combobox(panel, textvariable=self.processing, values=PROCESSING, state="readonly", width=10)
        processing_box.grid(row=4, column=0, sticky="ew", padx=(0, 6))
        processing_box.bind("<<ComboboxSelected>>", self._update_data)
        palette_box = ttk.Combobox(panel, textvariable=self.palette, values=tuple(PALETTES), state="readonly", width=10)
        palette_box.grid(row=4, column=1, sticky="ew", padx=(6, 0))
        palette_box.bind("<<ComboboxSelected>>", self._render_colors)

        ttk.Label(panel, text="Rotation (°)", style="Field.TLabel").grid(
            row=5, column=0, sticky="w", pady=(10, 3))
        self.rotation_entry = ttk.Entry(panel, textvariable=self.rotation_text, state="disabled", width=10)
        self.rotation_entry.grid(row=6, column=0, sticky="ew", padx=(0, 6))
        self.rotation_entry.bind("<Return>", self._apply_orientation)
        self.rotation_entry.bind("<FocusOut>", self._apply_orientation)
        self.align_to_lab_checkbox = ttk.Checkbutton(
            panel, text="Align to lab coordinates", variable=self.align_to_lab, command=self._apply_orientation)
        self.align_to_lab_checkbox.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Checkbutton(panel, text="Scale bar", variable=self.show_scalebar, command=self._draw_image).grid(
            row=8, column=0, sticky="w", pady=(11, 0))
        ttk.Checkbutton(panel, text="Coordinates", variable=self.show_coordinates, command=self._toggle_coordinates).grid(
            row=8, column=1, sticky="w", pady=(11, 0), padx=(6, 0))

        levels = ttk.Frame(sidebar, style="Card.TFrame", padding=(13, 11, 15, 14))
        levels.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        levels.columnconfigure(0, weight=1)
        levels.rowconfigure(1, weight=1)
        heading(levels, "levels", textvariable=self.range_label).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 9))

        controls = ttk.Frame(levels)
        controls.grid(row=1, column=1, sticky="ne", padx=(10, 0))
        controls.columnconfigure(0, weight=1)
        ttk.Label(controls, text="Lower", style="Field.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 3))
        self.lower_entry = ttk.Entry(controls, textvariable=self.lower_text, width=10, font=(MONO, 10))
        self.lower_entry.grid(row=1, column=0, sticky="ew")
        ttk.Label(controls, text="Upper", style="Field.TLabel").grid(row=2, column=0, sticky="w", pady=(8, 3))
        self.upper_entry = ttk.Entry(controls, textvariable=self.upper_text, width=10, font=(MONO, 10))
        self.upper_entry.grid(row=3, column=0, sticky="ew")
        for entry in (self.lower_entry, self.upper_entry):
            entry.bind("<Return>", self._apply_limits)
        self.auto_button = ttk.Button(controls, text="Auto range", width=0, command=self._reset_limits)
        self.auto_button.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        self.apply_button = ttk.Button(controls, text="Apply", width=0, command=self._apply_limits)
        self.apply_button.grid(row=5, column=0, sticky="ew", pady=(6, 0))

        self.histogram_tick_font = Font(root=self.root, family=MONO, size=8)
        self.histogram = tk.Canvas(levels, width=HISTOGRAM_WIDTH, height=130, background=VIEWPORT,
                                   highlightthickness=0)
        self.histogram.grid(row=1, column=0, sticky="nsew")
        self.histogram.bind("<Configure>", lambda _event: self._draw_histogram())
        self.histogram.bind("<Motion>", self._histogram_hover)
        self.histogram.bind("<Leave>", lambda _event: self.histogram.configure(cursor=""))
        self.histogram.bind("<ButtonPress-1>", self._begin_histogram_drag)
        self.histogram.bind("<B1-Motion>", self._drag_histogram_limit)
        self.histogram.bind("<ButtonRelease-1>", self._end_histogram_drag)
        self.export_button = ttk.Button(levels, text="Export PNG…", style="Accent.TButton", command=self._export)
        self.export_button.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(12, 0))

    def _choose_folder(self):
        choice = filedialog.askdirectory(parent=self.root, initialdir=self.directory)
        if choice:
            self.directory = Path(choice)
            self.filter_text.set("")

    def _refresh_files(self, reload=False):
        if self.directory is None:
            return
        self.directory_text.set(str(self.directory))
        pattern = self.filter_text.get().strip().casefold()
        use_wildcard = any(character in pattern for character in "*?[")
        try:
            files = [path for path in self.directory.iterdir() if path.suffix.casefold() == ".sxm" and path.is_file()]
        except OSError as error:
            self.files = []
            self.file_list.delete(*self.file_list.get_children())
            self._clear_scan("Cannot open this folder", str(error))
            return
        self.files = sorted(
            (path for path in files if (
                fnmatchcase(path.name.casefold(), pattern) or fnmatchcase(path.stem.casefold(), pattern)
                if use_wildcard else pattern in path.name.casefold()
            )), key=lambda path: path.name.casefold(),
        )
        self.file_list.delete(*self.file_list.get_children())
        for path in self.files:
            self.file_list.insert("", "end", iid=path.name, text=path.name)
        if not self.files:
            self._clear_scan("No matching scans" if files else "No SXM files in this folder", "0 scans")
            return
        selected = self.selected_path if self.selected_path in self.files else self.files[0]
        self.file_list.selection_set(selected.name)
        self.file_list.focus(selected.name)
        self.file_list.see(selected.name)
        if reload or selected != self.selected_path:
            self._load_scan(selected)

    def _select_file(self, _event):
        selection = self.file_list.selection()
        if selection:
            selected = self.directory / selection[0]
            if selected != self.selected_path:
                self._load_scan(selected)

    def _clear_scan(self, message, status):
        self.scan = self.selected_path = None
        self.fft_panel.reset()
        self.empty_message = message
        self.file_label.set("Scan image")
        self.status.set(status)
        self.channel_box.configure(values=())
        self.direction_box.configure(values=())
        self.channel.set("")
        self.direction.set("")
        self.metadata.delete(*self.metadata.get_children())
        self._load_calibration()
        self._update_data()
        self._fit()

    def _load_scan(self, path: Path):
        try:
            scan = read_sxm(path)
        except (OSError, SxmError) as error:
            self._clear_scan("Unable to read this scan", f"{path.name} — {error}")
            self.selected_path = path
            self.file_label.set(path.name)
            return
        previous_channel = self.channel.get() if self.selected_path == path else ""
        if (self.scan is None or self.selected_path != path
                or (self.scan.width, self.scan.height) != (scan.width, scan.height)):
            self.fft_panel.reset()
        self.selected_path = path
        self.scan = scan
        self.file_label.set(path.name)
        self.status.set(f"{scan.width} × {scan.height} px   ·   {len(scan.channels)} channels   ·   Scroll to zoom, drag to pan")
        labels = [channel.label for channel in scan.channels]
        if len(labels) != len(set(labels)):
            labels = [f"{index + 1}. {label}" for index, label in enumerate(labels)]
        default = next((index for index, channel in enumerate(scan.channels) if channel.name.casefold() == "z"), 0)
        self.channel_box.configure(values=labels)
        self.channel_box.current(labels.index(previous_channel) if previous_channel in labels else default)
        self._fill_metadata()
        self._load_calibration()
        self.zoom, self.pan = 1.0, (0.0, 0.0)
        self.other_view = (self.zoom, self.pan)
        self.zoom_label.set("100%")
        self._change_channel()

    def _load_calibration(self):
        headers = self.scan.headers if self.scan else {}

        def number(key, multiplier=1.0):
            try:
                value = float(headers.get(key, "")) * multiplier
            except ValueError:
                return None
            return value if isfinite(value) else None

        self.scan_angle = number("SCAN_ANGLE")
        self.piezo_original = tuple(
            coefficient if coefficient is not None and coefficient > 0 else None
            for coefficient in (number(f"Piezo Configuration>Calib. {axis} (m/V)", 1e9) for axis in PIEZO_AXES)
        )
        self.piezo_scale = ORIGINAL_SCALE
        self.scan_plane = self._calibrated_plane(ORIGINAL_SCALE) if self.scan else None
        self._fill_calibration_entries()
        has_xy = self.scan_angle is not None and self.scan.width_m is not None
        for i, (entry, original) in enumerate(zip(self.piezo_entries, self.piezo_original)):
            entry.configure(state="normal" if original is not None and (has_xy or i == 2) else "disabled")
        enabled = any(not entry.instate(("disabled",)) for entry in self.piezo_entries)
        for button in (self.apply_piezo_button, self.restore_piezo_button):
            button.configure(state="normal" if enabled else "disabled")
        self._show_calibration_status()
        original_xy = self.piezo_original[:2]
        self.triangle.set_scan(self.scan if has_xy and all(original_xy) else None, original_xy)
        self.cross_section.set_scan(self.scan)

    def _fill_calibration_entries(self):
        for variable, original in zip(self.piezo_text, self.piezo_original):
            variable.set(str(original) if original is not None else "")

    def _show_calibration_status(self):
        if not self.scan:
            text = "No scan selected"
        elif not any(value is not None for value in self.piezo_original):
            text = "This file has no piezo calibration values."
        elif self.scan_angle is None or self.scan.width_m is None:
            text = "X/Y calibration requires scan size and angle."
        else:
            plane = self.scan_plane
            text = (f"Scan angle: {self.scan_angle:g}°\n"
                    f"Scan size: {quantity(plane.width, 'm')} × {quantity(plane.height, 'm')}")
        self.calibration_status.set(text)

    def _calibrated_plane(self, scales):
        scan = self.scan
        # SXM rows and columns already describe the zero-angle scan frame. Scale there,
        # then rotate about the scan center to reproduce R(angle) · S · R(-angle).
        width = (scan.width_m or scan.width) * scales[0]
        height = (scan.height_m or scan.height) * scales[1]
        plane = ScanPlane.from_angle(width, height, self.scan_angle or 0)
        if not all(isfinite(length) and length > 0 for length in (width, height, *plane.extent)):
            raise ValueError("X/Y calibration produces an invalid scan size.")
        if min(width, height) / max(width, height) == 0:
            raise ValueError("X/Y calibration produces an invalid aspect ratio.")
        return plane

    def _apply_calibration(self, _event=None):
        if not self.scan:
            return
        scales = []
        try:
            for axis, entry, original in zip(PIEZO_AXES, self.piezo_entries, self.piezo_original):
                if entry.instate(("disabled",)):
                    scales.append(1.0)
                    continue
                try:
                    ratio = float(entry.get()) / original
                except ValueError:
                    ratio = 0.0
                if not isfinite(ratio) or ratio <= 0:
                    raise ValueError(f"Enter a positive, finite value for {axis} in nm/V.")
                scales.append(ratio)
            self._set_calibration(tuple(scales))
        except ValueError as error:
            messagebox.showerror("Piezo calibration", str(error), parent=self.root)

    def _restore_calibration(self):
        self._fill_calibration_entries()
        if self.scan:
            self._set_calibration(ORIGINAL_SCALE)

    def _apply_triangle(self, x_scale: float, y_scale: float):
        self._set_calibration((x_scale, y_scale, self.piezo_scale[2]))
        for variable, original, scale in zip(self.piezo_text, self.piezo_original, (x_scale, y_scale)):
            variable.set(str(original * scale))

    def _inspector_tab_changed(self, _event):
        inner = self.triangle.master
        calibration = inner.master
        if inner.select() != str(self.triangle) or calibration.master.select() != str(calibration):
            self.triangle.cancel_picking()
        if self.analyze.master.select() != str(self.analyze):
            self.cross_section.cancel_picking()
            self.fft_panel.cancel()
            if self.cross_section_drag is not None:
                self.cross_section_drag = None
                self._set_canvas_cursor()
        self._draw_cross_section()

    def _set_calibration(self, scales):
        plane = self._calibrated_plane(scales)
        previous_z = self.piezo_scale[2]
        z_changed = previous_z != scales[2] and self.scan.channels[self.channel_box.current()].name.casefold() == "z"
        limits = None
        if z_changed and self.color_limits and not self.fft_panel.active.get():
            ratio = scales[2] / previous_z
            low, high = (limit * ratio for limit in self.color_limits)
            if isfinite(low) and isfinite(high) and isfinite(high - low) and high - low >= 1e-300:
                limits = (low, high)
        self.piezo_scale, self.scan_plane = scales, plane
        self.coordinates.set("")
        self._show_calibration_status()
        if z_changed:
            self._update_data(limits=limits)
        else:
            self._update_cross_section()
            self._draw_image()

    def _fill_metadata(self):
        scan = self.scan
        headers = scan.headers
        date = headers.get("REC_DATE", "")
        time = headers.get("REC_TIME", "")
        rows = [("Acquired", f"{date} {time}".strip()), ("Pixels", f"{scan.width} × {scan.height}")]
        if scan.width_m is not None:
            rows.extend((("Width", quantity(scan.width_m, "m")), ("Height", quantity(scan.height_m, "m"))))
        for key, label, unit in (("ACQ_TIME", "Acquisition time", "s"), ("SCAN_ANGLE", "Angle", "°"),
                                 ("BIAS", "Bias", "V"), ("REC_TEMP", "Temperature", "K")):
            if key in headers:
                try:
                    value = float(headers[key])
                    text = quantity(value, unit) if isfinite(value) else headers[key]
                except ValueError:
                    text = headers[key]
                rows.append((label, text))
        rows.append(("Scan direction", headers["SCAN_DIR"]))
        summarized = {"REC_DATE", "REC_TIME", "SCAN_PIXELS", "SCAN_PIXEL", "SCAN_RANGE", "ACQ_TIME",
                      "SCAN_ANGLE", "BIAS", "REC_TEMP", "SCAN_DIR"}
        for key, value in headers.items():
            if key not in summarized and value:
                rows.append((key, value))
        self.metadata.delete(*self.metadata.get_children())
        for index, (key, value) in enumerate(rows):
            item = self.metadata.insert("", "end", values=(key, value), tags=("alternate",) if index % 2 else ())
            if index == 0:
                self.metadata.see(item)

    def _show_metadata_value(self, event):
        item = self.metadata.identify_row(event.y) if event.type == tk.EventType.ButtonPress else self.metadata.focus()
        if item:
            key, value = self.metadata.item(item, "values")
            messagebox.showinfo(key, value, parent=self.root)

    def _change_channel(self, _event=None):
        if self.scan:
            channel = self.scan.channels[self.channel_box.current()]
            self.direction_box.configure(values=tuple(channel.frames))
            if self.direction.get() not in channel.frames:
                self.direction_box.current(0)
        self._update_data()

    def _update_data(self, _event=None, *, limits=None):
        self.source_values = self.source_stats = self.fft = None
        self.other_limits = None
        frame_key = None
        if self.scan:
            channel_index, direction = self.channel_box.current(), self.direction.get()
            channel = self.scan.channels[channel_index]
            frame_key = channel.number, self.channel.get(), direction
            self.source_values = process_values(channel.frames[direction], self.scan.width, self.processing.get())
            z_scale = self.piezo_scale[2]
            if channel.name.casefold() == "z" and z_scale != 1:
                self.source_values = array("d", (value * z_scale for value in self.source_values))
            self.source_stats = distribution(self.source_values)
            if not self.source_stats:
                self.empty_message = "No finite values in this channel"
        self.channel_box.configure(state="readonly" if self.scan else "disabled")
        self.direction_box.configure(state="readonly" if self.scan else "disabled")
        was_fft = self.fft_panel.active.get()
        self.fft_panel.set_context(frame_key, self.source_stats is not None)
        if was_fft and not self.fft_panel.active.get():
            self._swap_viewport()
        self._refresh_analysis(limits)

    def _swap_viewport(self):
        previous = self.zoom, self.pan
        self.zoom, self.pan = self.other_view
        self.other_view = previous
        self.zoom_label.set(f"{self.zoom:.0%}")

    def _fft_view_changed(self):
        self.fft_panel.cancel()
        self.triangle.cancel_picking()
        self.cross_section.cancel_picking()
        if self.fft_panel.active.get() and self.cross_section.window is not None:
            self.cross_section._hide_profile()
        self.drag_point = self.cross_section_drag = None
        self.pick_on_release = False
        self._set_canvas_cursor()
        self._swap_viewport()
        limits, self.other_limits = self.other_limits, self.color_limits
        self._refresh_analysis(limits)

    def _fft_masks_changed(self):
        self._refresh_analysis(self.color_limits)

    def _refresh_analysis(self, limits):
        active = self.fft_panel.active.get()
        masks = self.fft_panel.applied_masks
        self.values, self.stats = self.source_values, self.source_stats
        self.display_unit, self.unit_factor = "", 1.0
        if self.source_stats is not None:
            if (active or masks) and self.fft is None:
                self.fft = ScanFFT(self.source_values, self.scan.width, self.scan.height)
            if self.fft is not None:
                self.fft.set_masks(masks)
            if active:
                self.values = self.fft.display_values()
                self.stats = distribution(self.values)
                self.display_unit = "dB"
            else:
                if masks:
                    self.values = self.fft.reconstruct()
                    if self.values is not self.source_values:
                        self.stats = distribution(self.values)
                channel = self.scan.channels[self.channel_box.current()]
                magnitude = max(abs(self.stats.low), abs(self.stats.high))
                self.unit_factor, self.display_unit = engineering_unit(magnitude, channel.unit)
        if active:
            self.cross_section.grid_remove()
        else:
            self.cross_section.grid()
        self.align_to_lab_checkbox.configure(state="disabled" if active else "normal")
        self.rotation_entry.configure(state="disabled" if active or self.align_to_lab.get() else "normal")
        self.triangle.pick_button.configure(state="normal" if self.triangle.scan and not active else "disabled")
        base_name = self.selected_path.name if self.selected_path is not None else "Scan image"
        self.file_label.set(f"FFT · {base_name}" if active else base_name)
        self.range_label.set(f"Color limits ({self.display_unit})" if self.display_unit else "Color limits")
        for control in (self.lower_entry, self.upper_entry, self.auto_button, self.apply_button, self.export_button):
            control.configure(state="normal" if self.stats else "disabled")
        self.coordinates.set("")
        self._reset_limits(limits)
        self._update_cross_section()

    def _update_cross_section(self):
        if self.fft_panel.active.get():
            return
        channel = self.scan.channels[self.channel_box.current()] if self.scan else None
        self.cross_section.set_data(self.scan_plane, self.values if self.stats else None, channel)

    def _reset_limits(self, limits=None):
        self.histogram_drag = None
        self.color_limits = (limits or (self.stats.low, self.stats.high)) if self.stats else None
        self._sync_limits()
        self._render_colors()

    def _sync_limits(self):
        low, high = self.color_limits or (None, None)
        self.lower_text.set("" if low is None else self._format_limit(low))
        self.upper_text.set("" if high is None else self._format_limit(high))

    def _format_limit(self, value):
        return f"{value / self.unit_factor:.4f}"

    def _apply_limits(self, _event=None):
        if not self.stats:
            return
        low, high = self.color_limits
        lower_text = self.lower_text.get().strip()
        upper_text = self.upper_text.get().strip()
        try:
            # Keep the full precision of either limit that still shows its formatted value.
            if lower_text != self._format_limit(low):
                low = float(lower_text) * self.unit_factor
            if upper_text != self._format_limit(high):
                high = float(upper_text) * self.unit_factor
            span = high - low
            if not (isfinite(low) and isfinite(high) and isfinite(span) and span >= 1e-300):
                raise ValueError
        except ValueError:
            messagebox.showerror("Color limits", "Enter finite numbers with the lower limit below the upper limit.", parent=self.root)
            self._sync_limits()
            return
        self.color_limits = low, high
        self._sync_limits()
        self._render_colors()

    def _render_colors(self, _event=None):
        self._draw_histogram()
        self._render_scan_colors()

    def _render_scan_colors(self):
        if self.recolor_job is not None:
            self.root.after_cancel(self.recolor_job)
            self.recolor_job = None
        self.rgb = colorize(self.values, *self.color_limits, self.palette.get()) if self.color_limits else None
        self._clear_tiles()
        self._draw_image()

    def _apply_orientation(self, _event=None):
        aligned = self.align_to_lab.get()
        self.rotation_entry.configure(state="disabled" if aligned or self.fft_panel.active.get() else "normal")
        if not aligned:
            try:
                degrees = float(self.rotation_text.get())
                if not isfinite(degrees):
                    raise ValueError
            except ValueError:
                self.rotation_text.set(str(self.rotation_degrees))
                self.root.bell()
            else:
                self.rotation_degrees = degrees
        self.coordinates.set("")
        self._draw_image()

    def _schedule_draw(self, _event=None):
        if self.redraw_job is not None:
            self.root.after_cancel(self.redraw_job)
        self.redraw_job = self.root.after(35, self._draw_image)

    def _draw_image(self):
        if self.redraw_job is not None:
            self.root.after_cancel(self.redraw_job)
            self.redraw_job = None
        canvas = self.canvas
        canvas.delete("scan-guides", "viewport-overlay")
        cw, ch = canvas.winfo_width(), canvas.winfo_height()
        if self.rgb is None:
            self.display_plane = self.image_plane = self.image_bounds = None
            self._draw_crosshair()
            self.fft_panel.draw(None)
            canvas.delete("triangle-overlay", "cross-section-overlay")
            draw_scan_mark(canvas, cw / 2, ch / 2 - 22, tags="viewport-overlay")
            canvas.create_text(cw / 2, ch / 2 + 30, text=self.empty_message, fill=VIEWPORT_MUTED,
                               font=(FONT, 12), tags="viewport-overlay")
            return
        fft_active = self.fft_panel.active.get()
        self.display_plane = self.scan_plane
        if fft_active:
            self.display_plane = ScanPlane.from_angle(
                self.scan.width / self.scan_plane.width, self.scan.height / self.scan_plane.height, 0)
        elif not self.align_to_lab.get():
            self.display_plane = ScanPlane.from_angle(
                self.scan_plane.width, self.scan_plane.height, self.rotation_degrees)
        plane = self.display_plane.fit(max(1, cw - 52), max(1, ch - 70), self.zoom)
        if plane != self.image_plane:
            self._clear_tiles()
            self.image_plane = plane
        width, height = plane.raster_size
        self._place_image(width, height, cw, ch)
        x, y, _, _ = self.image_bounds
        cx, cy = x + width / 2, y + height / 2
        hw, hh = plane.width / 2, plane.height / 2
        guide_tags = ("scan-guides", "pannable")

        def vertex(u, v):
            dx, dy = plane.rotate(u, v)
            return cx + dx, cy + dy

        canvas.create_polygon(vertex(-hw, -hh), vertex(hw, -hh), vertex(hw, hh), vertex(-hw, hh),
                              fill="", outline="#475671", tags=guide_tags)
        canvas.tag_raise("scan-crosshair", "scan-guides")
        self._draw_crosshair()

        if self.show_coordinates.get():
            canvas.create_line(20, ch - 43, 20, ch - 20, 43, ch - 20, fill="#d5dfed", width=2, tags="viewport-overlay")
            x_label, y_label = ("fx", "fy") if fft_active else ("X", "Y")
            canvas.create_text(20, ch - 48, text=y_label, fill="#d5dfed", anchor="s", font=(MONO, 9), tags="viewport-overlay")
            canvas.create_text(47, ch - 20, text=x_label, fill="#d5dfed", anchor="w", font=(MONO, 9), tags="viewport-overlay")
        if self.show_scalebar.get() and self.scan.width_m is not None:
            physical_width = self.display_plane.extent[0]
            screen_width = plane.extent[0]
            length = scale_length(physical_width * (min(cw, screen_width) / screen_width) * 0.51)
            screen_length = screen_width * (length / physical_width)
            canvas.create_line(cw - 22 - screen_length, ch - 21, cw - 22, ch - 21, fill="#f3f6fc", width=3,
                               tags="viewport-overlay")
            label = f"{length / 1e9:.4g} nm⁻¹" if fft_active else quantity(length, "m")
            canvas.create_text(cw - 22, ch - 27, text=label, fill="#f3f6fc",
                               anchor="se", font=(MONO, 10, "bold"), tags="viewport-overlay")
        self._draw_triangle()
        self._draw_cross_section()
        self.fft_panel.draw(self.image_bounds if fft_active else None)

    def _triangle_changed(self):
        self._set_canvas_cursor()
        self._draw_triangle()

    def _cross_section_changed(self):
        self.cross_section_drag = None
        if self.cross_section.picking:
            self.analyze.master.select(self.analyze)
            self.canvas.focus_set()
        self._set_canvas_cursor()
        self._draw_cross_section()

    def _set_canvas_cursor(self):
        picking = self.fft_panel.shape if self.fft_panel.active.get() else self.triangle.picking or self.cross_section.picking
        self.canvas.configure(cursor="crosshair" if picking else "")

    def _cancel_canvas_edit(self, _event):
        if self.fft_panel.active.get():
            self.fft_panel.cancel()
        else:
            self.cross_section.cancel_picking()

    def _canvas_point(self, col, row):
        x, y, width, height = self.image_bounds
        plane = self.image_plane
        u = ((col + .5) / self.scan.width - .5) * plane.width
        v = ((row + .5) / self.scan.height - .5) * plane.height
        dx, dy = plane.rotate(u, v)
        return x + width / 2 + dx, y + height / 2 + dy

    def _draw_triangle(self):
        canvas = self.canvas
        canvas.delete("triangle-overlay")
        if self.fft_panel.active.get() or not self.triangle.points or self.image_bounds is None:
            return
        vertices = [self._canvas_point(*point) for point in self.triangle.points]
        tags = ("triangle-overlay", "pannable")
        color = "#80eaff"
        if len(vertices) > 1:
            canvas.create_line(*vertices, fill=VIEWPORT, width=5, tags=tags)
            canvas.create_line(*vertices, fill=color, width=2, tags=tags)
        for letter, (px, py) in zip(POINT_LABELS, vertices):
            canvas.create_oval(px - 5, py - 5, px + 5, py + 5, fill=color, outline=VIEWPORT, width=2, tags=tags)
            canvas.create_text(px + 10, py - 8, text=letter, fill=color, anchor="sw",
                               font=(FONT, 10, "bold"), tags=tags)

    def _draw_cross_section(self):
        canvas, section = self.canvas, self.cross_section
        canvas.delete("cross-section-overlay")
        if self.fft_panel.active.get() or self.image_bounds is None or self.analyze.master.select() != str(self.analyze):
            return
        points = section.points
        if section.drag_start is not None:
            points = [section.drag_start]
            if section.drag_end is not None and section.drag_end != section.drag_start:
                points.append(section.drag_end)
        vertices = [self._canvas_point(*point) for point in points]
        tags = ("cross-section-overlay", "pannable")
        color = "#ffca73"
        if len(vertices) == 2:
            canvas.create_line(*vertices, fill=VIEWPORT, width=5, tags=tags)
            canvas.create_line(*vertices, fill=color, width=2, tags=tags)
        for x, y in vertices:
            canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=color, outline=VIEWPORT, width=2, tags=tags)
        if len(vertices) == 2:
            (x, y), (end_x, end_y) = vertices
            dx, dy = end_x - x, end_y - y
            scale = min(1, hypot(dx, dy) / 22)
            canvas.create_line(x, y, x + .6 * dx, y + .6 * dy, fill=color, width=2,
                               arrow=tk.LAST, arrowshape=(7 * scale, 10 * scale, 4 * scale), tags=tags)

    def _clear_tiles(self):
        self.canvas.delete("scan-image")
        self.photo_tiles.clear()

    def _place_image(self, width: int, height: int, cw: int, ch: int):
        """Move the current raster and fill newly visible tiles at the same pixel scale."""
        canvas = self.canvas
        # Round half pixels consistently so a one-pixel pointer move is always a one-pixel image move.
        x = floor((cw - width) / 2 + self.pan[0] + 0.5)
        y = floor((ch - height) / 2 + self.pan[1] + 0.5)
        if self.image_bounds is not None:
            old_x, old_y, _, _ = self.image_bounds
            if (x, y) != (old_x, old_y):
                canvas.move("pannable", x - old_x, y - old_y)
        self.image_bounds = x, y, width, height

        # Tile coordinates are relative to the full scaled image, so sampling stays aligned during pan.
        left, top = max(0, -x), max(0, -y)
        right, bottom = min(width, cw - x), min(height, ch - y)
        if left >= right or top >= bottom:
            return
        columns = range(left // TILE_SIZE, (right - 1) // TILE_SIZE + 1)
        rows = range(top // TILE_SIZE, (bottom - 1) // TILE_SIZE + 1)
        added_tiles = False
        fft_active = self.fft_panel.active.get()
        columns_in_scan, rows_in_scan = self.scan.width, self.scan.height
        for row in rows:
            for column in columns:
                key = column, row
                if key in self.photo_tiles:
                    self.photo_tiles.move_to_end(key)
                    continue
                tx, ty = column * TILE_SIZE, row * TILE_SIZE
                clip = tx, ty, min(tx + TILE_SIZE, width), min(ty + TILE_SIZE, height)
                if fft_active:
                    raster = display_spectrum_ppm(
                        self.values, self.rgb, columns_in_scan, rows_in_scan, width, height, clip)
                else:
                    raster = self.image_plane.tile_ppm(self.rgb, columns_in_scan, rows_in_scan, clip, VIEWPORT_RGB)
                photo = tk.PhotoImage(master=self.root, data=raster, format="PPM")
                item = canvas.create_image(x + tx, y + ty, image=photo, anchor="nw", tags=("scan-image", "pannable"))
                self.photo_tiles[key] = item, photo
                added_tiles = True

        if added_tiles:
            canvas.tag_lower("scan-image")
        cache_limit = len(columns) * len(rows) + EXTRA_CACHED_TILES
        while len(self.photo_tiles) > cache_limit:
            _, (item, _photo) = self.photo_tiles.popitem(last=False)
            canvas.delete(item)

    def _draw_histogram(self):
        canvas = self.histogram
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        top, bottom = HISTOGRAM_TOP, height - HISTOGRAM_FOOTER
        if not self.stats or width < 150 or height < 60:
            canvas.create_text(width / 2, height / 2, text="No data", fill=HISTOGRAM_LABEL, font=(FONT, 9))
            return
        stats = self.stats
        plot_height = bottom - top
        span = stats.maximum - stats.minimum
        divisions = (0, 0.25, 0.5, 0.75, 1)
        labels = [f"{(stats.minimum + span * fraction) / self.unit_factor:.5g}" for fraction in divisions]
        slider_right = HISTOGRAM_SLIDERS[-1][1] + HISTOGRAM_SLIDER_HIT_X
        label_width = max(self.histogram_tick_font.measure(label) for label in labels)
        label_x = max(102, slider_right + 5 + label_width)
        palette_left = label_x + 6
        palette_right = palette_left + HISTOGRAM_PALETTE_WIDTH
        bar_left, bar_right = palette_right + 8, width - 12
        for fraction, label in zip(divisions, labels):
            x = bar_left + fraction * (bar_right - bar_left)
            y = bottom - fraction * plot_height
            canvas.create_line(x, top, x, bottom, fill=HISTOGRAM_GRID, tags="hist-grid")
            canvas.create_line(bar_left, y, bar_right, y, fill=HISTOGRAM_GRID, tags="hist-grid")
            canvas.create_text(label_x, y, text=label, fill=HISTOGRAM_LABEL, anchor="e",
                               font=self.histogram_tick_font)
            canvas.create_line(bar_left - 6, y, bar_left - 3, y, fill=HISTOGRAM_LABEL)
        low, high = self.color_limits
        colors = palette_colors(self.palette.get())
        for y in range(top, bottom):
            value = stats.maximum - span * (y - top) / (plot_height - 1)
            fraction = (min(high, max(low, value)) - low) / (high - low)
            color = colors[round(255 * fraction)].hex()
            canvas.create_line(palette_left, y, palette_right, y, fill=f"#{color}")
        bin_height = plot_height / len(stats.bins)
        peak = max(stats.bins)
        for index, count in enumerate(stats.bins):
            y = bottom - index * bin_height
            if count:
                canvas.create_rectangle(bar_left, y - bin_height, bar_left + (bar_right - bar_left) * count / peak,
                                        y, fill=LAVENDER, outline="", tags="hist-bars")
        for (name, x, color), value in zip(HISTOGRAM_SLIDERS, self.color_limits):
            y = self._histogram_limit_y(value, bottom)
            canvas.create_line(x, top, x, bottom, fill="#897897", width=2, capstyle=tk.ROUND)
            canvas.create_oval(x - 8, y - 6, x + 8, y + 6, fill=color, outline="",
                               tags=f"hist-{name}-handle")
            canvas.create_line(x - 3, y, x + 3, y, fill=VIEWPORT, capstyle=tk.ROUND)
            canvas.create_text(x, height - 13, text=name[0].upper(), fill=color, font=(MONO, 8, "bold"))
            if stats.minimum <= value <= stats.maximum:
                canvas.create_line(palette_left, y, bar_right, y, fill=VIEWPORT, width=4, dash=(5, 4))
                canvas.create_line(palette_left, y, bar_right, y, fill=color, width=2, dash=(5, 4),
                                   tags=f"hist-{name}-line")
        canvas.create_text(bar_right, height - 13, text=f"Count {peak:,}", fill=HISTOGRAM_LABEL,
                           anchor="e", font=(MONO, 8))

    def _histogram_limit_y(self, value, bottom):
        stats = self.stats
        clipped = min(stats.maximum, max(stats.minimum, value))
        fraction = (clipped - stats.minimum) / (stats.maximum - stats.minimum)
        return bottom - fraction * (bottom - HISTOGRAM_TOP)

    def _histogram_slider_at(self, event):
        bottom = self.histogram.winfo_height() - HISTOGRAM_FOOTER
        if not self.stats or not HISTOGRAM_TOP - HISTOGRAM_SLIDER_HIT_Y <= event.y <= bottom + HISTOGRAM_SLIDER_HIT_Y:
            return None
        for index, (name, x, _color) in enumerate(HISTOGRAM_SLIDERS):
            if abs(event.x - x) <= HISTOGRAM_SLIDER_HIT_X and self.histogram.find_withtag(f"hist-{name}-handle"):
                return index
        return None

    def _histogram_hover(self, event):
        cursor = "sb_v_double_arrow" if self._histogram_slider_at(event) is not None else ""
        if self.histogram.cget("cursor") != cursor:
            self.histogram.configure(cursor=cursor)

    def _begin_histogram_drag(self, event):
        index = self._histogram_slider_at(event)
        if index is None:
            return
        bottom = self.histogram.winfo_height() - HISTOGRAM_FOOTER
        offset = event.y - self._histogram_limit_y(self.color_limits[index], bottom)
        if abs(offset) <= HISTOGRAM_SLIDER_HIT_Y:
            self.histogram_drag = index, offset
        else:
            self.histogram_drag = index, 0
            self._drag_histogram_limit(event)

    def _drag_histogram_limit(self, event):
        if self.histogram_drag is None:
            return
        index, offset = self.histogram_drag
        bottom = self.histogram.winfo_height() - HISTOGRAM_FOOTER
        plot_height = bottom - HISTOGRAM_TOP
        if plot_height <= 0:
            return
        stats = self.stats
        span = stats.maximum - stats.minimum
        fraction = min(1.0, max(0.0, (event.y - offset - HISTOGRAM_TOP) / plot_height))
        value = min(stats.maximum, max(stats.minimum, stats.maximum - fraction * span))
        # Leave room for both limits on the plot when the data range permits.
        gap = max(1e-300, span / plot_height)
        low, high = self.color_limits
        if index == 0:
            low = max(stats.minimum, min(value, high - gap))
        else:
            high = min(stats.maximum, max(value, low + gap))
        if (low, high) == self.color_limits or not (high - low >= 1e-300 and isfinite(high - low)):
            return
        self.color_limits = low, high
        self._sync_limits()
        self._draw_histogram()
        if self.recolor_job is None:
            self.recolor_job = self.root.after(35, self._render_scan_colors)

    def _end_histogram_drag(self, event):
        self.histogram_drag = None
        if self.recolor_job is not None:
            self._render_scan_colors()
        self._histogram_hover(event)

    def _fit(self):
        self.zoom, self.pan = 1.0, (0.0, 0.0)
        self.zoom_label.set("100%")
        self._draw_image()

    def _wheel(self, event):
        if event.delta:
            self._zoom_by(1.25 ** (event.delta / 120), (event.x, event.y))

    def _zoom_by(self, factor, anchor=None):
        if self.rgb is None:
            return
        next_zoom = max(0.25, min(16.0, self.zoom * factor))
        if anchor is not None:
            rx = anchor[0] - self.canvas.winfo_width() / 2
            ry = anchor[1] - self.canvas.winfo_height() / 2
            ratio = next_zoom / self.zoom
            self.pan = (rx - (rx - self.pan[0]) * ratio, ry - (ry - self.pan[1]) * ratio)
        self.zoom = next_zoom
        self.zoom_label.set(f"{self.zoom:.0%}")
        self._draw_image()

    def _begin_drag(self, event):
        if self.fft_panel.active.get():
            if not self.fft_panel.begin_drag(event.x, event.y) and self.image_bounds is not None:
                self.drag_point = event.x, event.y
                self.canvas.configure(cursor="fleur")
            self.coordinates.set("")
        elif self.cross_section.picking:
            self.cross_section.begin_line(self._pixel_at(event.x, event.y))
            self.coordinates.set("")
            self._draw_cross_section()
        elif self._begin_cross_section_drag(event.x, event.y):
            self.coordinates.set("")
        elif self.image_bounds is not None:
            self.drag_point = event.x, event.y
            self.pick_on_release = self.triangle.picking
            if not self.pick_on_release:
                self.canvas.configure(cursor="fleur")
            self.coordinates.set("")

    def _begin_cross_section_drag(self, x, y):
        section = self.cross_section
        if (self.image_bounds is None or len(section.points) != 2
                or self.analyze.master.select() != str(self.analyze)):
            return False
        (ax, ay), (bx, by) = (self._canvas_point(*point) for point in section.points)
        distances = (hypot(x - ax, y - ay), hypot(x - bx, y - by))
        endpoint = 0 if distances[0] <= distances[1] else 1
        if distances[endpoint] > 8:
            dx, dy = bx - ax, by - ay
            along = (x - ax) * dx + (y - ay) * dy
            if not 0 < along < dx * dx + dy * dy or abs((x - ax) * dy - (y - ay) * dx) > 6 * hypot(dx, dy):
                return False
            endpoint = None
        self.cross_section_drag = (x, y, tuple(section.points), endpoint)
        self.canvas.configure(cursor="fleur" if endpoint is None else "crosshair")
        return True

    def _move_drag(self, event):
        if self.fft_panel.move_drag(event.x, event.y):
            return
        section = self.cross_section
        if self.cross_section_drag is not None:
            if self.image_plane is not None:
                x, y, original, endpoint = self.cross_section_drag
                dc, dr = self.image_plane.source_delta(event.x - x, event.y - y, self.scan.width, self.scan.height)
                if section.move_line(original, endpoint, round(dc), round(dr)):
                    self._draw_cross_section()
            return
        if section.drag_start is not None:
            pixel = self._pixel_at(event.x, event.y)
            if pixel != section.drag_end:
                section.drag_end = pixel
                self._draw_cross_section()
            return

        if self.drag_point is not None and self.image_bounds is not None:
            x, y = self.drag_point
            if self.pick_on_release:
                if max(abs(event.x - x), abs(event.y - y)) < 4:
                    return
                self.pick_on_release = False
                self.canvas.configure(cursor="fleur")
            if (event.x, event.y) == (x, y):
                return
            self.drag_point = event.x, event.y
            px, py = self.pan
            self.pan = px + event.x - x, py + event.y - y
            _, _, width, height = self.image_bounds
            self._place_image(width, height, self.canvas.winfo_width(), self.canvas.winfo_height())
            if self.fft_panel.active.get():
                self.fft_panel.draw(self.image_bounds)

    def _end_drag(self, event):
        if self.fft_panel.finish_drag(event.x, event.y):
            self._show_pixel(event)
        elif self.cross_section_drag is not None:
            self._move_drag(event)
            self.cross_section_drag = None
            self._set_canvas_cursor()
            self._show_pixel(event)
        elif self.cross_section.picking:
            self.cross_section.finish_line(self._pixel_at(event.x, event.y))
            self._draw_cross_section()
            self._show_pixel(event)
        elif self.drag_point is not None:
            self._move_drag(event)
            self.drag_point = None
            if self.pick_on_release and self.triangle.picking:
                self.triangle.add_point(self._pixel_at(event.x, event.y))
            self.pick_on_release = False
            self._set_canvas_cursor()
            self._show_pixel(event)

    def _toggle_coordinates(self):
        self.coordinates.set("")
        self._draw_image()

    def _track_pointer(self, event):
        self.pointer_position = event.x, event.y
        self._draw_crosshair()

    def _leave_canvas(self, _event):
        self.pointer_position = None
        self._draw_crosshair()
        self.coordinates.set("")

    def _draw_crosshair(self):
        canvas = self.canvas
        if self.pointer_position is None or self.image_bounds is None or not self.show_coordinates.get():
            canvas.itemconfigure("scan-crosshair", state=tk.HIDDEN)
            return

        x, y = self.pointer_position
        if not (0 <= x < canvas.winfo_width() and 0 <= y < canvas.winfo_height()):
            canvas.itemconfigure("scan-crosshair", state=tk.HIDDEN)
            return

        left, top, width, height = self.image_bounds
        plane = self.image_plane
        cx, cy = left + width / 2, top + height / 2
        u, v = plane.unrotate(x - cx, y - cy)
        hw, hh = plane.width / 2, plane.height / 2
        if not (-hw <= u < hw and -hh <= v < hh):
            canvas.itemconfigure("scan-crosshair", state=tk.HIDDEN)
            return

        def vertex(scan_x, scan_y):
            dx, dy = plane.rotate(scan_x, scan_y)
            return cx + dx, cy + dy

        vertical, horizontal = self.crosshair_lines
        canvas.coords(vertical, *vertex(u, -hh), *vertex(u, hh))
        canvas.coords(horizontal, *vertex(-hw, v), *vertex(hw, v))
        canvas.itemconfigure("scan-crosshair", state=tk.NORMAL)

    def _pixel_at(self, x, y):
        if self.image_bounds is None:
            return None
        left, top, width, height = self.image_bounds
        if not (left <= x < left + width and top <= y < top + height):
            return None
        if self.fft_panel.active.get():
            return spectrum_source_pixel(self.values, self.scan.width, self.scan.height,
                                         width, height, x - left, y - top)
        return self.image_plane.source_pixel(x - left, y - top, self.scan.width, self.scan.height)

    def _show_pixel(self, event):
        self._track_pointer(event)
        self.coordinates.set("")
        if (self.drag_point is not None or self.cross_section_drag is not None
                or self.fft_panel.drag is not None or not self.show_coordinates.get()):
            return
        pixel = self._pixel_at(event.x, event.y)
        if pixel is None:
            return
        scan = self.scan
        col, row = pixel
        value = self.values[row * scan.width + col]
        if self.fft_panel.active.get():
            fx, fy = col - scan.width // 2, scan.height // 2 - row
            if scan.width_m is not None:
                fx, fy = (fx / self.scan_plane.width / 1e9, fy / self.scan_plane.height / 1e9)
                position = f"fx {fx:.4g}   fy {fy:.4g} nm⁻¹"
            else:
                position = f"fx {fx / scan.width:.4g}   fy {fy / scan.height:.4g} cycles/px"
        elif scan.width_m is not None:
            u, v = self.display_plane.physical_point((col + 0.5) / scan.width, (row + 0.5) / scan.height)
            position = f"X {quantity(u, 'm')}   Y {quantity(v, 'm')}"
        else:
            position = f"Column {col + 1}   Row {row + 1}"
        reading = f"{value / self.unit_factor:.5g} {self.display_unit}".strip() if isfinite(value) else "No value"
        self.coordinates.set(f"{position}   ·   {reading}")

    def _export(self):
        if self.rgb is None:
            return
        scan = self.scan
        suffix = "_fft" if self.fft_panel.active.get() else ""
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".png",
                                             initialfile=f"{scan.path.stem}{suffix}.png", filetypes=[("PNG image", "*.png")])
        if path:
            try:
                image = tk.PhotoImage(master=self.root, data=ppm(scan.width, scan.height, self.rgb), format="PPM")
                png = image.tk.call(image.name, "data", "-format", "png")
                Path(path).write_bytes(png)
            except (OSError, tk.TclError) as error:
                messagebox.showerror("Image export failed", str(error), parent=self.root)
            else:
                self.status.set(f"Exported {Path(path).name}   ·   {scan.width} × {scan.height} px")


def main():
    root = tk.Tk()
    ScanViewer(root)
    root.mainloop()

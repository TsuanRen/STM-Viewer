"""Paper, ink, and hand-drawn accents for the Tkinter workspace."""

import tkinter as tk
from math import isqrt
from tkinter import ttk
from tkinter.font import families


BACKGROUND = "#f1e5d4"
PANEL = "#fffaf0"
FIELD = "#f8f0e4"
BORDER = "#d3c0b8"
TEXT = "#3d3047"
MUTED = "#6a586e"
ACCENT = "#a44b46"
ACCENT_TINT = "#f8c2ae"
MINT = "#c7e5d7"
HONEY = "#f9df9d"
LAVENDER = "#e6dbf3"
INK = "#63506d"
VIEWPORT = "#2b2639"
VIEWPORT_MUTED = "#e0d4e8"
FONT = "Trebuchet MS"
MONO = "Consolas"


def _rounded_fill(image, box, radius, color):
    left, top, right, bottom = box
    for y in range(top, bottom):
        rise = max(top + radius - y, y - (bottom - radius - 1), 0)
        inset = radius - isqrt(radius * radius - rise * rise)
        image.put(color, to=(left + inset, y, right - inset, y + 1))


def _paper_image(root, fill, edge, shadow, *, pressed=False):
    """Make a stretchable rounded surface with a small offset ink shadow."""
    image = tk.PhotoImage(master=root, width=26, height=26)
    _rounded_fill(image, (2, 3, 26, 26), 7, shadow)
    offset = 2 if pressed else 0
    _rounded_fill(image, (offset, offset, 24 + offset, 23 + offset), 7, edge)
    _rounded_fill(image, (1 + offset, 1 + offset, 23 + offset, 22 + offset), 6, fill)
    return image


def _configure_paper_elements(root, style):
    images = []

    def add_surface(name, fill, active, pressed):
        states = (
            ("disabled", FIELD, BORDER, BORDER),
            ("pressed", pressed, INK, INK),
            ("active", active, INK, INK),
            ("", fill, INK, INK),
        )
        variants = []
        for state, face, edge, shadow in states:
            image = _paper_image(root, face, edge, shadow, pressed=state == "pressed")
            images.append(image)
            variants.append((state, image))
        style.element_create(name, "image", variants[-1][1], *variants[:-1], border=10, sticky="nswe")

    card = _paper_image(root, PANEL, INK, "#d7bfb5")
    images.append(card)
    style.element_create("Sketch.Card.border", "image", card, border=10, sticky="nswe")
    style.layout("Card.TFrame", [("Sketch.Card.border", {"sticky": "nswe"})])

    add_surface("Sketch.Button.border", HONEY, "#ffedb8", "#edc982")
    add_surface("Sketch.Accent.border", ACCENT_TINT, "#ffd2bd", "#efa98f")
    contents = style.layout("TButton")[0][1]["children"]
    for name, element in (("TButton", "Sketch.Button.border"), ("Accent.TButton", "Sketch.Accent.border")):
        style.layout(name, [(element, {"sticky": "nswe"}), *contents])
    root.sketch_theme_images = images


def configure_theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    _configure_paper_elements(root, style)
    heading_font = "Segoe Print" if "Segoe Print" in families(root) else FONT

    style.configure("TFrame", background=PANEL)
    style.configure("Shell.TFrame", background=BACKGROUND)
    style.configure("Card.TFrame", background=BACKGROUND)
    style.configure("Inset.TFrame", background=PANEL, borderwidth=1, relief="solid",
                    bordercolor=BORDER, lightcolor=FIELD, darkcolor=BORDER)
    style.configure("TLabel", background=PANEL, foreground=TEXT, font=(FONT, 10))
    style.configure("Heading.TLabel", font=(heading_font, 11, "bold"))
    style.configure("Small.TLabel", foreground=MUTED, font=(FONT, 9))
    style.configure("Field.TLabel", foreground=MUTED, font=(FONT, 9, "bold"))
    style.configure("Status.TLabel", background=BACKGROUND, foreground=MUTED, font=(FONT, 9))
    style.configure("Readout.TLabel", background=BACKGROUND, foreground=TEXT, font=(MONO, 10), padding=(0, 3))
    style.configure("Zoom.TLabel", background=LAVENDER, foreground=TEXT, font=(MONO, 10), padding=(4, 5))
    style.configure("Result.TLabel", background=FIELD, foreground=TEXT, font=(MONO, 10), padding=(8, 5))

    style.configure("TButton", background=PANEL, foreground=TEXT, padding=(10, 6, 12, 8), focuscolor=INK,
                    font=(FONT, 9, "bold"))
    style.map("TButton", foreground=[("disabled", MUTED)])
    style.configure("Zoom.TButton", padding=(3, 3, 5, 5), font=(FONT, 11, "bold"))
    for name in ("Compact.TButton", "Compact.Accent.TButton"):
        style.configure(name, padding=(8, 4, 10, 6))

    style.configure("ViewSwitch.Toolbutton", background=FIELD, foreground=TEXT, anchor="center",
                    font=(FONT, 9, "bold"), padding=(7, 4), relief="flat", borderwidth=1,
                    bordercolor=BORDER, lightcolor=FIELD, darkcolor=BORDER, focuscolor=INK)
    style.map("ViewSwitch.Toolbutton",
              background=[("disabled", FIELD), ("selected", MINT), ("active", HONEY)],
              foreground=[("disabled", MUTED)],
              bordercolor=[("focus", INK), ("selected", INK)])

    style.configure("TEntry", padding=(7, 5), font=(FONT, 10))
    style.configure("Compact.TEntry", padding=(7, 3))
    style.configure("TCombobox", padding=(7, 5), arrowsize=13, arrowcolor=MUTED, font=(FONT, 10))
    for name in ("TEntry", "TCombobox"):
        style.configure(name, foreground=TEXT, fieldbackground=FIELD, background=FIELD, bordercolor=BORDER,
                        lightcolor=FIELD, darkcolor=FIELD, insertcolor=TEXT)
        style.map(name, fieldbackground=[("disabled", BACKGROUND), ("readonly", FIELD)],
                  foreground=[("disabled", MUTED), ("readonly", TEXT)],
                  bordercolor=[("focus", ACCENT), ("active", INK)])
    style.map("TCombobox", selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", MINT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)

    style.configure("TCheckbutton", background=PANEL, foreground=TEXT, font=(FONT, 9),
                    indicatorbackground=FIELD, indicatormargin=(0, 0, 7, 0), indicatorforeground=TEXT,
                    bordercolor=INK, lightcolor=FIELD, darkcolor=FIELD, focuscolor=INK)
    style.map("TCheckbutton", indicatorbackground=[("disabled", FIELD), ("selected", MINT), ("active", HONEY)],
              foreground=[("disabled", MUTED)])
    style.configure("TSeparator", background=BORDER, bordercolor=BORDER)
    style.configure("Vertical.TScrollbar", background=LAVENDER, troughcolor=FIELD, bordercolor=FIELD,
                    lightcolor=LAVENDER, darkcolor=LAVENDER, arrowcolor=MUTED, arrowsize=11, borderwidth=0, gripcount=0)
    style.map("Vertical.TScrollbar", background=[("active", ACCENT_TINT)])

    style.configure("TNotebook", background=PANEL, bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL,
                    borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=FIELD, bordercolor=BORDER, lightcolor=FIELD, darkcolor=FIELD,
                    padding=(11, 6), font=(FONT, 9, "bold"), foreground=MUTED)
    style.map("TNotebook.Tab", background=[("selected", LAVENDER), ("active", HONEY)],
              foreground=[("selected", TEXT)],
              lightcolor=[("selected", LAVENDER)], darkcolor=[("selected", LAVENDER)],
              bordercolor=[("selected", INK)], expand=[("selected", (0, 0, 0, 0))])
    style.configure("Inner.TNotebook.Tab", font=(FONT, 9), padding=(10, 4))

    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=28,
                    bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL, borderwidth=0, font=(FONT, 9))
    style.configure("Treeview.Heading", background=FIELD, foreground=MUTED, borderwidth=0,
                    relief="flat", padding=(6, 5), font=(FONT, 9, "bold"))
    style.map("Treeview.Heading", background=[("active", HONEY)])
    style.map("Treeview", background=[("selected", MINT)], foreground=[("selected", TEXT)])
    style.configure("ScanList.Treeview", rowheight=28, font=(FONT, 10))


def heading(parent, symbol, *, text=None, textvariable=None):
    frame = ttk.Frame(parent)
    mark = tk.Canvas(frame, width=27, height=27, background=PANEL, highlightthickness=0)
    mark.pack(side="left", padx=(0, 6))
    fill, strokes = {
        "folder": (HONEY, ((6, 18, 6, 10, 12, 10, 14, 12, 21, 12, 20, 18, 6, 18),)),
        "scan": (LAVENDER, ((7, 17, 11, 13, 14, 15, 19, 9), (8, 20, 20, 20))),
        "settings": (MINT, ((7, 10, 20, 10), (10, 7, 10, 13), (7, 17, 20, 17), (16, 14, 16, 20))),
        "levels": (ACCENT_TINT, ((7, 19, 7, 15), (11, 19, 11, 10), (15, 19, 15, 7), (19, 19, 19, 13))),
    }[symbol]
    mark.create_oval(2, 3, 26, 26, fill=BORDER, outline="")
    mark.create_oval(1, 1, 24, 24, fill=fill, outline=INK, width=1)
    for stroke in strokes:
        mark.create_line(stroke, fill=TEXT, width=1.5, capstyle=tk.ROUND, joinstyle=tk.ROUND)
    ttk.Label(frame, text=text, textvariable=textvariable, style="Heading.TLabel",
              width=1 if symbol == "scan" else 0).pack(side="left", fill="x", expand=True)
    return frame


def draw_scan_mark(canvas, x, y, *, tags=()):
    """Draw a tiny probe and sample in the empty viewport."""
    canvas.create_oval(x - 34, y - 34, x + 34, y + 34, fill="#3a304a", outline="#725d88", tags=tags)
    canvas.create_polygon(x - 22, y + 12, x + 6, y + 8, x + 22, y + 15, x - 6, y + 21,
                          fill=LAVENDER, outline=INK, width=2, tags=tags)
    canvas.create_line(x - 14, y - 19, x + 11, y - 19, x + 1, y - 5, x, y + 3,
                       fill=MINT, width=3, capstyle=tk.ROUND, joinstyle=tk.ROUND, tags=tags)
    canvas.create_line(x + 19, y - 8, x + 19, y + 2, fill=HONEY, width=2, capstyle=tk.ROUND, tags=tags)
    canvas.create_line(x + 14, y - 3, x + 24, y - 3, fill=HONEY, width=2, capstyle=tk.ROUND, tags=tags)

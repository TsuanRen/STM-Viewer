"""Analyze controls and canvas editing for FFT masks."""

import tkinter as tk
from dataclasses import dataclass, field
from tkinter import ttk

from ..core.scan_fft import FrequencyMask
from .ui_theme import VIEWPORT


@dataclass
class MaskHistory:
    masks: tuple[FrequencyMask, ...] = ()
    undo: list[tuple[FrequencyMask, ...]] = field(default_factory=list)


@dataclass
class MaskDrag:
    start: tuple[float, float]
    original: FrequencyMask | None = None
    anchor: tuple[float, float] | None = None


class FFTPanel(ttk.Frame):
    def __init__(self, parent, canvas, on_view_changed, on_masks_changed):
        super().__init__(parent, padding=(4, 10, 4, 8))
        self.canvas = canvas
        self.on_view_changed = on_view_changed
        self.on_masks_changed = on_masks_changed
        self.active = tk.BooleanVar(self)
        self._view_active = False
        self.enabled = tk.BooleanVar(self, True)
        self.hint = tk.StringVar(self)
        self.histories = {}
        self.history = None
        self.available = False
        self.bounds = None
        self.shape = self.selected = self.drag = self.preview = None

        view_switch = ttk.Frame(self)
        view_switch.grid(row=0, column=0, sticky="w")
        options = dict(variable=self.active, command=self._select_view, style="ViewSwitch.Toolbutton", width=5)
        self.scan_button = ttk.Radiobutton(view_switch, text="Scan", value=0, **options)
        self.scan_button.grid(row=0, column=0)
        self.fft_button = ttk.Radiobutton(view_switch, text="FFT", value=1, **options)
        self.fft_button.grid(row=0, column=1)
        self.mask_button = ttk.Checkbutton(self, text="MASK", variable=self.enabled, command=self._toggle_masks)
        self.mask_button.grid(row=0, column=1, sticky="w", padx=(10, 0))

        self.shapes = ttk.Frame(self)
        self.shapes.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        for column, shape in enumerate(("ellipse", "rectangle")):
            ttk.Button(self.shapes, text=shape.title(), style="Compact.TButton", width=0,
                       command=lambda shape=shape: self._choose_shape(shape)).grid(
                           row=0, column=column, padx=(0, 6))
        self.undo_button = ttk.Button(self, text="Undo", style="Compact.TButton", width=0, command=self._undo)
        self.undo_button.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.clear_button = ttk.Button(self, text="Clear masks", style="Compact.TButton", width=0,
                                       command=self._clear)
        self.clear_button.grid(row=2, column=1, sticky="w", padx=(6, 0), pady=(6, 0))
        self.hint_label = ttk.Label(self, textvariable=self.hint, style="Small.TLabel", wraplength=248)
        self.hint_label.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.sync()

    @property
    def applied_masks(self):
        return self.history.masks if self.history is not None and self.enabled.get() else ()

    def set_context(self, key, available):
        self.history = self.histories.setdefault(key, MaskHistory()) if key is not None else None
        self.available = available
        if not available:
            self.active.set(False)
            self._view_active = False
        self.cancel()

    def reset(self):
        self.histories.clear()
        self.enabled.set(True)

    def sync(self):
        has_masks = self.history is not None and bool(self.history.masks)
        has_undo = self.history is not None and bool(self.history.undo)
        for button, usable in ((self.scan_button, self.available), (self.fft_button, self.available),
                               (self.mask_button, self.available and (self.active.get() or has_masks)),
                               (self.clear_button, has_masks), (self.undo_button, has_undo)):
            button.state(("!disabled",) if usable else ("disabled",))
        if self.active.get():
            self.shapes.grid()
            self.hint_label.grid()
            for button in self.shapes.winfo_children():
                button.state(("!disabled",) if self.enabled.get() else ("disabled",))
        else:
            self.shapes.grid_remove()
            self.hint_label.grid_remove()
        if not self.enabled.get():
            hint = "Turn on MASK to edit and apply masks."
        elif self.shape:
            hint = f"Drag on the FFT to draw a {self.shape}."
        elif self.selected is not None:
            hint = "Drag the mask to move it or a corner to resize it."
        else:
            hint = "Choose a shape to draw a mask."
        self.hint.set(hint)

    def _select_view(self):
        active = self.active.get()
        if active != self._view_active:
            self._view_active = active
            self.on_view_changed()

    def _choose_shape(self, shape):
        self.cancel()
        self.shape = shape
        self.canvas.focus_set()
        self.canvas.configure(cursor="crosshair")
        self.sync()

    def _toggle_masks(self):
        self.cancel()
        self.on_masks_changed()

    def _commit(self, masks):
        if masks != self.history.masks:
            self.history.undo.append(self.history.masks)
            self.history.masks = masks
            self.on_masks_changed()
        self.sync()

    def _clear(self):
        self.cancel()
        self._commit(())

    def _undo(self):
        self.cancel()
        self.history.masks = self.history.undo.pop()
        self.on_masks_changed()
        self.sync()

    def cancel(self):
        was_editing = self.shape is not None or self.drag is not None
        self.shape = self.selected = self.drag = self.preview = None
        if was_editing:
            self.canvas.configure(cursor="")
        self.sync()
        self.draw(self.bounds)

    def draw(self, bounds):
        self.bounds = bounds
        self.canvas.delete("fft-masks")
        if bounds is None or not self.active.get() or not self.enabled.get() or self.history is None:
            return
        for index, mask in enumerate(self.history.masks):
            if index == self.selected and self.preview is not None:
                mask = self.preview
            self._draw_mask(mask, index == self.selected)
        if self.selected is None and self.preview is not None:
            self._draw_mask(self.preview, True)

    def _draw_mask(self, mask, selected):
        x0, y0 = self._canvas_point(mask.left, mask.top)
        x1, y1 = self._canvas_point(mask.right, mask.bottom)
        color = "#80eaff" if selected else "#d5dfed"
        shape = self.canvas.create_oval if mask.shape == "ellipse" else self.canvas.create_rectangle
        shape(x0, y0, x1, y1, outline=VIEWPORT, width=4, tags="fft-masks")
        shape(x0, y0, x1, y1, outline=color, width=2, tags="fft-masks")
        if selected:
            handle = min(4, (x1 - x0) / 3, (y1 - y0) / 3)
            for x in (x0, x1):
                for y in (y0, y1):
                    self.canvas.create_rectangle(x - handle, y - handle, x + handle, y + handle,
                                                 fill=color, outline=VIEWPORT, tags="fft-masks")

    def _canvas_point(self, x, y):
        left, top, width, height = self.bounds
        return left + width * x, top + height * y

    def _mask_point(self, x, y):
        left, top, width, height = self.bounds
        return (x - left) / width, (y - top) / height

    def begin_drag(self, x, y):
        if self.bounds is None or not self.enabled.get():
            return False
        u, v = self._mask_point(x, y)
        masks = self.history.masks
        if self.shape is not None and 0 <= u <= 1 and 0 <= v <= 1:
            self.drag = MaskDrag((u, v), anchor=(u, v))
        elif self.selected is not None:
            mask = masks[self.selected]
            _, _, width, height = self.bounds
            hit_x = min(6, (mask.right - mask.left) * width / 3)
            hit_y = min(6, (mask.bottom - mask.top) * height / 3)
            for corner_x, far_x in ((mask.left, mask.right), (mask.right, mask.left)):
                for corner_y, far_y in ((mask.top, mask.bottom), (mask.bottom, mask.top)):
                    cx, cy = self._canvas_point(corner_x, corner_y)
                    if abs(x - cx) <= hit_x and abs(y - cy) <= hit_y:
                        self.drag = MaskDrag((u, v), mask, (far_x, far_y))
                        break
                if self.drag is not None:
                    break
        if self.drag is None:
            self.selected = next((i for i in range(len(masks) - 1, -1, -1) if masks[i].contains(u, v)), None)
            if self.selected is not None:
                self.drag = MaskDrag((u, v), masks[self.selected])
        self.sync()
        self.draw(self.bounds)
        if self.drag is not None:
            self.canvas.focus_set()
            self.canvas.configure(cursor="crosshair" if self.drag.anchor is not None else "fleur")
        return self.drag is not None

    def move_drag(self, x, y):
        if self.drag is None:
            return False
        u, v = self._mask_point(x, y)
        original = self.drag.original
        if self.drag.anchor is not None:
            ax, ay = self.drag.anchor
            if original is not None:
                ox = original.right if ax == original.left else original.left
                oy = original.bottom if ay == original.top else original.top
                u = ox + (u - self.drag.start[0])
                v = oy + (v - self.drag.start[1])
            left, right = sorted((ax, min(1, max(0, u))))
            top, bottom = sorted((ay, min(1, max(0, v))))
            self.preview = FrequencyMask(original.shape if original else self.shape, left, top, right, bottom)
        else:
            left, top, right, bottom = original.bounds
            dx = min(1 - right, max(-left, u - self.drag.start[0]))
            dy = min(1 - bottom, max(-top, v - self.drag.start[1]))
            self.preview = FrequencyMask(original.shape, left + dx, top + dy, right + dx, bottom + dy)
        self.draw(self.bounds)
        return True

    def finish_drag(self, x, y):
        if not self.move_drag(x, y):
            return False
        mask = self.preview
        moving = self.drag.anchor is None
        self.drag = self.preview = None
        masks = self.history.masks
        _, _, width, height = self.bounds
        large_enough = (mask.right - mask.left >= min(3 / width, 1)
                        and mask.bottom - mask.top >= min(3 / height, 1))
        if moving or large_enough:
            if self.selected is None:
                self.selected = len(masks)
                masks += (mask,)
                self.shape = None
            else:
                index = self.selected
                masks = masks[:index] + (mask,) + masks[index + 1:]
            self._commit(masks)
        self.canvas.configure(cursor="crosshair" if self.shape else "")
        self.draw(self.bounds)
        return True

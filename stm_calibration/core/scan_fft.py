"""Centered two-dimensional FFT and frequency rejection for real scan rasters."""

from array import array
from cmath import exp
from dataclasses import dataclass
from functools import lru_cache
from math import ceil, floor, isfinite, log10, pi, tau


@dataclass(frozen=True)
class FrequencyMask:
    shape: str
    left: float
    top: float
    right: float
    bottom: float

    @property
    def bounds(self):
        return self.left, self.top, self.right, self.bottom

    def contains(self, x, y):
        if not (self.left <= x <= self.right and self.top <= y <= self.bottom):
            return False
        if self.shape == "rectangle":
            return True
        dx = 2 * (x - self.left) / (self.right - self.left) - 1
        dy = 2 * (y - self.top) / (self.bottom - self.top) - 1
        return dx * dx + dy * dy <= 1


@lru_cache(maxsize=16)
def _radix_plan(size):
    order = [0] * size
    for index in range(1, size):
        order[index] = (order[index // 2] // 2) + (index % 2) * (size // 2)
    roots = tuple(exp(-1j * tau * index / size) for index in range(size // 2))
    return order, roots


def _radix_fft(values):
    size = len(values)
    order, roots = _radix_plan(size)
    result = [values[index] for index in order]
    half = 1
    while half < size:
        step = size // (2 * half)
        for start in range(0, size, 2 * half):
            for offset in range(half):
                index = start + offset
                even = result[index]
                odd = roots[offset * step] * result[index + half]
                result[index], result[index + half] = even + odd, even - odd
        half *= 2
    return result


@lru_cache(maxsize=16)
def _bluestein_plan(size):
    # Convert the exact-length DFT to a convolution on a power-of-two grid.
    length = 1 << (2 * size - 2).bit_length()
    chirp = tuple(exp(-1j * pi * (index * index % (2 * size)) / size) for index in range(size))
    kernel = [0j] * length
    kernel[0] = 1
    for index in range(1, size):
        kernel[index] = kernel[-index] = chirp[index].conjugate()
    return chirp, _radix_fft(kernel)


def _fft(values):
    size = len(values)
    if not size & (size - 1):
        return _radix_fft(values)
    chirp, kernel = _bluestein_plan(size)
    samples = [value * phase for value, phase in zip(values, chirp)]
    samples.extend([0j] * (len(kernel) - size))
    product = [(value * weight).conjugate() for value, weight in zip(_radix_fft(samples), kernel)]
    return [value.conjugate() * phase / len(kernel) for value, phase in zip(_radix_fft(product), chirp)]


def _fft2(values, width, height):
    rows = [_fft(values[start:start + width]) for start in range(0, width * height, width)]
    columns = [_fft(column) for column in zip(*rows)]
    return [value for row in zip(*columns) for value in row]


class ScanFFT:
    floor_db = -120.0

    def __init__(self, values, width, height):
        self.width, self.height = width, height
        self.original = values
        finite = [value for value in values if isfinite(value)]
        fill = sum(finite) / len(finite) if finite else 0.0
        self.coefficients = _fft2([value if isfinite(value) else fill for value in values], width, height)
        peak = max(map(abs, self.coefficients)) or 1
        floor_ratio = 10 ** (self.floor_db / 20)
        rows = [((row - height // 2) % height) * width for row in range(height)]
        columns = [(col - width // 2) % width for col in range(width)]
        self.amplitudes = array("d", (
            20 * log10(max(floor_ratio, abs(self.coefficients[row + col]) / peak))
            for row in rows for col in columns
        ))
        self.masks = ()
        self.blocked = set()
        self.filtered = None

    def set_masks(self, masks):
        if masks == self.masks:
            return
        self.masks = masks
        self.filtered = None
        blocked = set()
        width, height = self.width, self.height
        for mask in masks:
            left, top, right, bottom = mask.bounds
            for row in range(ceil(top * height - .5), floor(bottom * height - .5) + 1):
                y = (row + .5) / height
                # Reflect about the shifted DC bin and wrap the even-size Nyquist edges.
                partner_row = (2 * (height // 2) - row) % height
                for col in range(ceil(left * width - .5), floor(right * width - .5) + 1):
                    if mask.contains((col + .5) / width, y):
                        partner_col = (2 * (width // 2) - col) % width
                        blocked.add(row * width + col)
                        blocked.add(partner_row * width + partner_col)
        self.blocked = blocked

    def display_values(self):
        if not self.blocked:
            return self.amplitudes
        values = self.amplitudes[:]
        for index in self.blocked:
            values[index] = self.floor_db
        return values

    def reconstruct(self):
        if not self.blocked:
            return self.original
        if self.filtered is not None:
            return self.filtered
        coefficients = [value.conjugate() for value in self.coefficients]
        width, height = self.width, self.height
        for index in self.blocked:
            row, col = divmod(index, width)
            coefficients[((row - height // 2) % height) * width + (col - width // 2) % width] = 0j
        size = len(coefficients)
        self.filtered = array("d", (value.real / size if isfinite(source) else source
                                    for value, source in zip(_fft2(coefficients, width, height), self.original)))
        return self.filtered

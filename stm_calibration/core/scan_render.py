"""Processing and display helpers for scan images."""

from array import array
from dataclasses import dataclass
from math import ceil, floor, isfinite, log10


SURFACE_FITS = {"Plane fit": 3, "Paraboloid fit": 6}
PROCESSING = ("Raw", "Line mean", "Line fit", *SURFACE_FITS)
PALETTES = {
    "Thermal": ((13, 8, 24), (98, 16, 47), (202, 42, 28), (252, 122, 18), (254, 209, 60), (255, 250, 198)),
    "Gray": ((13, 19, 24), (249, 251, 255)),
    "Ocean": ((14, 18, 44), (30, 60, 110), (27, 122, 154), (80, 190, 175), (229, 250, 205)),
}
SI_PREFIXES = {-12: "p", -9: "n", -6: "µ", -3: "m", 0: "", 3: "k", 6: "M", 9: "G"}
MISSING_RGB = bytes((40, 47, 62))


@dataclass
class Distribution:
    minimum: float
    maximum: float
    low: float
    high: float
    bins: list[int]


def process_values(values, width: int, method: str):
    if method == "Raw":
        return values
    if method in SURFACE_FITS:
        return _subtract_surface(values, width, SURFACE_FITS[method])
    result = array("d", values)
    for start in range(0, len(values), width):
        points = [(x, value) for x, value in enumerate(values[start:start + width]) if isfinite(value)]
        if not points:
            continue
        mean_z = sum(value for _, value in points) / len(points)
        mean_x = sum(x for x, _ in points) / len(points)
        slope = 0.0
        if method == "Line fit" and len(points) > 1:
            slope = (sum((x - mean_x) * (value - mean_z) for x, value in points)
                     / sum((x - mean_x) ** 2 for x, _ in points))
        for x, value in points:
            result[start + x] = (value - mean_z) - slope * (x - mean_x)
    return result


def _surface_coordinates(size):
    return tuple((2 * index - (size - 1)) / max(1, size - 1) for index in range(size))


def _surface_terms(x, y, term_count):
    if term_count == 3:
        return 1.0, x, y
    return 1.0, x, y, x * x, x * y, y * y


def _subtract_surface(values, width, term_count):
    """Fit the whole raster by least squares and subtract the fitted background."""
    x_coordinates = _surface_coordinates(width)
    y_coordinates = _surface_coordinates(len(values) // width)
    # Accumulate the normal equations on scaled coordinates using finite pixels only.
    system = [[0.0] * (term_count + 1) for _ in range(term_count)]
    for row, y in enumerate(y_coordinates):
        start = row * width
        for col, x in enumerate(x_coordinates):
            value = values[start + col]
            if not isfinite(value):
                continue
            terms = _surface_terms(x, y, term_count)
            for i, term in enumerate(terms):
                equation = system[i]
                for j in range(i, term_count):
                    equation[j] += term * terms[j]
                equation[-1] += term * value
    for i, equation in enumerate(system):
        for j in range(i):
            equation[j] = system[j][i]
    coefficients = _solve_surface(system)

    result = array("d", values)
    for row, y in enumerate(y_coordinates):
        start = row * width
        for col, x in enumerate(x_coordinates):
            index = start + col
            if isfinite(result[index]):
                terms = _surface_terms(x, y, term_count)
                result[index] -= sum(coefficient * term for coefficient, term in zip(coefficients, terms))
    return result


def _solve_surface(system):
    size = len(system)
    tolerance = system[0][0] * 1e-12
    # Lower-order terms come first. Skip unsupported terms on sparse or single-axis scans.
    for i, equation in enumerate(system):
        pivot = equation[i]
        if pivot <= tolerance:
            continue
        for row in system[i + 1:]:
            factor = row[i] / pivot
            for j in range(i + 1, size + 1):
                row[j] -= factor * equation[j]

    coefficients = [0.0] * size
    for i in range(size - 1, -1, -1):
        equation = system[i]
        if equation[i] > tolerance:
            remaining = sum(equation[j] * coefficients[j] for j in range(i + 1, size))
            coefficients[i] = (equation[-1] - remaining) / equation[i]
    return coefficients


def distribution(values, bin_count: int = 64) -> Distribution | None:
    valid = sorted(value for value in values if isfinite(value))
    if not valid:
        return None
    minimum, maximum = valid[0], valid[-1]
    low = valid[int(0.01 * (len(valid) - 1))]
    high = valid[int(0.99 * (len(valid) - 1) + 0.5)]
    if low == high:
        low, high = minimum, maximum
    counts = [0] * bin_count
    if minimum == maximum:
        delta = max(abs(minimum) * 1e-6, 1e-30)
        counts[bin_count // 2] = len(valid)
        return Distribution(minimum - delta, maximum + delta, low - delta, high + delta, counts)

    factor = bin_count / (maximum - minimum)
    for value in valid:
        counts[min(int((value - minimum) * factor), bin_count - 1)] += 1
    return Distribution(minimum, maximum, low, high, counts)


def palette_colors(name: str, count: int = 256) -> list[bytes]:
    stops = PALETTES[name]
    colors = []
    for index in range(count):
        position = index * (len(stops) - 1) / (count - 1)
        start = min(int(position), len(stops) - 2)
        fraction = position - start
        colors.append(bytes(round(a + (b - a) * fraction) for a, b in zip(stops[start], stops[start + 1])))
    return colors


def colorize(values, low: float, high: float, palette: str) -> bytes:
    colors = palette_colors(palette)
    factor = (len(colors) - 1) / (high - low)
    return b"".join(
        colors[int((min(high, max(low, value)) - low) * factor + 0.5)] if isfinite(value) else MISSING_RGB
        for value in values
    )


def ppm(width: int, height: int, rgb: bytes) -> bytes:
    return f"P6\n{width} {height}\n255\n".encode("ascii") + rgb


def display_ppm(rgb: bytes, width: int, height: int,
                target: tuple[int, int, int, int], clip: tuple[int, int, int, int]) -> bytes:
    """Scale the visible area with nearest-neighbor sampling to preserve scan pixels."""
    x, y, scaled_width, scaled_height = target
    left, top, right, bottom = clip
    x_offsets = [3 * ((col - x) * width // scaled_width) for col in range(left, right)]
    pixels = memoryview(rgb)
    previous_row = -1
    display_rows = []
    for row in range(top, bottom):
        source_row = (row - y) * height // scaled_height
        if source_row != previous_row:
            start = 3 * source_row * width
            source = pixels[start:start + 3 * width]
            display_row = b"".join(source[offset:offset + 3] for offset in x_offsets)
            previous_row = source_row
        display_rows.append(display_row)
    return ppm(right - left, bottom - top, b"".join(display_rows))


def _spectrum_span(pixel, source_size, display_size):
    if display_size < source_size:
        # Assign bins by their centers so a rendered peak stays inside its screen pixel.
        return (ceil(pixel * source_size / display_size - .5),
                ceil((pixel + 1) * source_size / display_size - .5))
    start = pixel * source_size // display_size
    return start, start + 1


def _peak_index(values, columns, x_span, y_span):
    left, right = x_span
    top, bottom = y_span
    best = top * columns + left
    if right - left == 1 and bottom - top == 1:
        return best
    for row in range(top, bottom):
        offset = row * columns
        for index in range(offset + left, offset + right):
            if values[index] > values[best]:
                best = index
    return best


def spectrum_source_pixel(values, columns, rows, width, height, x, y):
    """Return the strongest bin represented by a screen pixel in the spectrum."""
    index = _peak_index(values, columns, _spectrum_span(x, columns, width), _spectrum_span(y, rows, height))
    row, col = divmod(index, columns)
    return col, row


def display_spectrum_ppm(values, rgb, columns, rows, width, height, clip):
    """Keep narrow spectral peaks visible when multiple bins share a screen pixel."""
    if width >= columns and height >= rows:
        return display_ppm(rgb, columns, rows, (0, 0, width, height), clip)
    left, top, right, bottom = clip
    x_spans = [_spectrum_span(x, columns, width) for x in range(left, right)]
    y_spans = [_spectrum_span(y, rows, height) for y in range(top, bottom)]
    pixels = memoryview(rgb)
    offsets = (3 * _peak_index(values, columns, x_span, y_span) for y_span in y_spans for x_span in x_spans)
    return ppm(right - left, bottom - top, b"".join(pixels[offset:offset + 3] for offset in offsets))


def engineering_unit(value: float, unit: str) -> tuple[float, str]:
    if not unit or not value:
        return 1.0, unit
    exponent = min(9, max(-12, 3 * floor(log10(abs(value)) / 3)))
    return 10.0 ** exponent, SI_PREFIXES[exponent] + unit


def quantity(value: float, unit: str) -> str:
    factor, label = engineering_unit(float(f"{value:.4g}"), unit)
    return f"{value / factor:.4g} {label}".rstrip()


def scale_length(maximum: float) -> float:
    decade = 10.0 ** floor(log10(maximum))
    return max(value * decade for value in (0.5, 1, 2, 5) if value * decade <= maximum)

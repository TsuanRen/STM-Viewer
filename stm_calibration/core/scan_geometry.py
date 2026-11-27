"""Map the scan-aligned SXM raster to a clockwise-rotated scan plane."""

from dataclasses import dataclass
from math import ceil, cos, radians, sin

from .scan_render import display_ppm, ppm


@dataclass(frozen=True)
class ScanPlane:
    width: float
    height: float
    cosine: float
    sine: float

    @classmethod
    def from_angle(cls, width: float, height: float, degrees: float):
        degrees %= 360
        right_angles = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}
        if degrees in right_angles:
            cosine, sine = right_angles[degrees]
        else:
            angle = radians(degrees)
            cosine, sine = cos(angle), sin(angle)
        return cls(width, height, cosine, sine)

    @property
    def unrotated(self) -> bool:
        return self.cosine == 1 and self.sine == 0

    @property
    def extent(self) -> tuple[float, float]:
        c, s = abs(self.cosine), abs(self.sine)
        return self.width * c + self.height * s, self.width * s + self.height * c

    @property
    def raster_size(self) -> tuple[int, int]:
        width, height = self.extent
        return ceil(width), ceil(height)

    def fit(self, width: int, height: int, zoom: float):
        longest = max(self.width, self.height)
        w, h = self.width / longest, self.height / longest
        c, s = abs(self.cosine), abs(self.sine)
        scale = min(width / (c * w + s * h), height / (s * w + c * h)) * zoom
        w, h = w * scale, h * scale
        if self.unrotated:
            w, h = max(1, round(w)), max(1, round(h))
        return ScanPlane(w, h, self.cosine, self.sine)

    def rotate(self, x: float, y: float) -> tuple[float, float]:
        """Rotate a vector clockwise in display coordinates (Y points down)."""
        return self.cosine * x - self.sine * y, self.sine * x + self.cosine * y

    def unrotate(self, x: float, y: float) -> tuple[float, float]:
        """Convert a display vector back to the scan axes."""
        return self.cosine * x + self.sine * y, -self.sine * x + self.cosine * y

    def source_delta(self, dx: float, dy: float, columns: int, rows: int) -> tuple[float, float]:
        """Convert a display displacement to scan columns and rows."""
        x, y = self.unrotate(dx, dy)
        return x * columns / self.width, y * rows / self.height

    def physical_point(self, column_fraction: float, row_fraction: float) -> tuple[float, float]:
        """Return center-relative coordinates with Y up in the rotated physical plane."""
        x, y = self.rotate((column_fraction - .5) * self.width, (row_fraction - .5) * self.height)
        return x, -y

    def source_pixel(self, x: int, y: int, columns: int, rows: int) -> tuple[int, int] | None:
        width, height = self.raster_size
        if self.unrotated:
            return x * columns // width, y * rows // height
        a, b, d, e, u, v = self._source_mapping(columns, rows)
        col, row = a * x + (b * y + u), d * x + (e * y + v)
        if 0 <= col < columns and 0 <= row < rows:
            return int(col), int(row)
        return None

    def _source_mapping(self, columns: int, rows: int):
        """Undo scan rotation at display pixel centers to index the zero-angle raster."""
        width, height = self.raster_size
        c, s = self.cosine, self.sine
        a, b = c * columns / self.width, s * columns / self.width
        d, e = -s * rows / self.height, c * rows / self.height
        x, y = (.5 - width / 2), (.5 - height / 2)
        return a, b, d, e, columns / 2 + a * x + b * y, rows / 2 + d * x + e * y

    def tile_ppm(self, rgb: bytes, columns: int, rows: int,
                 clip: tuple[int, int, int, int], background: bytes) -> bytes:
        if self.unrotated:
            return display_ppm(rgb, columns, rows, (0, 0, *self.raster_size), clip)

        left, top, right, bottom = clip
        a, b, d, e, u, v = self._source_mapping(columns, rows)
        offsets = [(a * x, d * x) for x in range(left, right)]
        tile = bytearray(background * ((right - left) * (bottom - top)))
        dest = 0
        for y in range(top, bottom):
            start_u, start_v = b * y + u, e * y + v
            for du, dv in offsets:
                col, row = du + start_u, dv + start_v
                if 0 <= col < columns and 0 <= row < rows:
                    pixel = 3 * (int(row) * columns + int(col))
                    tile[dest:dest + 3] = rgb[pixel:pixel + 3]
                dest += 3
        return ppm(right - left, bottom - top, tile)

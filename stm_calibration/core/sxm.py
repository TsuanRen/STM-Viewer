"""Read Nanonis SXM images and orient each frame for top-left display."""

import re
import sys
from array import array
from dataclasses import dataclass
from math import isfinite
from pathlib import Path


class SxmError(ValueError):
    """The file is incomplete or uses an unsupported SXM encoding."""


@dataclass
class Channel:
    number: str
    name: str
    unit: str
    frames: dict[str, array]

    @property
    def label(self) -> str:
        return f"{self.name} ({self.unit})" if self.unit else self.name


@dataclass
class Scan:
    path: Path
    headers: dict[str, str]
    width: int
    height: int
    width_m: float | None
    height_m: float | None
    channels: list[Channel]


HEADER_TAG = re.compile(r"(?m)^:([^\r\n]+):[ \t]*\r?$")
HEADER_END = re.compile(rb"(?m)^:SCANIT_END:[ \t]*\r?$")
DIRECTIONS = {
    "forward": ("Forward",),
    "backward": ("Backward",),
    "both": ("Forward", "Backward"),
}


def read_sxm(path: str | Path) -> Scan:
    path = Path(path)
    content = path.read_bytes()
    end = HEADER_END.search(content)
    if end is None:
        raise SxmError("The SXM header terminator is missing.")
    start = end.end()
    while content[start:start + 1] in (b" ", b"\t", b"\r", b"\n"):
        start += 1
    if content[start:start + 2] != b"\x1a\x04":
        raise SxmError("The SXM binary marker is missing.")
    payload = memoryview(content)[start + 2:]
    source = content[:end.start()].decode("utf-8-sig", errors="replace")
    tags = list(HEADER_TAG.finditer(source))
    headers = {}
    for index, tag in enumerate(tags):
        next_tag = tags[index + 1].start() if index + 1 < len(tags) else len(source)
        headers[tag[1]] = source[tag.end():next_tag].strip()

    try:
        width, height = map(int, headers.get("SCAN_PIXELS", headers.get("SCAN_PIXEL", "")).split())
        if width <= 0 or height <= 0:
            raise ValueError
    except ValueError as error:
        raise SxmError("The scan pixel dimensions are invalid.") from error

    byte_order = {"MSBFIRST": "big", "LSBFIRST": "little"}
    encoding = headers.get("SCANIT_TYPE", "").upper().split()
    if len(encoding) != 2 or encoding[0] != "FLOAT" or encoding[1] not in byte_order:
        raise SxmError("The scan must use FLOAT MSBFIRST or FLOAT LSBFIRST encoding.")
    slow_direction = headers.get("SCAN_DIR", "").lower()
    if slow_direction not in ("up", "down"):
        raise SxmError("The scan direction must be up or down.")

    channels_and_directions = _read_channel_table(headers.get("DATA_INFO", ""))
    frame_bytes = width * height * 4
    expected = frame_bytes * sum(len(directions) for _, directions in channels_and_directions)
    if len(payload) != expected:
        raise SxmError(f"Image block has {len(payload):,} bytes. Expected {expected:,} bytes.")

    offset = 0
    for channel, directions in channels_and_directions:
        for direction in directions:
            pixels = array("f")
            pixels.frombytes(payload[offset:offset + frame_bytes])
            offset += frame_bytes
            if byte_order[encoding[1]] != sys.byteorder:
                pixels.byteswap()
            if slow_direction == "up" or direction == "Backward":
                row_order = range(height - 1, -1, -1) if slow_direction == "up" else range(height)
                oriented = array("f")
                for row in row_order:
                    line = pixels[row * width:(row + 1) * width]
                    if direction == "Backward":
                        line.reverse()
                    oriented.extend(line)
                pixels = oriented
            channel.frames[direction] = pixels

    try:
        width_m, height_m = map(float, headers.get("SCAN_RANGE", "").split())
        if not all(isfinite(value) and value > 0 for value in (width_m, height_m)):
            raise ValueError
    except ValueError:
        width_m = height_m = None

    return Scan(path, headers, width, height, width_m, height_m,
                [channel for channel, _ in channels_and_directions])


def _read_channel_table(table: str) -> list[tuple[Channel, tuple[str, ...]]]:
    rows = [line.strip().split("\t") for line in table.splitlines() if line.strip()]
    try:
        columns = [column.strip().lower() for column in rows[0]]
        number, name, unit, direction = (columns.index(key) for key in ("channel", "name", "unit", "direction"))
        channels = []
        for row in rows[1:]:
            if not row[name].strip():
                raise ValueError
            channel = Channel(row[number].strip(), row[name].strip(), row[unit].strip(), {})
            channels.append((channel, DIRECTIONS[row[direction].strip().lower()]))
        if channels:
            return channels
    except (IndexError, KeyError, ValueError) as error:
        raise SxmError("The SXM channel table is invalid or uses an unknown direction.") from error
    raise SxmError("The SXM contains no image channels.")

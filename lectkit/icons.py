"""A site's icon as a PNG file, with no library beyond the standard one
(features/site_shell.feature).

A flat square of one colour with a mark in another: up to four capital letters or digits
from a five-by-seven bitmap alphabet, or a disc where the text has any other character or
is empty. Letter shapes are not language material, and the text and both colours are the
store's. The same input gives the same bytes.
"""
from __future__ import annotations

import re
import struct
import zlib

# Seven rows of five bits for each character, top row first, the left pixel the high bit.
FONT = {c: bytes.fromhex(rows) for c, rows in {
    "A": "0e11111f111111", "B": "1e11111e11111e", "C": "0e11101010110e", "D": "1e11111111111e",
    "E": "1f10101e10101f", "F": "1f10101e101010", "G": "0e11101711110f", "H": "1111111f111111",
    "I": "0e04040404040e", "J": "0702020202120c", "K": "11121418141211", "L": "1010101010101f",
    "M": "111b1515111111", "N": "11191513111111", "O": "0e11111111110e", "P": "1e11111e101010",
    "Q": "0e11111115120d", "R": "1e11111e141211", "S": "0f10100e01011e", "T": "1f040404040404",
    "U": "1111111111110e", "V": "11111111110a04", "W": "1111111515150a", "X": "11110a040a1111",
    "Y": "11110a04040404", "Z": "1f01020408101f", "0": "0e11131519110e", "1": "040c040404040e",
    "2": "0e11010204081f", "3": "1f02040201110e", "4": "02060a121f0202", "5": "1f101e0101110e",
    "6": "0608101e11110e", "7": "1f010204080808", "8": "0e11110e11110e", "9": "0e11110f01020c",
}.items()}
_COLOUR = re.compile(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


def colour(text: object, default: str) -> bytes:
    """Three bytes for "#rgb" or "#rrggbb"; the default's where the text is neither."""
    m = _COLOUR.fullmatch(str(text or "").strip()) or _COLOUR.fullmatch(default)
    h = m.group(1)
    return bytes.fromhex(h if len(h) == 6 else "".join(c * 2 for c in h))


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def encode(size: int, rows: list[bytes]) -> bytes:
    """A PNG of `size` by `size` pixels from its rows of RGB bytes."""
    raw = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def png(size: int, text: object, foreground: object, background: object, fill: float = 0.7) -> bytes:
    """The icon: the text's letters, or a disc, over `fill` of the square's width."""
    fg, bg = colour(foreground, "#ffffff"), colour(background, "#444444")
    letters = str(text or "").strip().upper()
    blank = bg * size
    if not letters or len(letters) > 4 or any(c not in FONT for c in letters):
        r = size * fill / 2
        mid = (size - 1) / 2
        rows = []
        for y in range(size):
            half = (r * r - (y - mid) ** 2)
            if half <= 0:
                rows.append(blank)
                continue
            a = max(0, round(mid - half ** 0.5))
            rows.append(bg * a + fg * (size - 2 * a) + bg * a)
        return encode(size, rows)
    cols = len(letters) * 6 - 1
    cell = max(1, int(size * fill) // max(cols, 7))
    left, top = (size - cols * cell) // 2, (size - 7 * cell) // 2
    lines = []
    for r in range(7):
        row = bytearray(bg * left)
        for n, c in enumerate(letters):
            bits = FONT[c][r]
            for k in range(5):
                row += (fg if bits >> (4 - k) & 1 else bg) * cell
            if n < len(letters) - 1:
                row += bg * cell
        row += bg * (size - len(row) // 3)
        lines.append(bytes(row))
    rows = [blank] * top + [lines[r] for r in range(7) for _ in range(cell)]
    return encode(size, rows + [blank] * (size - len(rows)))

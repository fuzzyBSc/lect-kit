"""The description a picture file carries (features/audience_db.feature, @AC-audience_db-38).

The pictures here are the smallest byte shapes the reader needs: no picture is decoded.
"""
from __future__ import annotations

import struct

import pytest

from lectkit import image_text

SAID = "Fx drawing of a fxthing with fxpaint on it."


def tiff(text: bytes | None, order: str = ">", tag: int = image_text.DESCRIPTION_TAG,
         kind: int = 2, count: int | None = None) -> bytes:
    """One image directory with one field, in the byte order asked for."""
    head = (b"MM" if order == ">" else b"II") + struct.pack(order + "HI", 42, 8)
    if text is None:
        return head + struct.pack(order + "H", 0)
    raw = text + b"\x00"
    count = len(raw) if count is None else count
    value = raw.ljust(4, b"\x00") if len(raw) <= 4 else struct.pack(order + "I", 26)
    tail = b"" if len(raw) <= 4 else raw
    return (head + struct.pack(order + "H", 1) + struct.pack(order + "HHI", tag, kind, count)
            + value + struct.pack(order + "I", 0) + tail)


def segment(marker: int, body: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body


def jpeg(block: bytes | None, before: bytes = b"") -> bytes:
    exif = b"" if block is None else segment(0xE1, b"Exif\x00\x00" + block)
    return b"\xff\xd8" + before + exif + b"\xff\xda\x00\x02fx\xff\xd9"


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + b"\x00\x00\x00\x00"


def png(*chunks: bytes) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\x00" * 13) + b"".join(chunks) + chunk(b"IEND", b"")


@pytest.mark.parametrize("data", [
    jpeg(tiff(SAID.encode())),
    jpeg(tiff(SAID.encode(), "<")),
    jpeg(tiff(SAID.encode()), before=segment(0xE0, b"JFIF\x00")),
    jpeg(tiff(b"  Fx drawing  of a fxthing\nwith fxpaint on it.  ")),
    png(chunk(b"tEXt", b"Description\x00" + SAID.encode())),
    png(chunk(b"tEXt", b"Author\x00fx"), chunk(b"iTXt", b"Description\x00\x00\x00\x00\x00" + SAID.encode())),
])
def test_a_described_picture_gives_its_description(data):
    """@AC-audience_db-38. JPEG in either byte order, PNG in either text chunk; spaces are tidied."""
    assert image_text.description(data) == SAID


def test_a_short_description_is_read_from_inside_its_field():
    """@AC-audience_db-38. A value of four bytes or fewer sits in the field itself."""
    assert image_text.description(jpeg(tiff(b"fxa"))) == "fxa"


@pytest.mark.parametrize("data", [
    b"", b"fx plain text", b"GIF89a" + b"\x00" * 20,           # not a picture this reader knows
    jpeg(None),                                                 # no metadata block
    jpeg(tiff(None)),                                           # a block with no fields
    jpeg(tiff(SAID.encode(), tag=0x0131)),                      # another field only
    jpeg(tiff(SAID.encode(), kind=7)),                          # not text
    jpeg(tiff(b"   ")),                                         # empty once tidied
    jpeg(tiff(SAID.encode(), count=4000)),                      # says more than it holds
    jpeg(b"XX\x00\x2a\x00\x00\x00\x08"),                        # no byte order
    jpeg(b"MM\x00\x2b\x00\x00\x00\x08\x00\x00"),                # not this kind of block
    jpeg(b"MM\x00\x2a\x00\x00\x00\x08\x00\x05"),                # cut off inside its fields
    jpeg(tiff(b"\xff\xfe\xfd\xfc\xfb")),                        # not UTF-8
    b"\xff\xd8\xff\xe1",                                        # cut off inside a segment
    png(),                                                      # no text chunk
    png(chunk(b"tEXt", b"Comment\x00" + SAID.encode())),        # another keyword
    png(chunk(b"iTXt", b"Description\x00\x01\x00\x00\x00zz")),  # compressed: not read
    b"\x89PNG\r\n\x1a\n" + chunk(b"tEXt", b"Comment\x00fx"),    # ends with no end chunk
])
def test_a_picture_that_says_nothing_gives_none(data):
    """@AC-audience_db-38. No description, an empty one, another kind of file, or a broken one."""
    assert image_text.description(data) is None

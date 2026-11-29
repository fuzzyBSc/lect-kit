"""The description a picture file carries in its own metadata (features/audience_db.feature;
knowledge/spec_classification.md, "A picture is screened by its name and its description").

A picture can't be read as text, so a screen reads two things in its place: its file name
and the description written into the file itself. Read here, with no picture decoded:

    JPEG   the EXIF ImageDescription field (tag 0x010E of the first image directory)
    PNG    a text chunk (tEXt or iTXt, not compressed) whose keyword is Description

Any other kind of picture, a file that isn't what its name says, and a picture whose
description is empty all give None: the file says nothing a screen can read.
"""
from __future__ import annotations

import struct

DESCRIPTION_TAG = 0x010E
PNG_KEYWORD = b"Description"


def description(data: bytes) -> str | None:
    """The description `data` (a picture file's bytes) carries, or None."""
    try:
        if data[:2] == b"\xff\xd8":
            text = _jpeg(data)
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            text = _png(data)
        else:
            return None
    except (IndexError, struct.error, UnicodeDecodeError):
        return None
    text = " ".join((text or "").split())
    return text or None


def _jpeg(data: bytes) -> str | None:
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
        n = struct.unpack(">H", data[i + 2:i + 4])[0]
        if data[i + 1] == 0xE1 and data[i + 4:i + 10] == b"Exif\x00\x00":
            return _tiff(data[i + 10:i + 2 + n])
        i += 2 + n
    return None


def _tiff(t: bytes) -> str | None:
    order = {b"II": "<", b"MM": ">"}.get(t[:2])
    if order is None or struct.unpack(order + "H", t[2:4])[0] != 42:
        return None
    at = struct.unpack(order + "I", t[4:8])[0]
    for k in range(struct.unpack(order + "H", t[at:at + 2])[0]):
        e = t[at + 2 + 12 * k:at + 14 + 12 * k]
        tag, kind, count = struct.unpack(order + "HHI", e[:8])
        if tag == DESCRIPTION_TAG and kind == 2:
            raw = e[8:8 + count] if count <= 4 else \
                t[struct.unpack(order + "I", e[8:12])[0]:][:count]
            if len(raw) < count:
                return None
            return raw.split(b"\x00")[0].decode("utf-8")
    return None


def _png(data: bytes) -> str | None:
    i = 8
    while i + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[i:i + 8])
        body = data[i + 8:i + 8 + n]
        if kind == b"tEXt" and body.split(b"\x00")[0] == PNG_KEYWORD:
            return body.split(b"\x00", 1)[1].decode("latin-1")
        if kind == b"iTXt" and body.split(b"\x00")[0] == PNG_KEYWORD:
            rest = body.split(b"\x00", 1)[1]
            if rest[:1] != b"\x00":                 # compressed: not read
                return None
            return rest[2:].split(b"\x00", 2)[2].decode("utf-8")
        if kind == b"IEND":
            break
        i += 12 + n
    return None

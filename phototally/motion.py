"""Bounded structure checks for declared JPEG Motion Photos. No media decoding."""
import struct
from xml.etree import ElementTree as ET

APP1 = b"http://ns.adobe.com/xap/1.0/\0"
CAMERA = "{http://ns.google.com/photos/1.0/camera/}"
ITEM = "{http://ns.google.com/photos/1.0/container/item/}"
CONTAINER = "{http://ns.google.com/photos/1.0/container/}"
HEADER_LIMIT = 4 * 1024 * 1024


def _packet(stream):
    """Read only standard XMP in pre-scan APP1 segments. Skip EXIF thumbnails."""
    stream.seek(0)
    if stream.read(2) != b"\xff\xd8":
        return None
    for _ in range(1024):
        if stream.tell() >= HEADER_LIMIT or stream.read(1) != b"\xff":
            return None
        marker = stream.read(1)
        while marker == b"\xff" and stream.tell() < HEADER_LIMIT:
            marker = stream.read(1)
        if not marker or marker in (b"\xda", b"\xd9"):
            return None
        raw = stream.read(2)
        if len(raw) != 2:
            return None
        size = int.from_bytes(raw, "big") - 2
        if size < 0:
            return None
        if marker == b"\xe1":
            payload = stream.read(size)
            if payload.startswith(APP1):
                return payload[len(APP1):]
        else:
            stream.seek(size, 1)
    return None


def _boxes(stream, start, end):
    """Require a fully bounded ISO media container with a movie and media data."""
    seen = set()
    for _ in range(4096):
        if start == end:
            return {b"ftyp", b"moov", b"mdat"} <= seen
        if end - start < 8:
            return False
        stream.seek(start)
        length, kind = struct.unpack(">I4s", stream.read(8))
        if not seen and kind != b"ftyp":
            return False
        header = 8
        if length == 1:
            header = 16
            if end - start < header:
                return False
            length = int.from_bytes(stream.read(8), "big")
        elif length == 0:
            length = end - start
        if length < header or length > end - start:
            return False
        if length > header:
            seen.add(kind)
        start += length
    return False


def inspect_jpeg(stream, size):
    """Return None, 'bounded', 'suspect' or 'unverified'. Never infer playability."""
    data = _packet(stream)
    if not data:
        return None
    if b"\x00" in data or b"<!DOCTYPE" in data.upper():
        return "unverified" if b"MotionPhoto" in data or b"MicroVideo" in data else None
    try:
        root = ET.fromstring(data.decode("utf-8"))
    except (ET.ParseError, UnicodeError, ValueError):
        return "unverified" if b"MotionPhoto" in data or b"MicroVideo" in data else None
    attrs = {}
    for element in root.iter():
        attrs.update(element.attrib)
        if element.tag.startswith(CAMERA):
            attrs[element.tag] = (element.text or "").strip()
    if attrs.get(CAMERA + "MotionPhoto") == "1":
        items = list(root.iter(CONTAINER + "Item"))
        if not items or items[-1].get(ITEM + "Semantic") != "MotionPhoto":
            return "unverified"
        raw = items[-1].get(ITEM + "Length", "")
    elif CAMERA + "MotionPhoto" not in attrs and attrs.get(CAMERA + "MicroVideo") == "1":
        raw = attrs.get(CAMERA + "MicroVideoOffset", "")
    else:
        return None
    if not raw.isascii() or not raw.isdigit() or len(raw) > 20:
        return "unverified"
    # Samsung's SEF footer can shift offsets. Do not call a vendor variant broken.
    stream.seek(max(0, size - 4))
    if stream.read(4) == b"SEFT":
        return "unverified"
    start = size - int(raw)
    if start < 4 or start >= size:
        return "suspect"
    try:
        return "bounded" if _boxes(stream, start, size) else "suspect"
    except struct.error:
        return "suspect"

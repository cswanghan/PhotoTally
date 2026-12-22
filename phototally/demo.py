"""Small original fixtures. All files are written to a new demo directory only."""
import struct
import zlib
from pathlib import Path

from .motion import APP1


def _png(color):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", 48, 32, 8, 2, 0, 0, 0)
    pixels = (b"\0" + color.to_bytes(3, "big") * 48) * 32
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


def _label(jpeg, text):
    # A JPEG comment changes bytes while preserving the picture.
    payload = text.encode("ascii")
    return jpeg[:2] + b"\xff\xfe" + struct.pack(">H", 2 + len(payload)) + payload + jpeg[2:]


def motion(jpeg, video):
    packet = f"""<x:xmpmeta xmlns:x="adobe:ns:meta/">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:Camera="http://ns.google.com/photos/1.0/camera/"
 xmlns:Container="http://ns.google.com/photos/1.0/container/"
 xmlns:Item="http://ns.google.com/photos/1.0/container/item/"
 Camera:MotionPhoto="1" Camera:MotionPhotoVersion="1" Camera:MotionPhotoPresentationTimestampUs="1000000">
<Container:Directory><rdf:Seq>
<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="Primary" Item:Mime="image/jpeg"/></rdf:li>
<rdf:li rdf:parseType="Resource"><Container:Item Item:Semantic="MotionPhoto" Item:Mime="video/mp4" Item:Length="{len(video)}"/></rdf:li>
</rdf:Seq></Container:Directory>
</rdf:Description></rdf:RDF></x:xmpmeta>"""
    payload = APP1 + packet.encode("utf-8")
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload + jpeg[2:] + video


def build(root):
    example = Path(__file__).with_name("example")
    jpg = (example / "sail.jpg").read_bytes()
    mp4 = (example / "sail.mp4").read_bytes()
    clip = (example / "sail.mov").read_bytes()
    animated = motion(jpg, mp4)
    source = {
        "Harbor/IMG_0001.jpg": jpg, "Harbor/IMG_0001.MOV": clip,
        "Hub/Jetty.MP.jpg": animated, "Hub/Red.png": _png(0xED694A),
        "Album/Red.png": _png(0xED694A), "Album/Sunset.jpg": _label(jpg, "Sunset"),
        "Album/Blue.png": _png(0x3549AA), "Album/Postcard.jpg": _label(jpg, "Postcard"),
    }
    target = {
        "Harbor/IMG_0001.jpg": jpg, "Hub/Jetty.MP.jpg": animated[:-120],
        "Hub/Red.png": _png(0xED694A), "Renamed/Trip.jpg": _label(jpg, "Sunset"),
        "Album/Postcard.png": _png(0xFDA751), "Extras/Green.png": _png(0x138973),
        "Extras/Green.png.json": b"{}",
    }
    for folder, files in [("before", source), ("after", target)]:
        for name, data in files.items():
            path = root / folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
    return root / "before", root / "after"

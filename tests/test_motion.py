import io
import struct
import tempfile
import unittest
from pathlib import Path

from phototally import demo
from phototally.audit import compare
from phototally.motion import APP1, inspect_jpeg

EXAMPLE = Path(demo.__file__).with_name("example")
PHOTO = (EXAMPLE / "sail.jpg").read_bytes()
CLIP = (EXAMPLE / "sail.mp4").read_bytes()
PAIR = demo.motion(PHOTO, CLIP)


def inspect(data):
    return inspect_jpeg(io.BytesIO(data), len(data))


def with_metadata(xml, video=b""):
    segment = APP1 + xml
    return PHOTO[:2] + b"\xff\xe1" + struct.pack(">H", 2 + len(segment)) + segment + PHOTO[2:] + video


class MotionTests(unittest.TestCase):
    def test_ordinary_jpeg_and_unrelated_xmp(self):
        self.assertIsNone(inspect(PHOTO))
        self.assertIsNone(inspect(with_metadata(b'<meta description="MotionPhoto"/>')))
        self.assertIsNone(inspect(b"\xff\xd8\xff\xe1\x00"))

    def test_valid_bytes_renamed_namespace_and_truncation(self):
        self.assertEqual(inspect(PAIR), "bounded")
        self.assertEqual(inspect(PAIR.replace(b"Camera", b"ZedCam")), "bounded")
        self.assertEqual(inspect(PAIR[:-1]), "suspect")
        self.assertEqual(inspect(PAIR[:-len(CLIP)]), "suspect")
        self.assertEqual(inspect(PAIR + b"SEFT"), "unverified")

    def test_legacy_microvideo_offset(self):
        packet = (f'<meta xmlns:p="http://ns.google.com/photos/1.0/camera/" '
                  f'p:MicroVideo="1" p:MicroVideoOffset="{len(CLIP)}"/>').encode()
        self.assertEqual(inspect(with_metadata(packet, CLIP)), "bounded")
        self.assertEqual(inspect(with_metadata(packet)), "suspect")

    def test_harmful_or_invalid_xmp_is_never_expanded(self):
        self.assertEqual(inspect(with_metadata(b'<!DOCTYPE a [<!ENTITY x "MotionPhoto">]><a>&x;</a>')),
                         "unverified")
        self.assertEqual(inspect(with_metadata(b"<x>MotionPhoto")), "unverified")
        self.assertEqual(inspect(PAIR.replace(b"Item:Length=", b"Item:NoLen_=")), "unverified")

    def test_missing_or_malformed_mp4_boxes(self):
        self.assertEqual(inspect(PAIR.replace(b"moov", b"xxxx")), "suspect")
        self.assertEqual(inspect(demo.motion(PHOTO, b"\x00\x00\x00\x01ftyp")), "suspect")
        self.assertEqual(inspect(demo.motion(PHOTO, b"\xff\xff\xff\xffftyp")), "suspect")

    def test_possible_repacking_in_both_directions(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            a.mkdir()
            b.mkdir()
            (a / "IMG_0001.JPG").write_bytes(PHOTO)
            (a / "IMG_0001.MOV").write_bytes(CLIP)
            (b / "IMG_0001_MP.jpg").write_bytes(PAIR)
            self.assertEqual(compare(a, b)["summary"]["flags"], {"possible_combined": 1})
            self.assertEqual(compare(b, a)["summary"]["flags"], {"possible_split": 1})
            self.assertEqual(compare(b, a)["summary"]["exact"], 0)

    def test_motion_tag_lost_or_missing_after_transfer(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            a.mkdir()
            b.mkdir()
            (a / "A.MP.jpg").write_bytes(PAIR)
            (b / "A.MP.jpg").write_bytes(PHOTO)
            self.assertEqual(compare(a, b)["summary"]["flags"], {"motion_removed": 1})


if __name__ == "__main__":
    unittest.main()

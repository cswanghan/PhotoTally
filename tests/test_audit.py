import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from phototally.audit import compare, inventory
from phototally.demo import build


class Exports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a, self.b = self.root / "a", self.root / "b"
        self.a.mkdir()
        self.b.mkdir()

    def add(self, root, files):
        for path, content in files.items():
            dest = root / path
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(content)

    def result(self, originals, transfers):
        self.add(self.a, originals)
        self.add(self.b, transfers)
        return compare(self.a, self.b)

    def test_unchanged_renamed_duplicated_and_missing_copies(self):
        report = self.result(
            {"a.jpg": b"data", "b.jpg": b"data", "c.jpg": b"data", "d.heic": b"data"},
            {"d.heic": b"data", "new/c.jpg": b"data", "zzz.jpg": b"data"})
        rows = {r["source"]["path"]: r for r in report["rows"]}
        self.assertEqual(report["summary"]["exact"], 3)
        self.assertEqual(rows["d.heic"]["status"], "same")
        self.assertEqual(rows["c.jpg"]["target"]["path"], "new/c.jpg")
        self.assertEqual(rows["b.jpg"]["status"], "fewer_copies")
        self.assertEqual(rows["a.jpg"]["target"]["path"], "zzz.jpg")
        self.assertEqual(report, compare(self.a, self.b))

    def test_swapped_names_still_match_by_content(self):
        report = self.result({"1.jpg": b"red", "2.jpg": b"blue"}, {"1.jpg": b"blue", "2.jpg": b"red"})
        self.assertEqual(report["summary"]["status"], {"relocated": 2})
        self.assertEqual(report["summary"]["review"], 0)

    def test_extra_duplicate_cannot_be_consumed_twice(self):
        report = self.result({"a.heic": b"x"}, {"1.jpg": b"x", "2.jpg": b"x"})
        self.assertEqual(report["summary"]["status"], {"relocated": 1, "extra": 1})

    def test_unique_stem_only_within_same_media_kind(self):
        report = self.result({"a.heic": b"a", "b.jpg": b"b", "c.mov": b"c", "d.jpg": b"d"},
                             {"a.JPG": b"1", "b.jpg": b"2", "c.mp4": b"3", "d.mov": b"4"})
        self.assertEqual(report["summary"]["status"],
                         {"possible_transcode": 2, "changed": 1, "extra": 1, "missing": 1})
        self.assertEqual(report["summary"]["exact"], 0)

    def test_same_stem_collisions_are_never_paired_arbitrarily(self):
        report = self.result({"a/01.HEIC": b"red", "b/01.HEIC": b"blue"}, {"01.jpg": b"photo"})
        self.assertEqual(report["summary"]["status"], {"missing": 2, "extra": 1})

    def test_unicode_stem_comparison(self):
        report = self.result({"Cafe\u0301.HEIC": b"1"}, {"café.JPEG": b"2"})
        self.assertEqual(report["rows"][0]["status"], "possible_transcode")

    def test_suspected_pair_needs_same_original_parent_and_unique_still(self):
        report = self.result({
            "a/1.HEIC": b"A", "b/1.MOV": b"B", "a/2.JPG": b"C",
            "a/2.heic": b"D", "a/2.MOV": b"E", "x/M.MOV": b"F", "x/m.jpg": b"G"
        }, {"z.mov": b"F"})
        self.assertEqual(report["summary"]["pair_candidates"], 1)
        self.assertEqual(report["summary"]["flags"], {"orphan_movie": 1})
        self.assertEqual(report["rows"][0]["partner"], "z.mov")

    def test_split_path_is_not_lost_bytes(self):
        report = self.result({"pic.jpg": b"A", "pic.MOV": b"B"}, {"x/photo.jpg": b"A", "y/photo.MOV": b"B"})
        self.assertEqual(report["summary"]["exact"], 2)
        self.assertEqual(report["summary"]["review"], 1)
        self.assertEqual(report["summary"]["flags"], {"pair_split": 1})

    def test_preserved_pair_can_be_renamed_together(self):
        report = self.result({"a.heic": b"still", "a.mov": b"clip"},
                             {"renamed/x.heic": b"still", "renamed/x.MOV": b"clip"})
        self.assertEqual(report["summary"]["review"], 0)
        self.assertEqual(report["summary"]["pair_candidates"], 1)

    def test_skips_empty_appledouble_and_takeout_sidecars(self):
        report = self.result({"z.jpg": b"", "._z.jpg": b"junk", "z.jpg.json": b"{}"}, {"z.jpg": b""})
        self.assertEqual(report["summary"]["skipped"], 2)
        self.assertEqual(report["summary"]["exact"], 0)
        self.assertEqual(report["summary"]["ignored_source"], 2)

    def test_unreadable_and_unstable_entries_surface_as_skipped(self):
        self.add(self.a, {"a.jpg": b"hello", "b.mov": b"ok"})
        with patch("phototally.audit._read", side_effect=[PermissionError(), OSError("changed")]):
            files, skipped, _ = inventory(self.a)
        self.assertFalse(files)
        self.assertEqual({item["reason"] for item in skipped}, {"changed_during_read", "unreadable"})

    def _handle_info(self, filename, delta):
        info = (self.a / filename).lstat()
        return SimpleNamespace(st_dev=info.st_dev, st_ino=info.st_ino,
                               st_size=info.st_size, st_mtime_ns=info.st_mtime_ns,
                               st_ctime_ns=info.st_ctime_ns + delta)

    def test_consistent_handle_with_different_path_ctime(self):
        self.add(self.a, {"video.mp4": b"content"})
        opened = self._handle_info("video.mp4", 1000)
        with patch("phototally.audit.os.fstat", return_value=opened):
            files, skipped, _ = inventory(self.a)
        self.assertIn("video.mp4", files)
        self.assertFalse(skipped)

    def test_ctime_changes_on_open_handle_still_detected(self):
        self.add(self.a, {"video.mp4": b"content"})
        reads = [self._handle_info("video.mp4", n) for n in (1000, 2000)]
        with patch("phototally.audit.os.fstat", side_effect=reads):
            files, skipped, _ = inventory(self.a)
        self.assertFalse(files)
        self.assertEqual(skipped, [{"path": "video.mp4", "reason": "changed_during_read"}])

    def test_file_replaced_before_open(self):
        self.add(self.a, {"video.mp4": b"content"})
        replaced = self._handle_info("video.mp4", 0)
        replaced.st_ino += 1
        with patch("phototally.audit.os.fstat", return_value=replaced):
            files, skipped, _ = inventory(self.a)
        self.assertFalse(files)
        self.assertEqual(skipped, [{"path": "video.mp4", "reason": "changed_during_read"}])

    def test_large_file_reads_are_bounded(self):
        class CheckedStream(io.BytesIO):
            def read(self, count=-1):
                if count <= 0 or count > 1024 * 1024:
                    raise AssertionError("unbounded read")
                return super().read(count)

            def fileno(self):
                return handle.fileno()

        f = self.a / "large.mp4"
        content = b"test" * 600_000
        f.write_bytes(content)
        with f.open("rb") as handle, patch("pathlib.Path.open", return_value=CheckedStream(content)):
            result = inventory(self.a)
        self.assertEqual(result[0]["large.mp4"]["bytes"], len(content))

    def test_links_are_reported_without_traversal(self):
        try:
            os.symlink(self.a, self.a / "loop", target_is_directory=True)
        except OSError:
            self.skipTest("Host does not permit symlinks")
        self.assertEqual(inventory(self.a)[1], [{"path": "loop", "reason": "link"}])

    def test_unaccompanied_live_photo_markers_across_chunk_boundary(self):
        data = (b"x" * (1024 * 1024 - 6) + b"com.apple.quicktime.content.identifier"
                + b"com.apple.quicktime.still-image-time")
        report = self.result({"lone.mov": data}, {"renamed.MOV": data})
        self.assertEqual(report["summary"]["flags"], {"lone_mov_source": 1, "lone_mov_target": 1})
        self.assertTrue(report["rows"][0]["review"])

    def test_demo_has_expected_findings(self):
        source, target = build(self.root / "demo")
        report = compare(source, target)
        self.assertEqual([report["summary"][key] for key in ("source", "target", "exact", "review")],
                         [8, 6, 3, 5])
        self.assertEqual(report["summary"]["flags"], {"motion_suspect": 1, "orphan_still": 1})


if __name__ == "__main__":
    unittest.main()

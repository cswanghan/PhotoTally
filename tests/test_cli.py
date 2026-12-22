import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from phototally.__main__ import main, write_report


class Command(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a, self.b = self.root / "a", self.root / "b"
        self.a.mkdir()
        self.b.mkdir()

    def call(self, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(list(map(str, args)))

    def test_demo_and_strict_exit_status(self):
        out = self.root / "sample"
        self.assertEqual(self.call("demo", "-o", out, "--lang", "en"), 0)
        self.assertTrue((out / "index.html").is_file())
        self.assertEqual(self.call("compare", out / "before", out / "after",
                                   "-o", self.root / "again", "--strict"), 1)
        self.assertEqual(self.call("demo", "-o", out), 2)

    def test_never_write_inside_input_or_reuse_output(self):
        self.assertEqual(self.call("compare", self.a, self.b, "-o", self.a / "report"), 2)
        self.assertFalse((self.a / "report").exists())
        self.assertEqual(self.call("compare", self.a, self.b, "-o", self.root), 2)

    def test_normalize_destination_before_creating_directories(self):
        (self.a / "x.jpg").write_bytes(b"picture")
        out = self.a / "should-not-appear" / ".." / ".." / "report"
        self.assertEqual(self.call("compare", self.a, self.b, "-o", out), 0)
        self.assertFalse((self.a / "should-not-appear").exists())
        self.assertTrue((self.root / "report" / "index.html").exists())

    def test_separate_input_folders_required(self):
        nested = self.a / "in"
        nested.mkdir()
        for target in [self.a, nested, self.root / "absent"]:
            self.assertEqual(self.call("compare", self.a, target, "-o", self.root / "result"), 2)

    def test_zero_source_is_not_success(self):
        out = self.root / "empty"
        self.assertEqual(self.call("compare", self.a, self.b, "-o", out), 2)
        self.assertTrue((out / "audit.json").is_file())

    def test_relative_paths_and_unchanged_originals(self):
        for folder in [self.a, self.b]:
            (folder / "图片.jpg").write_bytes(b"fixture")
        original = self.a / "图片.jpg"
        before = original.stat()
        out = self.root / "ok"
        with patch("webbrowser.open") as opened:
            self.assertEqual(self.call("compare", self.a, self.b, "-o", out, "--open", "--strict"), 0)
            opened.assert_called_once_with((out / "index.html").resolve().as_uri())
        self.assertEqual(original.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(original.read_bytes(), b"fixture")
        self.assertEqual(len(list(self.a.iterdir())), 1)
        data = json.loads((out / "audit.json").read_text())
        self.assertEqual(data["rows"][0]["source"]["path"], "图片.jpg")
        self.assertNotIn(str(self.a), str(data))

    def test_inert_report_json(self):
        report = {"path": "</script><script>alert(1)</script>\n\u2028中文"}
        write_report(report, self.root, "en")
        html = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("innerHTML", html)
        contents = re.search(r'<script id="data" type="application/json">(.*?)</script>', html)
        self.assertEqual(json.loads(contents.group(1)), report)
        self.assertIn("default-src 'none'", html)


if __name__ == "__main__":
    unittest.main()

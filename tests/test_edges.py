import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / "scripts/tempmail.py"
spec = importlib.util.spec_from_file_location("tempmail", SRC)
tm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tm)


class TempMailEdgeTests(unittest.TestCase):
  def test_session_paths_do_not_collide(self):
    with tempfile.TemporaryDirectory() as tmp, patch.object(tm, "CACHE", tmp):
        self.assertEqual(tm.state_path("default"), tm.state_path(None))
        self.assertNotEqual(tm.state_path("a/b"), tm.state_path("a_b"))


  def test_load_state_rejects_corrupt_and_unsupported(self):
    with tempfile.TemporaryDirectory() as tmp, patch.object(tm, "CACHE", tmp):
        path = Path(tm.state_path("default"))
        path.write_text("{broken")
        with self.assertRaisesRegex(SystemExit, "corrupt"):
            tm.load_state(None)
        path.write_text('{"provider":"removed"}')
        with self.assertRaisesRegex(SystemExit, "not supported"):
            tm.load_state(None)


  def test_html_extraction_ignores_script_and_keeps_links(self):
    result = tm.html_to_text('<p>Hello</p><script>secret()</script><a href="https://x.test/?a=1&amp;b=2">go</a>')
    self.assertIn("Hello", result)
    self.assertNotIn("secret", result)
    self.assertIn("https://x.test/?a=1&b=2", result)


  def test_extract_handles_otp_and_links(self):
    self.assertEqual(tm.extract("Your code is 048215"), ("048215", None))
    self.assertEqual(tm.extract("Visit https://example.test/login"), (None, "https://example.test/login"))

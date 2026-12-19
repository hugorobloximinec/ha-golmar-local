"""Offline tests for the optional Golmar cloud helper."""

from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import get_video_auth_code as helper


class CloudHelperTests(unittest.TestCase):
    def test_envelope_escapes_account_and_session(self):
        xml = helper.make_envelope("login", 1, "a&b", "client", {"account": "x&y"})
        root = ET.fromstring(xml)
        self.assertEqual(root.findtext("./content/account"), "x&y")
        self.assertEqual(root.findtext("./header/session"), "a&b")
        self.assertEqual(root.findtext("./header/client/app"), "4053")

    def test_device_list_uses_only_valid_codes(self):
        code = "ab" * 32

        class FakeCloud:
            def post(self, *args, **kwargs):
                return b""

            def exchange(self, body, command):
                if command == "login":
                    return ET.fromstring("<envelope><session><id>test</id></session></envelope>")
                return ET.fromstring(
                    f"<envelope><device><id>1</id><model>test</model>"
                    f"<out-auth-code>{code}</out-auth-code></device>"
                    "<device><id>2</id><out-auth-code>invalid</out-auth-code>"
                    "</device></envelope>")

        self.assertEqual(helper.get_devices(FakeCloud(), "test", "test"),
                         [("1", "test", code)])

    def test_secret_file_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secret"
            helper.write_secret(path, "first")
            with self.assertRaises(FileExistsError):
                helper.write_secret(path, "second")
            self.assertEqual(path.read_text().strip(), "first")

    def test_response_parser_rejects_incomplete_xml(self):
        with self.assertRaises(ValueError):
            helper.parse_envelope(b"<envelope>")
        root = helper.parse_envelope(b"prefix<envelope><ok/></envelope>suffix")
        self.assertIsNotNone(root.find("ok"))


if __name__ == "__main__":
    unittest.main()

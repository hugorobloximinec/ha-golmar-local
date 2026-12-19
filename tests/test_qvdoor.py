"""Tests for door request construction. No monitor is contacted."""

import hashlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "golmar-local-cloud" / "emulator"))
from qvdoor import unlock_envelope
import qvemu


class DoorRequestTests(unittest.TestCase):
    def test_encoded_device_auth_is_not_hashed_twice(self):
        code = "ab" * 32
        xml = ET.fromstring(unlock_envelope(code, code, 1, 2, True))
        self.assertEqual(xml.findtext("./header/password"), code)
        self.assertEqual(xml.findtext("./body/content/password"), code)
        self.assertEqual(xml.findtext("./body/command"), "set.device.opendoor")
        self.assertEqual(xml.findtext("./body/content/door"), "1")
        self.assertEqual(xml.findtext("./body/content/locknumber"), "2")

    def test_separate_unlock_password_is_escaped_and_preserved(self):
        xml = ET.fromstring(unlock_envelope("label", "a<&b", 1, 1, False))
        self.assertEqual(xml.findtext("./header/password"),
                         hashlib.sha256(b"label").hexdigest())
        self.assertEqual(xml.findtext("./body/content/password"), "a<&b")

    def test_plain_unlock_password_can_be_hashed(self):
        xml = ET.fromstring(unlock_envelope("label", "door-pin", 1, 1, True))
        self.assertEqual(xml.findtext("./body/content/password"),
                         hashlib.sha256(b"door-pin").hexdigest())

    def test_open_uses_cloud_auth_and_separate_unlock_password(self):
        code = "ab" * 32
        with patch.multiple(qvemu, DEVICE_PASSWORD="label", VIDEO_AUTH_CODE=code,
                            VIDEO_AUTH_VALID=True, DOOR_UNLOCK_PASSWORD="door-pin",
                            DOOR_PW_SHA256=False, MONITOR_IP="192.168.1.2"), \
             patch.object(qvemu, "_wait_tcp", return_value=True), \
             patch.object(qvemu, "log"), \
             patch("urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b"<error>0</error>")
            self.assertEqual(qvemu.opendoor(), (True, "error=0"))
            request = opener.return_value.open.call_args.args[0]
        xml = ET.fromstring(request.data)
        self.assertEqual(xml.findtext("./header/password"), code)
        self.assertEqual(xml.findtext("./body/content/password"), "door-pin")


if __name__ == "__main__":
    unittest.main()

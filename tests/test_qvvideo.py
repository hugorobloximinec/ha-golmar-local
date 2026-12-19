"""Tests for local video CGI requests."""

import hashlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "golmar-local-cloud" / "emulator"))
import qvvideo


class VideoTests(unittest.TestCase):
    def test_stream_key_uses_direct_lan_connection(self):
        response = io.BytesIO(b"<envelope><key>test-key</key></envelope>")
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.return_value = response
            key = qvvideo.fetch_stream_key("192.168.1.2", "test-password")
        self.assertEqual(key, "test-key")
        handlers = build.call_args.args
        self.assertIsInstance(handlers[0], urllib.request.ProxyHandler)
        self.assertEqual(handlers[0].proxies, {})
        self.assertIsInstance(handlers[1], urllib.request.HTTPSHandler)
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://192.168.1.2:443/tdkcgi")
        xml = ET.fromstring(request.data)
        self.assertEqual(xml.findtext(".//command"), "get.device.streamkey")
        self.assertEqual(xml.findtext(".//password"),
                         hashlib.sha256(b"test-password").hexdigest())

    def test_stream_key_response_variants_and_safe_errors(self):
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.return_value = io.BytesIO(
                b"<envelope><content><streamKey>test-key</streamKey></content></envelope>")
            self.assertEqual(qvvideo.fetch_stream_key("192.168.1.2", "test"), "test-key")
            build.return_value.open.return_value = io.BytesIO(
                b"<envelope><error>-12</error><message>secret value</message></envelope>")
            with self.assertRaises(qvvideo.StreamKeyError) as caught:
                qvvideo.fetch_stream_key("192.168.1.2", "test")
        self.assertIn("codes=-12", str(caught.exception))
        self.assertIn("tags=envelope,error,message", str(caught.exception))
        self.assertNotIn("secret value", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

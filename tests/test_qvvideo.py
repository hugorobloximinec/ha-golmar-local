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
        self.assertEqual([element.tag for element in xml], ["header", "body"])
        self.assertEqual([element.tag for element in xml.find("header")],
                         ["security", "username", "password", "passwordencode"])

    def test_encoded_auth_code_is_not_hashed_twice(self):
        code = "ab" * 32
        self.assertTrue(qvvideo.is_encoded_auth_code(code))
        self.assertFalse(qvvideo.is_encoded_auth_code("not-a-hash"))
        self.assertEqual(qvvideo.encode_auth_code(code), code)
        with patch.object(qvvideo, "_enc", side_effect=lambda data, key: data):
            packet = qvvideo._build_play(code, 1, 2, b"0" * 32)
        self.assertIn(b"adminapp2&&" + code.encode() + b"\x00", packet)
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.return_value = io.BytesIO(
                b"<envelope><key>test-key</key></envelope>")
            qvvideo.fetch_stream_key("192.168.1.2", code)
        xml = ET.fromstring(build.return_value.open.call_args.args[0].data)
        self.assertEqual(xml.findtext("./header/password"), code)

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
        self.assertFalse(caught.exception.auth_rejected)
        with patch("urllib.request.build_opener") as build:
            build.return_value.open.return_value = io.BytesIO(
                b"<envelope><body><error>401</error></body></envelope>")
            with self.assertRaises(qvvideo.StreamKeyError) as rejected:
                qvvideo.fetch_stream_key("192.168.1.2", "test")
        self.assertTrue(rejected.exception.auth_rejected)

    def test_stream_diagnostics_count_packets_and_frames(self):
        setup = bytearray(32)
        setup[0], setup[10] = 0xA9, 2
        frame = bytearray(20)
        frame[:4] = b"\x00\x00\x01\xe0"
        frame[4:8] = (4).to_bytes(4, "little")
        frame[16:18] = (352).to_bytes(2, "little")
        frame[18:20] = (288).to_bytes(2, "little")
        payload = bytes(frame) + b"test"
        header = bytearray(32)
        header[0] = 0xA0
        header[11:15] = len(payload).to_bytes(4, "little")
        stats, video = {}, []
        with patch.object(qvvideo.socket, "create_connection") as connect, \
             patch.object(qvvideo, "_recv_exact", side_effect=[setup, header, payload, b""]), \
             patch.object(qvvideo, "_dec", side_effect=lambda data, key: data), \
             patch.object(qvvideo, "_build_play", return_value=b""):
            qvvideo.stream_media("192.168.1.2", "test", "key", port=34568, on_video=video.append,
                                 should_stop=lambda: False, diagnostics=stats)
        connect.assert_called_once_with(("192.168.1.2", 34568), timeout=4.0)
        self.assertEqual(video, [b"test"])
        self.assertEqual(stats["packet_types"], {"a0": 1})
        self.assertEqual(stats["video_frames"], 1)
        self.assertEqual(stats["media_bytes"], len(payload))
        self.assertEqual(stats["pending_bytes"], 0)


if __name__ == "__main__":
    unittest.main()

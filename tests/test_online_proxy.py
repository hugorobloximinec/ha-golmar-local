"""Tests for the experimental online transport. No vendor access is required."""

import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "golmar-local-cloud" / "emulator"))
import cloud_transport as transport
import qvemu
from ring_snapshot import capture_snapshot


class PlainTLSSocket:
    def __init__(self, sock):
        self.sock = sock

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def pending(self):
        return 0


class OnlineTransportTests(unittest.TestCase):
    def test_pinned_tls_rejects_mismatch_before_sending(self):
        raw, wrapped, context = Mock(), Mock(), Mock()
        wrapped.getpeercert.return_value = b"certificate"
        context.wrap_socket.return_value = wrapped
        fingerprint = hashlib.sha256(b"certificate").hexdigest()
        with patch.object(transport.ssl, "SSLContext", return_value=context), \
                patch.object(transport.socket, "create_connection", return_value=raw):
            self.assertIs(transport.connect_pinned("example.test", 443,
                              lambda _: ["192.0.2.1"], fingerprint), wrapped)
            with self.assertRaises(OSError):
                transport.connect_pinned("example.test", 443,
                                         lambda _: ["192.0.2.1"], "0" * 64)
        wrapped.sendall.assert_not_called()
        wrapped.close.assert_called_once()

    def test_discovery_preserves_headers_body_and_response(self):
        req = transport.discovery_request(
            "POST", "/mst/query?x=1",
            "POST /mst/query?x=1 HTTP/1.1\r\nHost: local\r\n"
            "Authorization: Bearer abc\r\nContent-Type: application/json\r\n"
            "Connection: keep-alive\r\nContent-Length: 2", b"{}", "golmar.qvcloud.net")
        self.assertIn(b"Authorization: Bearer abc\r\n", req)
        self.assertIn(b"Host: golmar.qvcloud.net\r\n", req)
        self.assertTrue(req.endswith(b"\r\n\r\n{}"))
        with self.assertRaises(ValueError):
            transport.discovery_request("POST", "/other", "POST /other HTTP/1.1",
                                        b"", "golmar.qvcloud.net")
        with self.assertRaises(ValueError):
            transport.discovery_request("POST", "/mst/query",
                                        "POST /mst/query HTTP/1.1\r\nTransfer-Encoding: chunked",
                                        b"", "golmar.qvcloud.net")
        remote, client = Mock(), Mock()
        remote.__enter__ = Mock(return_value=remote)
        remote.__exit__ = Mock(return_value=False)
        response = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 2\r\n\r\nno"
        remote.recv.side_effect = [response, b""]
        transport.relay_discovery(client, req, lambda: remote)
        remote.sendall.assert_called_once_with(req)
        client.sendall.assert_called_once_with(response)

    def test_online_alarm_ignores_call_end_and_other_reports(self):
        with patch.object(qvemu, "_runtime_mode", "online"), patch.object(qvemu, "flag_ring") as ring:
            for value in (20, 7, 38):
                qvemu._detect_alarm("tdk/iot/alarm/dev/report",
                                    json.dumps({"event": value}).encode())
            qvemu._detect_alarm("tdk/iot/thing/update", b'{"type":19}')
            ring.assert_not_called()
            qvemu._detect_alarm("tdk/iot/alarm/dev/report", b'{"event":19}')
            ring.assert_called_once()

    def test_online_mqtt_forwards_original_packets(self):
        device, proxy_device = socket.socketpair()
        proxy_cloud, cloud = socket.socketpair()
        device.settimeout(3)
        cloud.settimeout(3)
        context = Mock()
        context.wrap_socket.return_value = PlainTLSSocket(proxy_device)
        with patch.object(qvemu, "_runtime_mode", "online"), \
                patch.object(qvemu, "server_ctx", return_value=context), \
                patch.object(qvemu, "_connect_real_broker", return_value=PlainTLSSocket(proxy_cloud)), \
                patch.object(qvemu, "_note_device_ip"), patch.object(qvemu, "learn_devid"), \
                patch.object(qvemu, "devid", return_value=""), \
                patch.object(qvemu, "_capture_shadow") as capture, \
                patch.object(qvemu, "log"), patch.object(qvemu, "vlog"):
            thread = threading.Thread(target=qvemu.handle_mqtt_proxy,
                                      args=(proxy_device, ("192.168.1.60", 1234)))
            thread.start()
            try:
                connect = b"\x10\x12\x00\x06MQIsdp\x03\x02\x00\x1e\x00\x04test"
                device.sendall(connect)
                self.assertEqual(qvemu._read_mqtt_packet(cloud), connect)
                cloud.sendall(b"\x20\x02\x00\x00")
                self.assertEqual(qvemu._read_mqtt_packet(device), b"\x20\x02\x00\x00")
                self.assertTrue(qvemu._online_mqtt.is_set())
                self.assertGreater(qvemu._last_reconnect, 0)
                shadow = qvemu.mk_publish("tdk/iot/shadow/get/test", b'{"serverHost":"real"}')
                cloud.sendall(shadow)
                self.assertEqual(qvemu._read_mqtt_packet(device), shadow)
                capture.assert_not_called()
            finally:
                device.close()
                cloud.close()
                thread.join(3)
                proxy_device.close()
                proxy_cloud.close()
            self.assertFalse(thread.is_alive())
            self.assertFalse(qvemu._online_mqtt.is_set())

    def test_lan_filter_and_cloud_video_priority(self):
        self.assertTrue(transport.is_lan_client("192.168.1.40"))
        self.assertFalse(transport.is_lan_client("8.8.8.8"))
        self.assertFalse(transport.is_lan_client("invalid"))
        with patch.object(qvemu, "_runtime_mode", "online"), \
                patch.object(qvemu, "_online_cloud_until", 0), \
                patch.object(qvemu, "ONLINE_ALLOW_CONCURRENT_VIDEO", False), \
                patch.object(qvemu, "VIDEO_ALWAYS_ON", True):
            qvemu.note_cloud_video(b'{"header":{"command":"p2pconnect"}}')
            self.assertTrue(qvemu.cloud_video_recent())
            self.assertFalse(qvemu.video_wanted())
            self.assertFalse(qvemu.should_inject_p2p(0))
            with patch.object(qvemu, "ONLINE_ALLOW_CONCURRENT_VIDEO", True):
                self.assertTrue(qvemu.video_wanted())
                self.assertFalse(qvemu.should_inject_p2p(0))

    def test_online_diagnostics_excludes_payload_and_rejects_bad_codes(self):
        diag = {"monitor_register_at": None, "cloud_video_at": None,
                "monitor_video_reply_at": None, "monitor_video_code": None}
        with patch.object(qvemu, "_online_diag", diag), patch.object(qvemu, "log") as log:
            self.assertEqual(qvemu.note_monitor_message(b'{"header":{"command":"register"}}'), "register")
            payload = b'{"header":{"command":"p2pconnect"},"content":{"result":{"code":"0"},"loc-ip":"private"}}'
            qvemu.note_monitor_message(payload)
            status = qvemu.online_diagnostics()
            self.assertEqual(status["monitor_video_code"], "0")
            self.assertIsNotNone(status["monitor_video_reply_age_seconds"])
            self.assertNotIn("private", str(status) + str(log.call_args))
            qvemu.note_monitor_message(b'{"header":{"command":"p2pconnect"},"content":{"result":{"code":"secret"}}}')
            self.assertIsNone(qvemu.online_diagnostics()["monitor_video_code"])
            self.assertIsNone(qvemu.note_monitor_message(b"not json"))

    def test_concurrent_video_still_requires_local_demand(self):
        with patch.object(qvemu, "_runtime_mode", "online"), \
                patch.object(qvemu, "_online_cloud_until", float("inf")), \
                patch.object(qvemu, "ONLINE_ALLOW_CONCURRENT_VIDEO", True), \
                patch.object(qvemu, "VIDEO_ALWAYS_ON", False), \
                patch.object(qvemu, "_video_demand") as demand:
            demand.wanted.return_value = False
            self.assertFalse(qvemu.video_wanted())
            demand.wanted.return_value = True
            self.assertTrue(qvemu.video_wanted())
            self.assertFalse(qvemu.should_inject_p2p(0))

    def test_app_tunnel_preserves_tls_bytes(self):
        app, local = socket.socketpair()
        upstream, cloud = socket.socketpair()
        app.settimeout(3)
        cloud.settimeout(3)
        with patch.object(transport.socket, "create_connection", return_value=upstream):
            worker = threading.Thread(target=transport.tunnel_cloud,
                                      args=(local, "golmar.qvcloud.net", 443,
                                            lambda _: ["8.8.8.8"]))
            worker.start()
            try:
                app.sendall(b"original client hello")
                self.assertEqual(cloud.recv(100), b"original client hello")
                cloud.sendall(b"original server reply")
                self.assertEqual(app.recv(100), b"original server reply")
            finally:
                app.close()
                cloud.close()
                worker.join(3)
        self.assertFalse(worker.is_alive())

    def test_failed_snapshot_preserves_previous_file(self):
        hub = Mock()
        hub.subscribe.return_value.get.side_effect = [b"invalid", None]
        result = Mock(returncode=1, stdout=b"")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "last.jpg"
            target.write_bytes(b"old")
            with patch("ring_snapshot.subprocess.run", return_value=result):
                self.assertFalse(capture_snapshot(hub, target, lambda: None, lambda: False))
            self.assertEqual(target.read_bytes(), b"old")
        hub.unsubscribe.assert_called_once()


if __name__ == "__main__":
    unittest.main()

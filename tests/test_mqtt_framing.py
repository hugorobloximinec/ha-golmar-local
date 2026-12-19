"""Exercise the local broker with fragmented and coalesced MQTT frames."""

from pathlib import Path
import socket
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "golmar-local-cloud" / "emulator"))
import qvemu


class PlainTLSSocket:
    def __init__(self, sock):
        self.sock = sock

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def pending(self):
        return 0


class MQTTFramingTests(unittest.TestCase):
    def test_p2p_retries_only_before_video_arrives(self):
        self.addCleanup(qvemu._video_flowing.clear)
        qvemu._video_flowing.clear()
        with patch.object(qvemu, "wake_active", return_value=True), \
             patch.object(qvemu.time, "time", return_value=100):
            self.assertTrue(qvemu.should_inject_p2p(0))
            self.assertFalse(qvemu.should_inject_p2p(60))
            qvemu._video_flowing.set()
            self.assertFalse(qvemu.should_inject_p2p(0))

    def test_continuous_video_retries_after_a_shorter_interval(self):
        self.addCleanup(qvemu._video_flowing.clear)
        qvemu._video_flowing.clear()
        with patch.object(qvemu, "VIDEO_ALWAYS_ON", True), \
             patch.object(qvemu, "wake_active", return_value=True), \
             patch.object(qvemu.time, "time", return_value=100):
            self.assertTrue(qvemu.should_inject_p2p(80))
            self.assertFalse(qvemu.should_inject_p2p(90))
            qvemu._video_flowing.set()
            self.assertFalse(qvemu.should_inject_p2p(0))

    def test_fragmented_connect_and_combined_subscribe_ping(self):
        client, server = socket.socketpair()
        client.settimeout(3)
        context = unittest.mock.Mock()
        context.wrap_socket.return_value = PlainTLSSocket(server)
        with patch.object(qvemu, "server_ctx", return_value=context), \
             patch.object(qvemu, "_note_device_ip"), \
             patch.object(qvemu, "learn_devid"), \
             patch.object(qvemu, "devid", return_value=""), \
             patch.object(qvemu, "mark_reconnect"), \
             patch.object(qvemu, "wake_active", return_value=False), \
             patch.object(qvemu, "log"), patch.object(qvemu, "vlog"):
            worker = threading.Thread(target=qvemu.handle_mqtt_fake,
                                      args=(server, ("192.0.2.1", 1234)))
            worker.start()
            try:
                connect = b"\x10\x12\x00\x06MQIsdp\x03\x02\x00\x1e\x00\x04test"
                client.sendall(connect[:5])
                client.sendall(connect[5:])
                self.assertEqual(qvemu._read_mqtt_packet(client), b"\x20\x02\x00\x00")
                topics = [b"a" * 120, b"second"]
                body = b"\x12\x34" + b"".join(
                    len(t).to_bytes(2, "big") + t + b"\x01" for t in topics)
                subscribe = b"\x82" + qvemu.enc_rl(len(body)) + body
                client.sendall(subscribe[:3])
                client.sendall(subscribe[3:] + b"\xc0\x00")
                self.assertEqual(qvemu._read_mqtt_packet(client), b"\x90\x04\x12\x34\x01\x01")
                self.assertEqual(qvemu._read_mqtt_packet(client), b"\xd0\x00")
            finally:
                client.close()
                worker.join(3)
                server.close()
            self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    unittest.main()

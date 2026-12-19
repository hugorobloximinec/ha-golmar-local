"""Tests for the shared, bounded live-video stream."""

from pathlib import Path
import queue
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "golmar-local-cloud" / "emulator"))
from stream_hub import HubSink, StreamHub, TS_PACKET, VideoDemand


def packet(pid, start=False, random_access=False):
    header = bytes((0x47, ((pid >> 8) & 0x1f) | (0x40 if start else 0),
                    pid & 0xff, 0x30 if random_access else 0x10))
    body = b"\x01\x40" if random_access else b""
    return (header + body).ljust(TS_PACKET, b"\x00")


class StreamHubTests(unittest.TestCase):
    def test_video_demand_expires_without_viewers(self):
        now = [100.0]
        hub = StreamHub()
        demand = VideoDemand(hub, clock=lambda: now[0])
        self.assertFalse(demand.wanted())
        demand.request_preview(90)
        self.assertTrue(demand.wanted())
        now[0] += 91
        self.assertFalse(demand.wanted())
        viewer = hub.subscribe()
        self.assertTrue(demand.wanted())
        hub.unsubscribe(viewer)
        self.assertFalse(demand.wanted())

    def test_viewer_keeps_video_after_preview_expires(self):
        now = [100.0]
        hub = StreamHub()
        demand = VideoDemand(hub, clock=lambda: now[0])
        demand.request_preview(10)
        viewer = hub.subscribe()
        now[0] += 11
        self.assertEqual(demand.preview_seconds_left(), 0)
        self.assertTrue(demand.wanted())
        hub.unsubscribe(viewer)
        self.assertFalse(demand.wanted())

    def test_fragmented_packets_and_multiple_viewers(self):
        hub = StreamHub()
        first, second = hub.subscribe(), hub.subscribe()
        data = packet(0, True) + packet(256, True, True)
        hub.publish(data[:100])
        with self.assertRaises(queue.Empty):
            first.get_nowait()
        hub.publish(data[100:])
        self.assertEqual(first.get_nowait(), data)
        self.assertEqual(second.get_nowait(), data)
        hub.unsubscribe(first)
        self.assertEqual(hub.status()["viewers"], 1)

    def test_late_join_starts_before_latest_random_access(self):
        hub = StreamHub()
        old = packet(0, True) + packet(256, True, True)
        latest = packet(0, True) + packet(256, True, True) + packet(256)
        hub.publish(old + latest)
        viewer = hub.subscribe()
        self.assertEqual(viewer.get_nowait(), latest)

    def test_slow_viewer_is_disconnected_without_blocking_others(self):
        hub = StreamHub(queue_size=1)
        slow, fast = hub.subscribe(), hub.subscribe()
        data = packet(256)
        hub.publish(data)
        self.assertEqual(fast.get_nowait(), data)
        hub.publish(data)
        self.assertIsNone(slow.get_nowait())
        self.assertEqual(fast.get_nowait(), data)
        self.assertEqual(hub.status()["viewers"], 1)

    def test_end_clears_previous_generation_and_sink_ignores_headers(self):
        hub = StreamHub()
        viewer = hub.subscribe()
        sink = HubSink(hub)
        sink.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        sink.sendall(packet(0, True))
        hub.end()
        self.assertIsNone(viewer.get_nowait())
        self.assertIsNone(hub.status()["output_age_seconds"])
        with self.assertRaises(queue.Empty):
            hub.subscribe().get_nowait()


if __name__ == "__main__":
    unittest.main()

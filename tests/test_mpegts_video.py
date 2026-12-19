"""Tests for the H.264 MPEG-TS packetizer."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "golmar-local-cloud" / "emulator"))
from mpegts_video import H264TsMuxer, _crc32_mpeg, _pts

START = b"\x00\x00\x00\x01"
SPS = START + b"\x67sps"
PPS = START + b"\x68pps"
IDR = START + b"\x65" + b"x" * 500
PFRAME = START + b"\x41" + b"y" * 50


class MpegTsVideoTests(unittest.TestCase):
    def test_waits_for_parameter_sets_and_keyframe(self):
        mux = H264TsMuxer()
        self.assertEqual(mux.push(PFRAME), b"")
        self.assertEqual(mux.push(SPS + PPS), b"")
        data = mux.push(IDR)
        self.assertEqual(len(data) % 188, 0)
        packets = [data[i:i+188] for i in range(0, len(data), 188)]
        self.assertTrue(all(p[0] == 0x47 for p in packets))
        pids = [((p[1] & 31) << 8) | p[2] for p in packets]
        self.assertEqual(pids[:2], [0, 0x1000])
        self.assertTrue(all(pid == 0x100 for pid in pids[2:]))
        self.assertEqual(packets[2][5] & 0x50, 0x50)  # PCR and random access
        for packet in packets[:2]:
            section = packet[5:]
            length = 3 + (((section[1] & 15) << 8) | section[2])
            self.assertEqual(_crc32_mpeg(section[:length]), b"\0" * 4)
        payload = b"".join(p[5 + p[4]:] if p[3] & 0x20 else p[4:] for p in packets[2:])
        self.assertIn(SPS + PPS + IDR, payload)

    def test_continuity_and_timestamps(self):
        mux = H264TsMuxer(fps=20)
        first = mux.push(SPS + PPS + IDR)
        second = mux.push(PFRAME)
        first_video = [first[i:i+188] for i in range(376, len(first), 188)]
        self.assertEqual(second[3] & 15, len(first_video) & 15)
        self.assertIn(_pts(63000), first)
        self.assertIn(_pts(67500), second)


if __name__ == "__main__":
    unittest.main()

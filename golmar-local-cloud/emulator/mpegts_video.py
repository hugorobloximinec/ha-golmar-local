"""Package Annex-B H.264 access units as a live MPEG-TS video stream."""

import re

_START = re.compile(rb"\x00\x00(?:\x00)?\x01")
_VIDEO_PID = 0x100
_PMT_PID = 0x1000


def _crc32_mpeg(data):
    crc = 0xffffffff
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ (0x04c11db7 if crc & 0x80000000 else 0)) & 0xffffffff
    return crc.to_bytes(4, "big")


def _pts(value):
    value &= (1 << 33) - 1
    return bytes((0x21 | ((value >> 29) & 0x0e), (value >> 22) & 0xff,
                  ((value >> 14) & 0xfe) | 1, (value >> 7) & 0xff,
                  ((value << 1) & 0xfe) | 1))


def _pcr(value):
    value &= (1 << 33) - 1
    return bytes(((value >> 25) & 0xff, (value >> 17) & 0xff,
                  (value >> 9) & 0xff, (value >> 1) & 0xff,
                  ((value & 1) << 7) | 0x7e, 0))


class H264TsMuxer:
    """Emit PAT, PMT and timestamped H.264 PES packets without buffering."""

    def __init__(self, fps=20):
        self.fps = fps
        self._counter = {}
        self._frames = 0
        self._sps = self._pps = None
        self._ready = False

    def _header(self, pid, start, adaptation):
        count = self._counter.get(pid, 0)
        self._counter[pid] = (count + 1) & 15
        return bytes((0x47, ((pid >> 8) & 31) | (0x40 if start else 0), pid & 0xff,
                      (0x30 if adaptation else 0x10) | count))

    def _table(self, pid, section):
        payload = b"\x00" + section + _crc32_mpeg(section)
        return self._header(pid, True, False) + payload.ljust(184, b"\xff")

    def _tables(self):
        pat = bytes.fromhex("00 b0 0d 00 01 c1 00 00 00 01 f0 00")
        pmt = bytes.fromhex("02 b0 12 00 01 c1 00 00 e1 00 f0 00 1b e1 00 f0 00")
        return self._table(0, pat) + self._table(_PMT_PID, pmt)

    def _pes(self, payload, pts, keyframe):
        data = b"\x00\x00\x01\xe0\x00\x00\x80\x80\x05" + _pts(pts) + payload
        out = bytearray()
        offset = 0
        while offset < len(data):
            first = offset == 0
            pcr = _pcr(pts - 63000) if first else b""
            minimum = 8 if first else 0
            size = min(184 - minimum, len(data) - offset)
            space = 184 - size
            adaptation = b""
            if space:
                length = space - 1
                if length:
                    flags = (0x10 if first else 0) | (0x40 if first and keyframe else 0)
                    adaptation = bytes((length, flags)) + pcr + b"\xff" * (length - 1 - len(pcr))
                else:
                    adaptation = b"\x00"
            out += self._header(_VIDEO_PID, first, bool(space)) + adaptation + data[offset:offset+size]
            offset += size
        return bytes(out)

    def push(self, frame):
        starts = list(_START.finditer(frame))
        units = []
        for i, match in enumerate(starts):
            end = starts[i + 1].start() if i + 1 < len(starts) else len(frame)
            unit = frame[match.end():end]
            if unit:
                units.append(unit)
        types = {unit[0] & 31 for unit in units}
        for unit in units:
            if unit[0] & 31 == 7:
                self._sps = unit
            elif unit[0] & 31 == 8:
                self._pps = unit
        keyframe = 5 in types
        if not self._ready:
            if not (keyframe and self._sps and self._pps):
                return b""
            self._ready = True
        if not (keyframe or 1 in types):
            return b""
        if keyframe:
            prefix = []
            if 7 not in types:
                prefix.append(self._sps)
            if 8 not in types:
                prefix.append(self._pps)
            units = prefix + units
        payload = b"".join(b"\x00\x00\x00\x01" + unit for unit in units)
        pts = 63000 + self._frames * 90000 // self.fps
        tables = self._tables() if keyframe or self._frames % self.fps == 0 else b""
        self._frames += 1
        return tables + self._pes(payload, pts, keyframe)

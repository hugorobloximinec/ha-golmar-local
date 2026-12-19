"""Clean-room LAN live-video client for Golmar/Quvii door stations (port 34567).

This is an independent reimplementation of the monitor's local TCP live-video
contract, written from scratch for interoperability with hardware the operator
owns. It contains no vendor code: only the observable wire facts needed to ask
an already-paired monitor, over the LAN, for the H.264 stream it already serves.

Nothing here talks to any cloud. The per-session stream key is read from the
monitor itself over its local CGI (`get.device.streamkey`), the same HTTPS
endpoint used to open the door, so the whole path stays offline.

Wire summary (all little-endian; AES-256-CBC, IV = b"0"*16, key = stream key):
  * setup   : send 32 bytes [0xA9, 0, ...]; reply[0]==0xA9, reply[10]==2 (AES-256).
  * play    : 32-byte header + body + sha256(header+body), header & body each
              AES-encrypted; body = b"adminapp2&&" + sha256(device_pw) + b"\\0" +
              b"/mode=real&idc=<ch>&ids=<stream>&ap=2" + b"\\0".
  * reply   : command packet type in {1,12,13,17,0xAA}; raw[11]==0 => accepted.
  * media   : packet types 0xA0..0xA3; first 32 bytes AES-encrypted, remainder is
              plaintext. Concatenated media bytes carry 20-byte "cpacket" frames
              (b"\\x00\\x00\\x01" + marker 0xE0..0xEA + uint32 length at [4:8]); each
              frame body is Annex-B H.264 (video, markers 0xE0/E1/E9/EA; width at
              [0x10:0x12], height at [0x12:0x14]) or raw G.711 A-law (audio, marker
              0xE3; mono, sample rate at [0x10:0x12], observed 8000 Hz).

Requires the `cryptography` package for AES; the rest is the standard library.
"""

from __future__ import annotations

import hashlib
import re
import socket
import ssl
import struct
import time
import urllib.request
import xml.etree.ElementTree as ET
from typing import Callable, Iterable, Optional

STREAM_PORT = 34567
_IV = b"0" * 16
_SETUP = bytes([0xA9] + [0] * 31)

_CP_HEADER_LEN = 0x14
_PLAY_REPLY_TYPES = {1, 12, 13, 17, 0xAA}
_MEDIA_TYPES = {0xA0, 0xA1, 0xA2, 0xA3}
_CP_AUDIO_MARKER = 0xE3  # G.711 A-law frames; video markers are 0xE0/E1/E9/EA


def _aes():
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    return Cipher, algorithms, modes


def _enc(data: bytes, key: bytes) -> bytes:
    Cipher, algorithms, modes = _aes()
    enc = Cipher(algorithms.AES(key), modes.CBC(_IV)).encryptor()
    return enc.update(data) + enc.finalize()


def _dec(data: bytes, key: bytes) -> bytes:
    Cipher, algorithms, modes = _aes()
    dec = Cipher(algorithms.AES(key), modes.CBC(_IV)).decryptor()
    return dec.update(data) + dec.finalize()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_encoded_auth_code(value: str) -> bool:
    """Return whether the value is a SHA-256 device authentication code."""
    return bool(re.fullmatch(r"[0-9a-fA-F]{64}", value))


def encode_auth_code(value: str) -> str:
    """Encode a label code, or preserve an already encoded cloud auth code."""
    return value if is_encoded_auth_code(value) else _sha(value)


class StreamKeyError(ValueError):
    """A CGI response without a stream key, with safe diagnostic details."""

    def __init__(self, message: str, codes=()):
        super().__init__(message)
        self.auth_rejected = "401" in codes or "-4" in codes


def fetch_stream_key(
    host: str,
    device_password: str,
    *,
    scheme: str = "https",
    port: int = 443,
    timeout: float = 10.0,
) -> Optional[str]:
    """Read the monitor's current 32-byte stream key over its local CGI.

    Returns the key string, or None if the monitor did not answer with one.
    The monitor only serves its CGI while awake, so wake it first.
    """
    env = ET.Element("envelope")
    header = ET.SubElement(env, "header")
    ET.SubElement(header, "security").text = "username"
    ET.SubElement(header, "username").text = "adminapp2"
    ET.SubElement(header, "password").text = encode_auth_code(device_password)
    ET.SubElement(header, "passwordencode").text = "1"
    body = ET.SubElement(env, "body")
    ET.SubElement(body, "command").text = "get.device.streamkey"
    ET.SubElement(body, "content")
    xml = b'<?xml version="1.0" encoding="utf-8"?>' + ET.tostring(env)
    req = urllib.request.Request(
        f"{scheme}://{host}:{port}/tdkcgi",
        data=xml,
        headers={"Content-Type": "application/xml"},
        method="POST",
    )
    # This CGI is on the monitor's LAN address. Do not send its credentials
    # through a system HTTP proxy, which can also make local access fail.
    handlers = [urllib.request.ProxyHandler({})]
    if scheme == "https":
        handlers.append(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    opener = urllib.request.build_opener(*handlers)
    with opener.open(req, timeout=timeout) as r:
        root = ET.fromstring(r.read())
    tags, codes = [], []
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if re.fullmatch(r"[a-z_]{1,32}", tag) and tag not in tags:
            tags.append(tag)
        value = (element.text or "").strip()
        if tag in ("key", "streamkey", "stream_key") and value:
            return value
        if tag in ("error", "code", "result") and re.fullmatch(r"-?\d{1,8}", value):
            codes.append(value)
    raise StreamKeyError(f"CGI without key; codes={','.join(codes) or 'none'}; "
                         f"tags={','.join(tags[:12]) or 'none'}", codes)


def _build_play(device_password: str, channel: int, stream: int, key: bytes) -> bytes:
    auth = encode_auth_code(device_password)
    body = (
        b"adminapp2&&"
        + auth.encode("ascii")
        + b"\x00"
        + f"/mode=real&idc={channel}&ids={stream}&ap=2".encode("ascii")
        + b"\x00"
    )
    raw = len(body)
    padded = ((raw + 32 + 15) // 16) * 16
    h = bytearray(32)
    h[0] = 0x01
    h[1:9] = struct.pack("<Q", int(time.time()))
    h[9:11] = struct.pack("<H", padded)
    h[11:13] = struct.pack("<H", raw)
    h[0x0D] = channel & 0xFF
    h[0x0E] = (channel >> 8) & 0xFF
    h[0x0F] = 1  # play_param
    h[0x10] = (stream - 1) & 0xFF
    trailer = hashlib.sha256(bytes(h) + body).digest()
    blob = body + trailer
    blob += b"\x00" * (padded - len(blob))
    return _enc(bytes(h), key) + _enc(blob, key)


def _build_keepalive(key: bytes) -> bytes:
    """Empty play packet (type 0, play_param 0) that keeps the session alive."""
    h = bytearray(32)
    h[1:9] = struct.pack("<Q", int(time.time()))
    h[9:11] = struct.pack("<H", 32)  # just the sha256 trailer, padded
    trailer = hashlib.sha256(bytes(h)).digest()
    return _enc(bytes(h), key) + _enc(trailer, key)


def _recv_exact(sock: socket.socket, n: int, deadline: float, *,
                on_wait=None, should_stop=None) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        if should_stop and should_stop():
            break
        if on_wait:
            on_wait()
        remaining = deadline - time.time()
        if remaining <= 0:
            return bytes(buf)
        sock.settimeout(min(1.0, remaining) if on_wait else remaining)
        try:
            chunk = sock.recv(n - len(buf))
        except socket.timeout:
            if on_wait:
                continue  # preserve partial packets while checking keepalives
            return bytes(buf)
        if not chunk:
            return bytes(buf)
        buf += chunk
    return bytes(buf)


def _iter_media_frames(buf: bytearray) -> Iterable[tuple[str, bytes]]:
    """Yield (kind, body) for each complete cpacket in buf, where kind is
    "video" (Annex-B H.264) or "audio" (raw G.711 A-law), then delete the
    consumed bytes from buf (keeping any trailing partial frame)."""
    off = 0
    while off + _CP_HEADER_LEN <= len(buf):
        if buf[off : off + 3] != b"\x00\x00\x01" or not (0xE0 <= buf[off + 3] <= 0xEA):
            off += 1  # resync on noise
            continue
        marker = buf[off + 3]
        frame_len = int.from_bytes(buf[off + 4 : off + 8], "little")
        total = frame_len + _CP_HEADER_LEN
        if frame_len <= 0 or off + total > len(buf):
            break  # wait for the rest of this frame
        payload = bytes(buf[off + _CP_HEADER_LEN : off + total])
        if marker == _CP_AUDIO_MARKER:
            yield ("audio", payload)
        else:
            width = int.from_bytes(buf[off + 0x10 : off + 0x12], "little")
            height = int.from_bytes(buf[off + 0x12 : off + 0x14], "little")
            if 0 < width <= 4096 and 0 < height <= 2160:  # a real video frame
                yield ("video", payload)
        off += total
    if off:
        del buf[:off]


def stream_media(
    host: str,
    device_password: str,
    stream_key: str,
    *,
    channel: int = 1,
    stream: int = 2,
    port: int = STREAM_PORT,
    on_video: Callable[[bytes], None],
    on_audio: Optional[Callable[[bytes], None]] = None,
    should_stop: Callable[[], bool],
    diagnostics: Optional[dict] = None,
    keepalive_interval: float = 8.0,
    connect_timeout: float = 4.0,
    read_timeout: float = 20.0,
) -> str:
    """Open one LAN live session and push Annex-B H.264 to on_video (and, when
    on_audio is given, raw G.711 A-law to on_audio) until should_stop() is true,
    the peer closes, or playback is rejected.

    Returns a short reason string describing why it stopped.
    """
    key = stream_key.encode("utf-8")[:32].ljust(32, b"\x00")
    stats = diagnostics if diagnostics is not None else {}
    sock = socket.create_connection((host, port), timeout=connect_timeout)
    try:
        sock.sendall(_SETUP)
        setup = _recv_exact(sock, 32, time.time() + connect_timeout)
        if len(setup) < 32 or setup[0] != 0xA9:
            return "setup rejected"
        if setup[10] != 2:
            return "unexpected crypto profile"
        stats["setup"] = "ok"
        sock.sendall(_build_play(device_password, channel, stream, key))

        buf = bytearray()
        accepted = False
        last_keepalive = time.monotonic()

        def keepalive():
            nonlocal last_keepalive
            now = time.monotonic()
            if accepted and keepalive_interval and now - last_keepalive >= keepalive_interval:
                sock.sendall(_build_keepalive(key))
                last_keepalive = now

        while not should_stop():
            deadline = time.time() + read_timeout
            hdr = _recv_exact(sock, 32, deadline, on_wait=keepalive, should_stop=should_stop)
            if len(hdr) < 32:
                return "no data (asleep?)" if not accepted else "stream ended"
            ph = _dec(hdr, key)
            ptype = ph[0]
            stats["packets"] = stats.get("packets", 0) + 1
            counts = stats.setdefault("packet_types", {})
            name = f"{ptype:02x}"
            counts[name] = counts.get(name, 0) + 1
            cps = int.from_bytes(ph[9:11], "little")
            mps = int.from_bytes(ph[11:15], "little")
            is_media = ptype in _MEDIA_TYPES
            want = mps if is_media else cps
            if not (0 < want <= 5 * 1024 * 1024):
                continue
            payload = _recv_exact(sock, want, time.time() + read_timeout,
                                  on_wait=keepalive, should_stop=should_stop)
            if len(payload) < want:
                return "truncated payload"
            if ptype in _PLAY_REPLY_TYPES:
                if ph[11] != 0:
                    return f"play rejected (status {ph[11]})"
                accepted = True
            elif is_media:
                accepted = True  # some monitors begin media without a play reply
                data = (_dec(payload[:cps], key) + payload[cps:]) if cps else payload
                stats["media_bytes"] = stats.get("media_bytes", 0) + len(data)
                buf += data
                for kind, frame in _iter_media_frames(buf):
                    counter = kind + "_frames"
                    stats[counter] = stats.get(counter, 0) + 1
                    if kind == "video":
                        on_video(frame)
                    elif on_audio is not None:
                        on_audio(frame)
                stats["pending_bytes"] = len(buf)
                if len(buf) > 8 * 1024 * 1024:
                    return "media buffer exceeded"
        return "stopped"
    finally:
        try:
            sock.close()
        except OSError:
            pass

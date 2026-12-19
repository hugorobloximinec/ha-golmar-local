"""Best-effort JPEG capture from the shared, on-demand video stream."""

import os
from pathlib import Path
import queue
import subprocess
import tempfile
import time


def capture_snapshot(hub, destination, wake, should_stop, timeout=35):
    """Capture one frame, releasing the stream before decoding the JPEG."""
    client = hub.subscribe()
    wake()
    data = bytearray()
    deadline = time.monotonic() + timeout
    first_data = None
    try:
        while time.monotonic() < deadline and not should_stop():
            try:
                chunk = client.get(timeout=0.5)
            except queue.Empty:
                continue
            if chunk is None:
                break
            if first_data is None:
                first_data = time.monotonic()
            data.extend(chunk)
            if len(data) >= 8 * 1024 * 1024 or time.monotonic() - first_data >= 1.5:
                break
    finally:
        hub.unsubscribe(client)
    if not data or should_stop():
        return False
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "mpegts",
         "-i", "pipe:0", "-map", "0:v:0", "-frames:v", "1",
         "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        input=bytes(data), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=15, check=False)
    image = result.stdout
    if (result.returncode or not image.startswith(b"\xff\xd8")
            or not image.endswith(b"\xff\xd9") or should_stop()):
        return False
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(image)
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return True

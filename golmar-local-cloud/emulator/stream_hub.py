"""Bounded, in-memory MPEG-TS fan-out for one upstream video session."""

from collections import deque
import queue
import threading
import time

TS_PACKET = 188


class VideoDemand:
    """Keep a preview alive while viewed or during a bounded wake request."""

    def __init__(self, hub, clock=time.monotonic):
        self._hub = hub
        self._clock = clock
        self._lock = threading.Lock()
        self._preview_until = 0.0

    def request_preview(self, seconds):
        with self._lock:
            self._preview_until = self._clock() + seconds

    def preview_seconds_left(self):
        with self._lock:
            return max(0, self._preview_until - self._clock())

    def wanted(self):
        return (self.preview_seconds_left() > 0 or
                self._hub.status()["viewers"] > 0)


class StreamHub:
    """Share a live stream without tying the upstream lifetime to a viewer."""

    def __init__(self, max_bytes=4 * 1024 * 1024, max_age=12, queue_size=256):
        self._lock = threading.Lock()
        self._clients = set()
        self._cache = deque()
        self._size = 0
        self._partial = b""
        self._max_bytes = max_bytes
        self._max_age = max_age
        self._queue_size = queue_size

    def _trim(self, now):
        while self._cache and (self._size > self._max_bytes or
                               now - self._cache[0][0] > self._max_age):
            _, data = self._cache.popleft()
            self._size -= len(data)

    @staticmethod
    def _close_queue(client):
        # A slow client must never block the upstream reader.
        while True:
            try:
                client.get_nowait()
            except queue.Empty:
                break
        client.put_nowait(None)

    def publish(self, data):
        with self._lock:
            data = self._partial + data
            end = len(data) // TS_PACKET * TS_PACKET
            self._partial = data[end:]
            if not end:
                return
            data = data[:end]
            now = time.monotonic()
            self._cache.append((now, data))
            self._size += len(data)
            self._trim(now)
            for client in tuple(self._clients):
                try:
                    client.put_nowait(data)
                except queue.Full:
                    self._clients.remove(client)
                    self._close_queue(client)

    def _replay(self):
        # Start at a program table preceding the most recent random-access
        # packet, so a new decoder can start close to the live edge.
        data = b"".join(chunk for _, chunk in self._cache)
        pat = 0
        key_pat = None
        for i in range(0, len(data) - TS_PACKET + 1, TS_PACKET):
            if data[i] != 0x47:
                continue
            pid = ((data[i + 1] & 0x1f) << 8) | data[i + 2]
            if pid == 0 and data[i + 1] & 0x40:
                pat = i
            if (data[i + 3] & 0x20 and data[i + 4] > 0 and
                    data[i + 5] & 0x40):
                key_pat = pat
        return data[key_pat:] if key_pat is not None else data

    def subscribe(self):
        client = queue.Queue(maxsize=self._queue_size)
        with self._lock:
            self._trim(time.monotonic())
            replay = self._replay()
            if replay:
                client.put_nowait(replay)
            self._clients.add(client)
        return client

    def unsubscribe(self, client):
        with self._lock:
            self._clients.discard(client)

    def status(self):
        with self._lock:
            age = time.monotonic() - self._cache[-1][0] if self._cache else None
            return {"viewers": len(self._clients),
                    "output_age_seconds": round(age, 1) if age is not None else None}

    def end(self):
        """End this upstream generation and let viewers reconnect cleanly."""
        with self._lock:
            for client in self._clients:
                self._close_queue(client)
            self._clients.clear()
            self._cache.clear()
            self._size = 0
            self._partial = b""


class HubSink:
    """Socket-like destination for the upstream stream producer."""

    def __init__(self, hub):
        self.hub = hub
        self._headers = True
        self.sent_data = False

    def sendall(self, data):
        if self._headers:
            self._headers = False
            return
        self.sent_data = True
        self.hub.publish(data)

    def close(self):
        pass

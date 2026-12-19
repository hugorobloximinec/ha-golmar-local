"""Pinned TLS transport for the vendor's self-signed cloud certificate."""

import hashlib
import hmac
import ipaddress
import re
import select
import socket
import ssl
import threading


# Also used by tools/get_video_auth_code.py. The discovery and MQTT endpoints
# presented this certificate during verification.
CLOUD_CERT_SHA256 = "e7167be07fc554614ce611b1be054c29cfc39926695d6a6717c9e631dc83276a"
MAX_HTTP_BODY = 4 * 1024 * 1024
_TUNNEL_SLOTS = threading.BoundedSemaphore(32)
_LAN_NETWORKS = tuple(ipaddress.ip_network(n) for n in
                      ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"))


def is_lan_client(address):
    try:
        ip = ipaddress.ip_address(address)
        return any(ip in network for network in _LAN_NETWORKS)
    except ValueError:
        return False


def tunnel_cloud(client, host, port, resolve):
    """Pass a LAN client's TLS through unchanged to the fixed vendor endpoint."""
    if not _TUNNEL_SLOTS.acquire(blocking=False):
        client.close()
        return
    try:
        last_error = None
        remote = None
        for ip in resolve(host):
            if not ipaddress.ip_address(ip).is_global:
                continue
            try:
                remote = socket.create_connection((ip, port), timeout=10)
                break
            except OSError as exc:
                last_error = exc
        if remote is None:
            raise OSError("Cloud tunnel unavailable") from last_error
        with remote:
            client.settimeout(20)
            remote.settimeout(20)
            while True:
                ready, _, _ = select.select([client, remote], [], [], 900)
                if not ready:
                    break
                for source in ready:
                    chunk = source.recv(65536)
                    if not chunk:
                        return
                    (remote if source is client else client).sendall(chunk)
    finally:
        client.close()
        _TUNNEL_SLOTS.release()


def connect_pinned(host, port, resolve, fingerprint=CLOUD_CERT_SHA256):
    """Verify the certificate before sending any application data."""
    if not re.fullmatch(r"[0-9a-fA-F]{64}", fingerprint):
        raise ValueError("Invalid cloud certificate fingerprint")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    last_error = None
    for ip in resolve(host):
        raw = wrapped = None
        try:
            raw = socket.create_connection((ip, port), timeout=10)
            wrapped = context.wrap_socket(raw, server_hostname=host)
            digest = hashlib.sha256(wrapped.getpeercert(binary_form=True)).hexdigest()
            if not hmac.compare_digest(digest, fingerprint.lower()):
                raise ssl.SSLError("Cloud certificate fingerprint mismatch")
            return wrapped
        except Exception as exc:
            last_error = exc
            if wrapped is not None:
                wrapped.close()
            elif raw is not None:
                raw.close()
    raise OSError("Unable to establish verified cloud TLS") from last_error


def discovery_request(method, path, headers, body, host):
    """Build an origin-form request, preserving end-to-end headers."""
    if method not in ("GET", "POST", "PUT", "DELETE", "HEAD"):
        raise ValueError("Unsupported HTTP method")
    if not path.startswith("/mst/") or any(c in path for c in "\r\n "):
        raise ValueError("Unsupported discovery path")
    if len(body) > MAX_HTTP_BODY:
        raise ValueError("Discovery body too large")
    lines = headers.split("\r\n")[1:]
    retained = []
    for line in lines:
        name, sep, value = line.partition(":")
        if not sep or not re.fullmatch(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+", name):
            raise ValueError("Invalid HTTP header")
        if name.lower() == "transfer-encoding":
            raise ValueError("Chunked discovery requests are unsupported")
        if name.lower() not in ("host", "connection", "proxy-connection",
                                "content-length", "expect", "keep-alive"):
            retained.append(f"{name}:{value}")
    head = [f"{method} {path} HTTP/1.1", f"Host: {host}", *retained,
            f"Content-Length: {len(body)}", "Connection: close", "", ""]
    return "\r\n".join(head).encode("latin1") + body


def relay_discovery(client, request, upstream):
    """Relay the complete HTTP response, including status and framing."""
    sent = False
    try:
        with upstream() as remote:
            remote.sendall(request)
            while True:
                chunk = remote.recv(65536)
                if not chunk:
                    break
                client.sendall(chunk)
                sent = True
        if not sent:
            raise OSError("Empty cloud response")
    except Exception:
        if not sent:
            client.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n"
                           b"Connection: close\r\n\r\n")
        raise

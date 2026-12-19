#!/usr/bin/env python3
"""Interactively retrieve a paired Golmar device's video auth code.

This optional tool contacts the Golmar cloud only when run by the operator.
It never saves the account password or prints the device auth code.
"""

import argparse
import getpass
import hashlib
import hmac
import http.client
from http.cookies import SimpleCookie
import os
from pathlib import Path
import re
import socket
import ssl
import threading
import time
import uuid
import xml.etree.ElementTree as ET

HOST = "golmar.qvcloud.net"
# Published in pablopr/homeassistant-golmar (MIT), independently checked
# against the server certificate. A mismatch fails before any HTTP data is sent.
CERT_SHA256 = "e7167be07fc554614ce611b1be054c29cfc39926695d6a6717c9e631dc83276a"
MAX_RESPONSE = 4 * 1024 * 1024
BASE_PATH = "/auth/user;jus_duplex="


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, cloud_ip=None, timeout=15):
        super().__init__(HOST, timeout=timeout)
        self.cloud_ip = cloud_ip

    def connect(self):
        raw = socket.create_connection((self.cloud_ip or HOST, 443), self.timeout)
        try:
            # The vendor uses a self-signed certificate. Verify its pinned
            # SHA-256 fingerprint before sending any HTTP request.
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            wrapped = ctx.wrap_socket(raw, server_hostname=HOST)
            digest = hashlib.sha256(wrapped.getpeercert(binary_form=True)).hexdigest()
            if not hmac.compare_digest(digest, CERT_SHA256):
                wrapped.close()
                raise ssl.SSLError("Golmar cloud certificate fingerprint mismatch")
            self.sock = wrapped
        except BaseException:
            raw.close()
            raise


def make_envelope(command, sequence, session, client_id, fields):
    root = ET.Element("envelope")
    header = ET.SubElement(root, "header")
    for key, value in (("flag", "tdkcloud"), ("version", "v1.13"),
                       ("command", command), ("seq", str(sequence)),
                       ("session", session), ("user-data", "")):
        ET.SubElement(header, key).text = value
    client = ET.SubElement(header, "client")
    for key, value in (("id", client_id), ("type", "3"),
                       ("oem", "G0053,A0053"), ("app", "4053")):
        ET.SubElement(client, key).text = value
    content = ET.SubElement(root, "content")
    for key, value in fields.items():
        ET.SubElement(content, key).text = value
    return b'<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="utf-8")


def parse_envelope(data):
    start = data.find(b"<envelope")
    end = data.find(b"</envelope>", start)
    if start < 0 or end < 0:
        raise ValueError("No complete cloud response received")
    return ET.fromstring(data[start:end + len(b"</envelope>")])


class CloudClient:
    def __init__(self, cloud_ip=None):
        self.cloud_ip = cloud_ip
        self.cookies = SimpleCookie()
        self.lock = threading.Lock()

    def post(self, direction, body=b"", ready=None, sentinel=None, bootstrap=False):
        connection = PinnedConnection(self.cloud_ip, timeout=6 if bootstrap else 16)
        try:
            with self.lock:
                cookie = "; ".join(f"{k}={v.coded_value}" for k, v in self.cookies.items())
            headers = {"Content-Type": "application/xml;charset=utf-8"}
            if cookie:
                headers["Cookie"] = cookie
            connection.request("POST", BASE_PATH + direction, body=body, headers=headers)
            if ready:
                ready.set()
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(f"Cloud HTTP status {response.status}")
            with self.lock:
                for value in response.headers.get_all("Set-Cookie", []):
                    self.cookies.load(value)
            chunks, size = [], 0
            while True:
                try:
                    chunk = response.read1(4096)
                except (TimeoutError, socket.timeout):
                    if bootstrap:
                        break
                    raise
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_RESPONSE:
                    raise ValueError("Cloud response exceeds size limit")
                if not bootstrap and direction == "down":
                    data = b"".join(chunks)
                    if b"</envelope>" in data and (not sentinel or sentinel in data):
                        return data
            return b"".join(chunks)
        finally:
            if ready:
                ready.set()
            connection.close()

    def exchange(self, body, command):
        ready = threading.Event()
        result = {}

        def receive():
            try:
                result["data"] = self.post("down", ready=ready, sentinel=command.encode())
            except Exception as exc:
                result["error"] = exc

        thread = threading.Thread(target=receive, daemon=True)
        thread.start()
        if not ready.wait(16):
            raise TimeoutError("Cloud response channel did not open")
        if "error" in result:
            raise result["error"]
        # The vendor's duplex channel needs to attach before the upload.
        time.sleep(0.4)
        self.post("up", body)
        thread.join(18)
        if thread.is_alive():
            raise TimeoutError("Cloud response timed out")
        if "error" in result:
            raise result["error"]
        return parse_envelope(result.get("data", b""))


def get_devices(client, account, password):
    client_id = "003-4053-" + uuid.uuid4().hex[:16]
    client.post("down", bootstrap=True)
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
    login = make_envelope("login", 1, "", client_id, {
        "account": account, "password": digest, "auth-type": "0",
        "auth-code": "", "ip-region-id": "0",
    })
    root = client.exchange(login, "login")
    session = (root.findtext(".//session/id") or "").strip()
    if not session:
        raise ValueError("Cloud login failed or returned no session")
    request = make_envelope("get-device-list", 2, session, client_id, {
        "filter": "", "order": "0", "count": "0", "page": "0", "owner": "",
    })
    root = client.exchange(request, "get-device-list")
    return [(node.findtext("id") or "", node.findtext("model") or "",
             (node.findtext("out-auth-code") or "").strip())
            for node in root.iter("device")
            if re.fullmatch(r"[0-9a-fA-F]{64}", (node.findtext("out-auth-code") or "").strip())]


def write_secret(path, code):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(code + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cloud-ip", help="Public IP for golmar.qvcloud.net if local DNS redirects it")
    parser.add_argument("--device-id", help="Select a paired device by its ID")
    parser.add_argument("--output", type=Path, default=Path.home() / ".golmar-video-auth-code.txt")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists. Choose another --output path.")
    print(f"This contacts {HOST} to retrieve a device credential. The account password is not saved.")
    account = input("G2Call+ account email: ").strip()
    password = getpass.getpass("G2Call+ account password: ")
    if not account or not password:
        print("Account and password are required.")
        return 1
    try:
        devices = get_devices(CloudClient(args.cloud_ip), account, password)
        if args.device_id:
            devices = [d for d in devices if d[0] == args.device_id]
        if not devices:
            raise ValueError("No paired device with a valid auth code was returned")
        if len(devices) > 1:
            for i, (device_id, model, _) in enumerate(devices, 1):
                print(f"{i}. {model or 'Unknown model'} (ID ending {device_id[-4:]})")
            selection = int(input("Select device number: "))
            if not 1 <= selection <= len(devices):
                raise ValueError("Invalid device selection")
            code = devices[selection - 1][2]
        else:
            code = devices[0][2]
        write_secret(args.output, code)
    except (OSError, ValueError, ET.ParseError, http.client.HTTPException) as exc:
        print(f"Could not retrieve the code ({type(exc).__name__}). Check DNS, account and output path.")
        return 1
    print(f"Saved the secret to {args.output}. Copy it to video_auth_code in Home Assistant.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

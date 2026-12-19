"""Build local door requests without exposing device credentials."""

import xml.etree.ElementTree as ET

from qvvideo import encode_auth_code


def unlock_envelope(auth_code: str, unlock_password: str, door: int,
                    lock: int, hash_password: bool) -> bytes:
    """Build the monitor's CGI envelope using device authentication."""
    envelope = ET.Element("envelope")
    header = ET.SubElement(envelope, "header")
    ET.SubElement(header, "security").text = "username"
    ET.SubElement(header, "username").text = "adminapp2"
    ET.SubElement(header, "password").text = encode_auth_code(auth_code)
    ET.SubElement(header, "passwordencode").text = "1"
    body = ET.SubElement(envelope, "body")
    ET.SubElement(body, "command").text = "set.device.opendoor"
    content = ET.SubElement(body, "content", {
        "class": "com.quvii.qvweb.device.bean.requset.DeviceUnlockContent"})
    ET.SubElement(content, "door").text = str(door)
    ET.SubElement(content, "locknumber").text = str(lock)
    ET.SubElement(content, "password").text = (
        encode_auth_code(unlock_password) if hash_password else unlock_password)
    return b'<?xml version="1.0" encoding="utf-8"?>' + ET.tostring(envelope, encoding="utf-8")

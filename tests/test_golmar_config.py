"""Tests for add-on storage, configuration and TLS preparation."""

import json
import importlib.util
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "golmar-local-cloud"))
import golmar_config as config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.private = self.root / "private"
        self.private.mkdir()
        self.public = self.root / "public"
        self.public.mkdir()
        self.env = {
            "SUPERVISOR_DATA_DIR": str(self.private),
            "GOLMAR_LEGACY_DATA_DIR": str(self.private),
            "GOLMAR_CONFIG_FILE": str(self.public / "config.json"),
            "DATA_DIR": str(self.public / "data"),
            "TLS_CERT": str(self.root / "ssl" / "cert.pem"),
            "TLS_KEY": str(self.root / "ssl" / "key.pem"),
        }
        self.patch = patch.dict(os.environ, self.env)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_options_precedence_and_booleans(self):
        (self.private / "options.json").write_text(json.dumps({"video_audio": True, "mode": "bootstrap"}))
        (self.public / "config.json").write_text(json.dumps({"video_audio": False}))
        options = config.load_options()
        self.assertEqual(options["mode"], "bootstrap")
        with patch.dict(os.environ, {"VIDEO_AUDIO": "true"}):
            self.assertTrue(config.option(options, "video_audio", True))
        with patch.dict(os.environ, {"VIDEO_AUDIO": "false"}):
            self.assertFalse(config.option(options, "video_audio", True))

    def test_config_creation_preserves_existing_file(self):
        config.create_config()
        path = self.public / "config.json"
        self.assertEqual(json.loads(path.read_text()), {})
        path.write_text('{"video_audio": false}')
        config.create_config()
        self.assertFalse(config.load_options()["video_audio"])
        path.write_text("invalid JSON")
        with self.assertRaises(ValueError):
            config.load_options()
        self.assertEqual(path.read_text(), "invalid JSON")

    def test_migration_copies_once_without_supervisor_options_or_tls(self):
        (self.private / "options.json").write_text("{}")
        (self.private / "cert.pem").write_text("legacy certificate")
        (self.private / "device.json").write_text("device")
        (self.private / "uploads").mkdir()
        (self.private / "uploads" / "last.jpg").write_bytes(b"photo")
        config.migrate_data()
        target = self.public / "data"
        self.assertEqual((target / "device.json").read_text(), "device")
        self.assertEqual((target / "uploads" / "last.jpg").read_bytes(), b"photo")
        self.assertFalse((target / "options.json").exists())
        self.assertFalse((target / "cert.pem").exists())
        (target / "device.json").unlink()
        config.migrate_data()
        self.assertFalse((target / "device.json").exists())
        self.assertTrue((self.private / "device.json").exists())

    def test_supervisor_options_snapshot(self):
        (self.private / "options.json").write_text('{"mode": "bootstrap"}')
        config.migrate_data()
        config.export_supervisor_options()
        snapshot = self.public / "data" / "supervisor-options.json"
        self.assertEqual(json.loads(snapshot.read_text()), {"mode": "bootstrap"})
        (self.private / "options.json").write_text('{"mode": "offline"}')
        config.export_supervisor_options()
        self.assertEqual(json.loads(snapshot.read_text()), {"mode": "offline"})

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_tls_generation_reuse_and_partial_pair(self):
        hosts = ("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        config.prepare_tls(*hosts)
        cert, key = Path(self.env["TLS_CERT"]), Path(self.env["TLS_KEY"])
        original = (cert.read_bytes(), key.read_bytes())
        config.prepare_tls(*hosts)
        self.assertEqual(original, (cert.read_bytes(), key.read_bytes()))
        key.unlink()
        with self.assertRaisesRegex(ValueError, "Incomplete TLS pair"):
            config.prepare_tls(*hosts)
        self.assertEqual(original[0], cert.read_bytes())

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_legacy_tls_migration(self):
        hosts = ("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        legacy_cert, legacy_key = self.private / "cert.pem", self.private / "key.pem"
        config._openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", legacy_key, "-out", legacy_cert, "-days", "1",
                        "-subj", "/CN=legacy")
        config.prepare_tls(*hosts)
        cert, key = Path(self.env["TLS_CERT"]), Path(self.env["TLS_KEY"])
        self.assertEqual(legacy_cert.read_bytes(), cert.read_bytes())
        self.assertEqual(legacy_key.read_bytes(), key.read_bytes())
        cert.unlink()
        key.unlink()
        config.prepare_tls(*hosts)
        self.assertNotEqual(legacy_cert.read_bytes(), cert.read_bytes())
        self.assertNotEqual(legacy_key.read_bytes(), key.read_bytes())
        regenerated = cert.read_bytes()
        config.prepare_tls(*hosts)
        self.assertEqual(regenerated, cert.read_bytes())

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_incomplete_legacy_tls_is_preserved(self):
        (self.private / "cert.pem").write_text("old certificate")
        config.prepare_tls("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        self.assertEqual((self.private / "cert.pem").read_text(), "old certificate")
        self.assertTrue(Path(self.env["TLS_CERT"]).is_file())
        self.assertTrue(Path(self.env["TLS_KEY"]).is_file())

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_invalid_legacy_tls_is_preserved(self):
        (self.private / "cert.pem").write_text("invalid certificate")
        (self.private / "key.pem").write_text("invalid key")
        config.prepare_tls("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        self.assertEqual((self.private / "key.pem").read_text(), "invalid key")
        self.assertTrue(Path(self.env["TLS_CERT"]).is_file())

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_prepare_cli_writes_expected_files(self):
        script = Path(config.__file__)
        result = subprocess.run([sys.executable, str(script), "prepare"],
                                check=True, capture_output=True, text=True)
        self.assertIn("Generated TLS pair", result.stdout)
        self.assertTrue((self.public / "config.json").is_file())
        self.assertTrue((self.public / "data").is_dir())
        cert = Path(self.env["TLS_CERT"])
        details = config._openssl("x509", "-in", cert, "-noout", "-text").decode()
        self.assertIn("DNS:golmar.qvcloud.net", details)
        self.assertIn("DNS:mqttsr1.qvcloud.net", details)
        self.assertIn("CA:FALSE", details)
        self.assertIn("TLS Web Server Authentication", details)

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_generated_legacy_tls_is_backed_up_and_upgraded_once(self):
        hosts = ("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        cert, key = Path(self.env["TLS_CERT"]), Path(self.env["TLS_KEY"])
        cert.parent.mkdir()
        sans = ("subjectAltName=DNS:golmar.qvcloud.net,DNS:mqttsr1.qvcloud.net,"
                "DNS:*.qvcloud.net,DNS:*.amazonaws.com,DNS:*.aliyuncs.com")
        config._openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", key, "-out", cert, "-days", "3650",
                        "-subj", "/CN=golmar.qvcloud.net", "-addext", sans,
                        "-addext", "basicConstraints=critical,CA:TRUE")
        original = (cert.read_bytes(), key.read_bytes())
        data = Path(self.env["DATA_DIR"])
        data.mkdir(parents=True)
        (data / ".tls-initialized").touch()
        config.prepare_tls(*hosts)
        updated = (cert.read_bytes(), key.read_bytes())
        self.assertNotEqual(original, updated)
        self.assertEqual(next(cert.parent.glob("cert.pem.legacy-*.bak")).read_bytes(), original[0])
        self.assertEqual(next(key.parent.glob("key.pem.legacy-*.bak")).read_bytes(), original[1])
        details = config._openssl("x509", "-in", cert, "-noout", "-text").decode()
        self.assertIn("CA:FALSE", details)
        config.prepare_tls(*hosts)
        self.assertEqual(updated, (cert.read_bytes(), key.read_bytes()))

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_custom_ca_pair_is_preserved(self):
        cert, key = Path(self.env["TLS_CERT"]), Path(self.env["TLS_KEY"])
        cert.parent.mkdir()
        config._openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", key, "-out", cert, "-days", "1",
                        "-subj", "/CN=custom.example")
        original = (cert.read_bytes(), key.read_bytes())
        data = Path(self.env["DATA_DIR"])
        data.mkdir(parents=True)
        (data / ".tls-initialized").touch()
        config.prepare_tls("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        self.assertEqual(original, (cert.read_bytes(), key.read_bytes()))

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required")
    def test_discovery_tls_negotiates_12_and_records_sni(self):
        config.prepare_tls("golmar.qvcloud.net", "mqttsr1.qvcloud.net")
        path = (Path(__file__).resolve().parents[1]
                / "golmar-local-cloud" / "emulator" / "qvemu.py")
        spec = importlib.util.spec_from_file_location("test_qvemu", path)
        emulator = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"SERVER_IP": "127.0.0.1"}):
            spec.loader.exec_module(emulator)

        names, errors = [], []
        def remember_sni(_sock, name, _context):
            names.append(name)

        server, client = socket.socketpair()
        server.settimeout(5)
        client.settimeout(5)
        def serve():
            try:
                with emulator.server_ctx(tls12_only=True, on_sni=remember_sni).wrap_socket(
                        server, server_side=True) as conn:
                    conn.sendall(b"ok")
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=serve)
        thread.start()
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE  # The test uses a self-signed pair.
            with context.wrap_socket(client, server_hostname="golmar.qvcloud.net") as conn:
                self.assertEqual(conn.version(), "TLSv1.2")
                self.assertEqual(conn.recv(2), b"ok")
        finally:
            client.close()
            thread.join(timeout=6)
            server.close()
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(names, ["golmar.qvcloud.net"])
        probe_server, probe_client = socket.socketpair()
        probe_client.close()
        with patch.object(emulator, "server_ctx") as context:
            emulator.handle_https(probe_server, ("127.0.0.1", 12345))
        context.assert_not_called()
        self.assertEqual(probe_server.fileno(), -1)
        self.assertEqual(emulator.dump(b"private credential"), "[18B]")


if __name__ == "__main__":
    unittest.main()
